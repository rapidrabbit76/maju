import asyncio
import base64
import io
import json
from pathlib import Path
import sys

from PIL import Image
import pytest

from maju import agents
from maju.agents import Acp, mine
from maju.clients import KINDS, Clients
from maju.mcp import sample
from maju.screen import clean, picture, tall
from test_server import ORIGIN, read, robot, until  # noqa: F401

FAKE = '''
import json, sys
def out(**m): print(json.dumps(dict(jsonrpc='2.0', **m)), flush=True)
asked = None
for line in sys.stdin:
    m = json.loads(line)
    way, p = m.get('method'), m.get('params') or {}
    if way == 'initialize': out(id=m['id'], result=dict(protocolVersion=1, agentCapabilities=dict(loadSession=True)))
    elif way == 'session/new':
        assert p['mcpServers'][0]['env'][1]['value']
        out(id=m['id'], result=dict(sessionId='s1'))
    elif way == 'session/load': out(id=m['id'], result={})
    elif way == 'session/prompt':
        text = p['prompt'][0]['text']
        if 'rm' in text:
            asked = m['id']
            out(id=99, method='session/request_permission', params=dict(sessionId='s2' if 'stale' in text else 's1', toolCall=dict(title='maju_say' if 'title' in text else 'shell', rawInput=dict(command='rm x')),
                options=[dict(optionId='y', kind='allow_once'), dict(optionId='n', kind='reject_once')]))
        elif 'hang' in text: pass
        else:
            out(method='session/update', params=dict(sessionId='s1', update=dict(sessionUpdate='agent_message_chunk', content=dict(type='text', text='첫말' if '로봇 안내' in text else '이어서'))))
            out(id=m['id'], result=dict(stopReason='end_turn'))
    elif m.get('id') == 99:
        out(method='session/update', params=dict(sessionId='s1', update=dict(sessionUpdate='agent_message_chunk', content=dict(type='text', text=json.dumps(m['result'])))))
        out(id=asked, result=dict(stopReason='end_turn'))
'''


@pytest.fixture
async def acp(tmp_path):
    (tmp_path/'fake.py').write_text(FAKE)
    box = dict(answer=True, asked=[])

    async def ask(title, text, options=None, kind=''):
        box['asked'].append((title, text))
        if box['answer'] == 'never':
            await asyncio.sleep(60)
        return box['answer']

    async def doing(text):
        pass
    a = Acp(tmp_path, '', False, '성격', dict(url='http://x/mcp', token='T', file=''), ask, doing)
    a.command = f'{sys.executable} {tmp_path/"fake.py"}'
    box['agent'] = a
    yield box
    await a.close()


async def heard(agent, text):
    said = []

    async def say(piece):
        said.append(piece)
    await asyncio.wait_for(agent.answer(text, say), 5)
    return ''.join(said)


async def test_any_acp_agent_talks_and_remembers_where_it_was(acp):
    a = acp['agent']
    assert await heard(a, '안녕') == '첫말' and await heard(a, '또') == '이어서'
    await a.pipe.close()
    assert await heard(a, '다시') == '이어서'


async def test_acp_permission_goes_to_the_person(acp):
    assert '"y"' in await heard(acp['agent'], 'rm 해')
    acp['answer'] = None
    assert '"n"' in await heard(acp['agent'], 'rm 해') and acp['asked'][0] == ('shell', 'rm x')


async def test_acp_permissions_belong_to_the_active_session_and_require_a_decision(acp):
    assert 'cancelled' in await heard(acp['agent'], 'rm stale') and not acp['asked']
    acp['answer'] = None
    assert '"n"' in await heard(acp['agent'], 'rm title') and acp['asked'] == [('maju_say', 'rm x')]


async def test_acp_stop_while_waiting_for_permission(acp):
    acp['answer'] = 'never'
    job = asyncio.create_task(heard(acp['agent'], 'rm 해'))
    await until(lambda: acp['asked'])
    await acp['agent'].stop()
    assert 'cancelled' in await job


def test_only_the_robots_own_tool_titles_skip_progress_updates():
    for title in ('maju_say', 'mcp__maju__show_screen', 'show_screen (maju MCP Server)', 'maju_ask_person'):
        assert mine(dict(title=title)), title
    for title in ('maju_say; rm -rf /', 'maju.sh', 'shell', 'maju_x', '', 'cat maju_say'):
        assert not mine(dict(title=title)), title


# 화면


def png(size=(3000, 1500)):
    out = io.BytesIO()
    Image.new('RGBA', size, (255, 0, 0, 128)).save(out, 'PNG')
    return out.getvalue()


def test_blocks_are_checked_not_cut(tmp_path):
    with pytest.raises(ValueError, match='600자까지'):
        clean([dict(type='text', text='가'*601)])
    for bad in ([], [dict(type='html', text='x')], ['글'], [dict(type='chart', values=[1, float('nan')])], [dict(type='progress', value=True)],
                [dict(type='buttons', items=['a', 'a'])], [dict(type='buttons', items=['a'])]*2, [dict(type='chart', values=[1, 2], labels=['a'])]):
        with pytest.raises(ValueError):
            clean(bad)
    assert clean([dict(type='table', rows=[['a', 'b'], ['c']])])[0]['rows'] == [['a', 'b'], ['c', '']]
    assert '●●●' in clean([dict(type='text', text='sk-abcdefghijklmnopqrst')])[0]['text']
    assert clean([dict(type='progress', value=140)])[0]['value'] == 100
    assert tall(sample()) and not tall([dict(type='number', value='3', label='')])


def test_pictures_are_shrunk_and_never_fetched(tmp_path):
    (tmp_path/'a.png').write_bytes(png())
    made = picture(str(tmp_path/'a.png'))
    assert (made['width'], made['height']) == (1080, 540) and Image.open(io.BytesIO(base64.b64decode(made['data']))).format == 'JPEG'
    assert picture('data:image/png;base64,'+base64.b64encode(png((9, 9))).decode())['width'] == 9
    (tmp_path/'b.png').write_text('그림 아님')
    for bad in ('https://example.com/a.png', 'file:///etc/passwd', 'a.png', str(tmp_path/'b.png'), str(tmp_path), '', 'data:image/png;base64,!!'):
        with pytest.raises(ValueError):
            picture(bad)


async def call(client, token, name, **given):
    r = await client.post('/mcp', headers={'Authorization': 'Bearer '+token}, json=dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name=name, arguments=given)))
    got = (await r.json())['result']
    return got['content'][0]['text'], got['isError']


def join(brain, kind='http'):
    text = brain.clients.add(kind, 'http://127.0.0.1:8420/mcp')['text']
    return json.loads(text)['mcpServers']['maju']['headers']['Authorization'][7:]


async def phone_on(client, version=9):
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await read(phone, 'screen')
    await phone.send_json(dict(t='hello', version=version))
    return phone


async def test_only_known_tokens_get_in(robot):  # noqa: F811
    brain, client = robot
    token = join(brain)
    ask = dict(jsonrpc='2.0', id=1, method='tools/list')
    for headers in ({}, {'Authorization': 'Bearer secret'}, {'Authorization': 'Bearer '}, {'Authorization': 'Basic '+token}, {'Authorization': 'Bearer 한글'.encode().decode('latin1')}):
        assert (await client.post('/mcp', headers=headers, json=ask)).status == 401
    good = {'Authorization': 'Bearer '+token}
    names = [t['name'] for t in (await (await client.post('/mcp', headers=good, json=ask)).json())['result']['tools']]
    assert 'show_screen' in names and 'say' in names and 'start_task' not in names
    brain.settings.allow_move = False
    assert (await call(client, token, 'set_posture', posture='stand'))[1]
    assert (await client.get('/mcp', headers=good)).status == 405
    for body in ('[]', '{', '3'):
        assert (await client.post('/mcp', headers=good, data=body)).status == 400
    brain.clients.drop(next(iter(brain.clients.items)))
    assert (await client.post('/mcp', headers=good, json=ask)).status == 401


async def test_screen_updates_in_place_and_tells_presses(robot):  # noqa: F811
    brain, client = robot
    token, phone = join(brain), await phone_on(client)
    await until(lambda: brain.phone_version == 9)
    blocks = [dict(type='progress', value=10), dict(type='buttons', items=['멈추기'])]
    assert await call(client, token, 'show_screen', id='a', title='배포', blocks=blocks) == ('띄웠다', False)
    item = (await read(phone, 'screen'))['item']
    assert item['title'] == '배포' and item['by'] == '다른 에이전트'
    await phone.send_json(dict(t='screen_press', key=item['key'], label='없는 단추'))
    await phone.send_json(dict(t='screen_press', key=item['key'], label='멈추기'))
    await until(lambda: brain.screens.top['pressed'])
    said, _ = await call(client, token, 'show_screen', id='a', title='배포', blocks=blocks)
    assert said.endswith('사람이 누른 단추: 멈추기') and len(brain.screens.items) == 1
    await call(client, token, 'show_screen', id='b', title='둘째', blocks=blocks)
    assert '둘째' in (await call(client, token, 'show_screen', id='a', title='배포', blocks=blocks))[0]
    await phone.send_json(dict(t='screen_close', key=brain.screens.top['key']))
    await until(lambda: brain.screens.top['title'] == '배포')
    await call(client, token, 'show_screen', id='a', title='끝', blocks=blocks, seconds=.1)
    await until(lambda: not brain.screens.items)


async def test_screens_close_by_themselves_after_the_chosen_time(robot):  # noqa: F811
    brain, client = robot
    token = join(brain)
    from maju.screen import stay
    text, bar = [dict(type='text', text='x')], [dict(type='progress', value=50)]
    assert [stay(text, a, u) for a, u in ((0, 30), (10, 30), (300, 30), (0, 0), (60, 0))] == [30, 10, 30, 0, 60]
    assert stay(bar, 0, 30) == 600 and stay([dict(type='progress', value=100)], 0, 30) == 30
    brain.settings.screen_seconds = .2
    await call(client, token, 'show_screen', id='a', title='1', blocks=text)
    await call(client, token, 'show_screen', id='b', title='2', blocks=bar)
    await until(lambda: [s['name'] for s in brain.screens.items.values()] == ['b'])
    await call(client, token, 'close_screen')
    buttons = [dict(type='buttons', items=['네'])]
    await call(client, token, 'show_screen', id='c', title='3', blocks=buttons)
    job = asyncio.create_task(call(client, token, 'wait_press', id='c', seconds=1))
    await asyncio.sleep(.5)
    assert brain.screens.items and '아직' in (await job)[0]
    brain.settings.screen_seconds = 0
    await call(client, token, 'show_screen', id='d', title='4', blocks=text)
    await asyncio.sleep(.4)
    assert any(s['name'] == 'd' for s in brain.screens.items.values())


async def test_asking_waits_for_a_tap_and_closing_is_not_yes(robot):  # noqa: F811
    brain, client = robot
    token, phone = join(brain), await phone_on(client)
    await until(lambda: brain.phone_version == 9)
    job = asyncio.create_task(call(client, token, 'ask_person', question='배포할까요?', options=['배포하기', '나중에']))
    await until(lambda: brain.screens.top and brain.screens.top['waiting'])
    await phone.send_json(dict(t='screen_press', key=brain.screens.top['key'], label='배포하기'))
    assert await job == ('사람이 누른 단추: 배포하기', False) and not brain.screens.items
    said, _ = await call(client, token, 'ask_person', question='지울까요?', options=['지우기', '두기'], seconds=.05)
    name = brain.screens.top['name']
    assert '아직' in said and name in said
    job = asyncio.create_task(call(client, token, 'wait_press', id=name))
    await until(lambda: brain.screens.top['waiting'])
    await phone.send_json(dict(t='screen_close', key=brain.screens.top['key']))
    assert '허락으로 여기지 마라' in (await job)[0]


async def test_agents_cannot_touch_each_others_screens(robot):  # noqa: F811
    brain, client = robot
    one, two = join(brain), join(brain)
    blocks = [dict(type='text', text='x')]
    assert '끊겨' in (await call(client, one, 'show_screen', id='a', title='1', blocks=blocks))[0]
    await call(client, two, 'show_screen', id='a', title='2', blocks=blocks)
    await call(client, two, 'close_screen')
    assert [s['title'] for s in brain.screens.items.values()] == ['1']
    assert (await call(client, two, 'wait_press', id='a'))[1]


async def test_old_phone_app_is_told_to_update(robot):  # noqa: F811
    brain, client = robot
    token = join(brain)
    await phone_on(client, 8)
    await until(lambda: brain.phone_version == 8)
    said, bad = await call(client, token, 'show_screen', id='a', title='1', blocks=[dict(type='text', text='x')])
    assert bad and '새 버전' in said


async def test_saying_shows_a_subtitle(robot):  # noqa: F811
    brain, client = robot
    token, phone = join(brain), await phone_on(client)
    assert await call(client, token, 'say', text='다 됐어요') == ('말했다', False)
    while (m := await read(phone, 'say'))['text'] != '다 됐어요':
        pass
    assert brain.log[-1]['by'] == '다른 에이전트' and (await call(client, token, 'say', text='가'*301))[1]


async def test_press_without_a_waiting_tool_becomes_a_message(robot, monkeypatch):  # noqa: F811
    brain, client = robot
    phone, got = await phone_on(client), []
    await until(lambda: brain.phone_version == 9)
    brain.settings.brain = 'claude'
    monkeypatch.setattr(brain, 'start_talk', lambda text, began=None: got.append(text))
    await call(client, brain.voice_token, 'show_screen', id='a', title='점심', blocks=[dict(type='buttons', items=['김밥', '라면'])])
    await phone.send_json(dict(t='screen_press', key=brain.screens.top['key'], label='라면'))
    await until(lambda: got)
    assert '점심' in got[0] and '라면' in got[0]


async def test_console_connects_and_cuts_agents(robot, tmp_path):  # noqa: F811
    brain, client = robot
    brain.clients.home = tmp_path/'home'
    console = await client.ws_connect('/console', headers=ORIGIN)
    await console.send_json(dict(t='agent_add', kind='codex'))
    made = await read(console, 'agent_made')
    assert 'http_headers' in made['text'] and len(brain.clients.items) == 1
    await console.send_json(dict(t='skill', name='agents', on=True))
    here = tmp_path/'home/.agents/skills/maju/SKILL.md'
    await until(here.exists)
    await console.send_json(dict(t='agent_drop', id=made['id']))
    await until(lambda: not brain.clients.items)


def test_tokens_are_kept_only_as_hashes(tmp_path):
    c = Clients(tmp_path, tmp_path)
    for kind in KINDS:
        assert c.add(kind, 'http://127.0.0.1:8420/mcp')['text']
    token = json.loads(c.add('stdio', 'u')['text'])['mcpServers']['maju']['env']['MAJU_TOKEN']
    path = tmp_path/'agents.json'
    assert token not in path.read_text() and path.stat().st_mode & 0o777 == 0o600
    assert Clients(tmp_path, tmp_path).who(token)[1] == '다른 에이전트 3'
    assert [s['state'] for s in c.skills()] == ['none', 'none']
    c.teach('claude', True)
    (tmp_path/'.claude/skills/maju/SKILL.md').write_text('옛것')
    assert [s['state'] for s in c.skills()] == ['none', 'old']
    c.teach('claude', False)
    assert not (tmp_path/'.claude/skills/maju').exists() and (tmp_path/'.claude/skills').exists()


def test_skill_has_no_personal_settings():
    text = (Path(__file__).resolve().parents[2]/'skills/maju/SKILL.md').read_text()
    assert '/Users/' not in text and str(Path.home()) not in text
    assert text.startswith('---\nname: maju\ndescription: ')


async def test_new_agent_session_keeps_mcp_and_resets_approvals(robot, tmp_path):
    brain, _ = robot
    (tmp_path/'fake.py').write_text(FAKE)
    brain.agents.data = tmp_path
    brain.settings.update(dict(brain='acp', agent_command=f'{sys.executable} {tmp_path/"fake.py"}'))
    first = await brain.agents.ready()
    previous = first.mcp['token']
    assert brain.guest(previous)[0] == 'voice' and not (tmp_path/'agent-mcp.json').exists()
    brain.trusted.add('edit')
    brain.work = {'state': 'running'}
    with pytest.raises(ValueError):
        await brain.from_console(dict(t='agent_new'))
    brain.work = None
    assert first.pipe.alive
    result = await brain.from_console(dict(t='agent_new'))
    assert result['t'] == 'agent_started' and not first.pipe.alive and not brain.trusted
    assert brain.agents.now.pipe.alive and brain.agents.now.fresh
    assert brain.guest(previous) is None and brain.guest(brain.agents.now.mcp['token'])[0] == 'voice'
    assert brain.agents.now.folder == str(Path.home())
    assert '프로젝트' not in brain.situation()


async def test_codex_only_asks_for_active_turn_and_shows_actual_requested_permissions(tmp_path):
    asked, replies = [], []

    async def ask(title, text, **kwargs):
        asked.append(text)
        return True

    async def send(m):
        replies.append(m)

    agent = agents.Codex(tmp_path, '', False, '', {}, ask, None)
    agent.pipe.send = send
    agent.done = asyncio.get_running_loop().create_future()
    agent.id, agent.turn = 'here', 'current'
    for thread, turn in [('other', 'current'), ('here', 'stale'), ('here', 'current')]:
        await agent._request(1, 'item/permissions/requestApproval', dict(threadId=thread, turnId=turn,
                             reason='run tests', permissions=dict(network=dict(enabled=True))))
    assert len(asked) == 1 and 'network' in asked[0] and 'run tests' in asked[0]
    assert [bool(m['result']['permissions']) for m in replies] == [False, False, True]


async def test_failed_start_is_retried_and_stop_works_while_starting(robot, tmp_path):  # noqa: F811
    brain, client = robot
    bad = tmp_path/'bad.py'
    bad.write_text('import json,sys\nfor l in sys.stdin:\n    m=json.loads(l)\n    print(json.dumps(dict(id=m["id"], **(dict(result={}) if m["method"]=="initialize" else dict(error=dict(message="Internal error", data="로그인 필요"))))), flush=True)\n')
    brain.settings.update(dict(brain='acp', agent_command=f'{sys.executable} {bad}'))
    for _ in range(2):
        brain.log.clear()
        brain.start_talk('안녕')
        await until(lambda: brain.log)
        assert '로그인 필요' in brain.log[-1]['text']
        await until(lambda: brain.talk.done())
    brain.settings.update(dict(agent_command='/bin/sleep 30'))
    brain.start_talk('안녕')
    await asyncio.sleep(.2)
    brain.start_talk('그만해')
    await until(lambda: brain.talk.done())


async def test_the_voice_agent_can_do_all_the_built_in_chat_can(robot):  # noqa: F811
    brain, client = robot
    phone = await phone_on(client)
    await until(lambda: brain.phone_version == 9)
    names = {t['name'] for t in brain.gate.tools('voice')}
    assert {t['name'] for t in brain.mind.tools(dict(kind='openai'))}-names <= {'show_page', 'show_card', 'start_task', 'task_status', 'message_task', 'stop_task'}
    assert 'set_face' not in {t['name'] for t in brain.gate.tools('someone')}
    brain.settings.screen = 'landscape'
    blocks = [dict(type='text', text='x')]
    assert '가로로 고정' in (await call(client, brain.voice_token, 'show_screen', id='a', title='1', blocks=blocks, layout='portrait'))[0]
    assert '바꿨다' in (await call(client, brain.voice_token, 'set_face', screen='portrait'))[0] and brain.settings.screen == 'portrait'
    await phone.close()


async def test_long_work_shows_small_and_only_questions_take_the_screen(robot):  # noqa: F811
    brain, client = robot
    brain.settings.brain = 'claude'
    phone = await phone_on(client)
    brain.work = dict(id=0, project='Claude Code', instruction='일', state='hidden', now='', result='', files=[], ask=None, began=0, ended=None)
    await brain.doing('Bash ls')
    while not (m := await read(phone, 'board'))['items']:
        pass
    assert m['items'][0]['key'] == 'voice' and brain.jobs_shown() == []
    job = asyncio.create_task(brain.ask_person('Bash', 'rm x', kind='Bash'))
    await until(lambda: brain.reply)
    assert brain.jobs_shown()[0]['state'] == 'permission'
    await brain.press_agent('once', None)
    assert await job and brain.jobs_shown() == []


def test_its_own_voice_is_not_a_person():
    from maju.server import HUSH, echoed
    said = '네, 주인님. 서울은 지금 맑고 기온은 영하 3도입니다. 오후에는 구름이 조금 끼겠고 밤에는 눈이 올 수 있으니 우산을 챙기시는 편이 좋겠습니다.'
    for back in ('기온은 영하 3도입니다', '오후에는 구름이 조금 끼겠고 밤에', '눈이 올 수 있으니 우산을 챙기시는', '오후에는 구름이 조금 키겠고 밤에는 누니'):
        assert echoed(back, said), back
    for person in ('아니 부산 날씨 알려 줘', '잠깐만', '그거 말고 내일은 어때?', '음악 틀어 줘', '그만해', '오늘 일정이 뭐야?', '타이머 십 분 맞춰 줘'):
        assert not echoed(person, said), person
    assert all(HUSH.match(x) for x in ('그만', '그만해 줘', '됐어.', '조용히 해', 'Stop!', '잠깐만')) and not HUSH.match('그만 자고 일어날 시간 알려 줘')


async def test_talking_over_it_stops_it_and_asks_again(robot, monkeypatch):  # noqa: F811
    brain, client = robot
    phone = await phone_on(client)
    heard, asked = [''], []

    async def hear(choice, pcm):
        return heard[0], 'local'
    monkeypatch.setattr(brain.ears, 'hear', hear)
    monkeypatch.setattr(brain, 'start_talk', lambda text, began=None: asked.append(text))
    brain.voiced = '오늘은 하루 종일 맑고 바람이 조금 붑니다'

    async def over(text):
        heard[0] = text
        await phone.send_json(dict(t='listen'))
        await phone.send_bytes(bytes(32000))
        await phone.send_json(dict(t='audio_end', cancel=False, auto=True, barge=True, gain=.1, aec=True))
        while (m := await phone.receive_json(timeout=3))['t'] not in ('go_on', 'hush'):
            pass
        return m['t']
    assert await over('하루 종일 맑고 바람이') == 'go_on' and not asked
    assert await over('') == 'go_on' and not asked
    assert await over('내일은 어때?') == 'hush'
    await until(lambda: asked == ['내일은 어때?'])
    assert await over('그만') == 'hush'
    await asyncio.sleep(.1)
    assert asked == ['내일은 어때?']
    await phone.close()


async def test_looking_at_it_is_enough_to_be_heard(robot, monkeypatch):  # noqa: F811
    brain, client = robot
    phone, asked, said = await phone_on(client), [], ['불 좀 꺼 줄래?']
    monkeypatch.setattr('maju.server.ready', lambda name: True)
    monkeypatch.setattr(brain, 'start_talk', lambda text, began=None: asked.append(text))

    async def wake(pcm, names):
        return None, ''

    async def hear(choice, pcm):
        return said[0], 'local'
    monkeypatch.setattr(brain.ears, 'wake', wake)
    monkeypatch.setattr(brain.ears, 'hear', hear)

    async def speak(gaze):
        await phone.send_json(dict(t='listen'))
        await phone.send_bytes(bytes(32000))
        await phone.send_json(dict(t='audio_end', cancel=False, auto=True, gaze=gaze))
        await asyncio.sleep(.1)
    await speak(False)
    assert not asked
    await speak(True)
    assert asked == ['불 좀 꺼 줄래?']
    said[0] = '음.'
    await speak(True)
    brain.settings.gaze, said[0] = False, '이건 너한테 한 말 아니야'
    await speak(True)
    assert len(asked) == 1
    await phone.close()


async def test_notices_dozing_and_wakes_only_when_asked(robot, monkeypatch):  # noqa: F811
    brain, _ = robot
    now, asked, moved = [1000.], [], []
    monkeypatch.setattr('maju.server.time.monotonic', lambda: now[0])
    monkeypatch.setattr(brain, 'start_talk', lambda text, *, automatic: asked.append((text, automatic)))

    async def react(mood=None, move=None):
        moved.append(mood)
    monkeypatch.setattr(brain, 'react', react)

    def watch(seconds, **face):
        for _ in range(int(seconds*5)):
            now[0] += .2
            brain.watch_eyes(dict(dist=.5, facing=True, eyes=.9) | face)
    watch(20)
    watch(10, eyes=.1)
    assert not brain.drowsy
    watch(30, eyes=.1, facing=False)
    assert not brain.drowsy
    watch(20, eyes=.1)
    await asyncio.sleep(0)
    assert brain.drowsy and moved == ['sleepy'] and not asked
    watch(20)
    assert not brain.drowsy
    now[0] += 700
    brain.settings.nudge = True
    watch(20, eyes=.1)
    assert len(asked) == 1 and '졸고' in asked[0][0] and asked[0][1]
