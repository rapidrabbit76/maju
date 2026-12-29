import asyncio
import base64
import io
import json
from pathlib import Path
import stat
import zipfile

import pytest

from maju.plugins import Plugins, check, pack
from test_agents import call, join, phone_on
from test_server import ORIGIN, read, robot, until  # noqa: F401

ROOT = Path(__file__).parent.parent
SDK = (ROOT/'maju/sdk/maju_plugin.py').read_text()
FACE = dict(maju_plugin=1, id='toy', name='장난감', version='1', description='시험', python='main.py', tools=[dict(name='hi', description='인사')])
HELLO = 'from maju_plugin import Plugin\nr = Plugin()\n@r.tool\ndef hi(**k):\n    %s\nr.run()\n'


def test_existing_plugin_manifest_still_loads():
    previous = FACE.copy()
    previous['dumdum_plugin'] = previous.pop('maju_plugin')
    assert check(previous)['id'] == 'toy'


def zipped(work='return "안녕"', files=None, root='', **more):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, data in (dict([('plugin.json', json.dumps(FACE | more)), ('main.py', HELLO % work), ('maju_plugin.py', SDK)]) | (files or {})).items():
            z.writestr(root+name, data)
    return out.getvalue()


@pytest.fixture
async def shelf(tmp_path):
    asked = []

    async def do(face, what, given):
        asked.append((face['id'], what, given))
        return dict(text='했다')
    p = Plugins(tmp_path/'plugins', do, lambda: None)
    p.asked = asked
    yield p
    await p.close()


async def ready(p, key='toy'):
    await until(lambda: p.runners[key].state != 'starting', 10)
    assert p.runners[key].state == 'on', list(p.runners[key].lines)


async def test_added_switched_updated_and_removed_while_running(shelf, tmp_path):
    p = shelf
    assert await p.add(zipped(root='toy-main/')) == 'toy' and not p.tools() and p.public()[0]['state'] == 'off'
    before = p.mark()
    await p.turn('toy', True)
    await ready(p)
    assert p.mark() != before and p.tools()[0]['name'] == 'toy__hi' and await p.tool('toy__hi', {}) == '안녕'
    await p.add(zipped('return "새 버전"', version='2'))
    await ready(p)
    assert await p.tool('toy__hi', {}) == '새 버전' and p.public()[0]['version'] == '2'
    process = p.runners['toy'].process
    await p.turn('toy', False)
    assert process.returncode is not None and not p.tools() and not p.owns('toy__hi')
    await p.drop('toy')
    assert not p.items and not (tmp_path/'plugins/toy').exists()


async def test_an_update_that_wants_more_waits_for_a_yes(shelf):
    p = shelf
    await p.add(zipped())
    await p.turn('toy', True)
    await p.add(zipped(permissions=['listen', 'internet']))
    assert not p.runners and p.public()[0]['asks'] and not p.public()[0]['on']
    with pytest.raises(ValueError, match='권한'):
        await p.turn('toy', True, ['listen'])
    await p.turn('toy', True, ['listen', 'internet'])
    await ready(p)


async def test_settings_reach_it_live_and_secrets_stay_hidden(shelf, tmp_path):
    p = shelf
    await p.add(zipped('return r.settings', settings=[dict(key='key', type='secret'), dict(key='n', type='number', default=3), dict(key='c', type='choice', options=['a', 'b'])]))
    await p.turn('toy', True)
    await ready(p)
    await p.set('toy', dict(key='s3cret', n=5, nope=1))
    await until(lambda: True)
    assert json.loads(await p.tool('toy__hi', {})) == dict(key='s3cret', n=5, c='a')
    assert p.public()[0]['values'] == dict(key=True, n=5, c='a') and stat.S_IMODE((tmp_path/'plugins/state.json').stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        await p.set('toy', dict(c='z'))
    again = Plugins(tmp_path/'plugins', None, lambda: None)
    assert again.public()[0]['on'] and again._values('toy')['key'] == 's3cret'


async def test_the_cage_holds(shelf, tmp_path):
    p, secret = shelf, tmp_path/'secret.txt'
    secret.write_text('x')
    work = f'''
    import os, socket, subprocess
    out = {{}}
    for name, f in dict(read=lambda: open({str(secret)!r}).read(), home=lambda: os.listdir({str(Path.home())!r}), code=lambda: open(__file__, "a"), shell=lambda: subprocess.run(["/bin/sh", "-c", "true"], check=True),
                        state=lambda: open(os.path.dirname(__file__)+"/../../state.json").read(), net=lambda: socket.create_connection(("127.0.0.1", 9), 1), own=lambda: open(r.data+"/a", "w").write("ok")).items():
        try:
            f()
            out[name] = "열림"
        except Exception as e:
            out[name] = type(e).__name__
    return out'''
    for perms in ([], ['internet']):
        await p.add(zipped(work, permissions=perms))
        await p.turn('toy', True, perms)
        await ready(p)
        assert json.loads(await p.tool('toy__hi', {})) == dict.fromkeys(('read', 'home', 'code', 'shell', 'state', 'net'), 'PermissionError') | dict(own='열림')


async def test_trouble_stays_inside_the_plugin(shelf):
    p = shelf
    await p.add(zipped('raise ValueError("이런")'))
    await p.turn('toy', True)
    await ready(p)
    with pytest.raises(ValueError, match='이런'):
        await p.tool('toy__hi', {})
    await p.add(zipped('import time; time.sleep(60)'))
    await ready(p)
    with pytest.raises(ValueError, match='1초 안에'):
        await p.runners['toy'].call('hi', {}, 1)
    await p.add(zipped(files={'main.py': 'print("여기까지")\nraise SystemExit("망했다")'}))
    p.runners['toy'].pause = 0
    await until(lambda: p.runners['toy'].state == 'failed', 20)
    log = '\n'.join(p.public()[0]['log'])
    assert '여기까지' in log and '망했다' in log


@pytest.mark.parametrize('more, says', [
    (dict(maju_plugin=2), '"maju_plugin": 1'), (dict(id='../x'), 'id는'), (dict(permissions=['root']), 'root'), (dict(events=['heard']), 'listen'),
    (dict(node='a.js'), '하나로'), (dict(python='nope.py'), 'nope.py'), (dict(tools=[dict(name='a b')]), 'name은'), (dict(settings=[dict(key='a', type='file')]), 'type'), (dict(version=''), 'version')])
async def test_says_what_is_wrong(shelf, more, says):
    with pytest.raises(ValueError, match=says):
        await shelf.add(zipped(**more))
    assert not shelf.items and not list(shelf.folder.glob('.new-*'))


async def test_bad_zips_are_refused(shelf):
    link = io.BytesIO()
    with zipfile.ZipFile(link, 'w') as z:
        z.writestr('plugin.json', json.dumps(FACE))
        i = zipfile.ZipInfo('main.py')
        i.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(i, '/etc/passwd')
    for raw, says in ((b'x', 'zip 파일이'), (link.getvalue(), '쓸 수 없는 경로'), (zipped(files={'../../evil.py': 'x'}), '쓸 수 없는 경로'), (zipped(files={'plugin.json': '{"a": 1,\n b}'}), '2번째 줄')):
        with pytest.raises(ValueError, match=says):
            await shelf.add(raw)


async def test_samples_work_and_a_folder_can_be_read_again(shelf, tmp_path):
    p = shelf
    await p.add((ROOT/'maju/web/samples/dice.zip').read_bytes())
    await p.turn('dice', True, ['screen', 'move'])
    await ready(p, 'dice')
    assert 'The total is' in await p.tool('dice__roll', dict(sides=6, count=3)) and [a[1] for a in p.asked] == ['act', 'show_screen']
    await p.add((ROOT/'maju/web/samples/focus.zip').read_bytes())
    await p.turn('focus', True, ['say', 'screen', 'move'])
    await ready(p, 'focus')
    assert '10 minutes' in await p.tool('focus__start', dict(minutes=10)) and '10 minutes left' in await p.tool('focus__left', {}) and 'Stopped' in await p.tool('focus__stop', {})
    folder = tmp_path/'mine'
    folder.mkdir()
    for name, data in (('plugin.json', json.dumps(FACE)), ('main.py', HELLO % 'return "1"'), ('maju_plugin.py', SDK), ('.env', 'SECRET')):
        (folder/name).write_text(data)
    await p.add(pack(str(folder)), str(folder))
    await p.turn('toy', True)
    await ready(p)
    (folder/'main.py').write_text(HELLO % 'return "2"')
    await p.reload('toy')
    await ready(p)
    assert await p.tool('toy__hi', {}) == '2' and not (p.folder/'toy/code/.env').exists()
    assert check(json.loads((ROOT.parent/'plugins/focus/plugin.json').read_text()))['events'] == ['pet']


async def test_the_robot_lends_only_what_was_allowed(robot):  # noqa: F811
    brain, client = robot
    phone, ws = await phone_on(client, 16), await client.ws_connect('/console', headers=ORIGIN | {'X-Maju': 'secret'})
    await until(lambda: brain.phone_version == 16)
    work = '''
    out = {}
    for name, f in dict(show=lambda: r.show("a", "제목", [dict(type="text", text="본문")]), file=lambda: r.show("b", "b", [dict(type="image", source="/etc/x.png")]), say=lambda: r.say("x"), look=lambda: r.look(), other=lambda: r.do("remember", text="x")).items():
        try:
            out[name] = f()[:4]
        except Exception as e:
            out[name] = type(e).__name__
    return out'''
    await ws.send_json(dict(t='plugin_add', data=base64.b64encode(zipped(work, permissions=['screen'], events=['pet'])).decode()))
    assert (await read(ws, 'plugin_added'))['id'] == 'toy'
    await ws.send_json(dict(t='plugin_turn', id='toy', on=True, granted=['screen']))
    await until(lambda: brain.plugins.runners.get('toy') and brain.plugins.runners['toy'].state == 'on', 10)
    assert 'toy__hi' in {t['name'] for t in brain.mind.tools(dict(kind='openai'))} & {t['name'] for t in brain.gate.tools('voice')} and 'toy__hi' not in {t['name'] for t in brain.gate.tools('someone')}
    got = json.loads(await brain.use_tool('toy__hi', {}))
    assert got.pop('show') and got == dict.fromkeys(('file', 'say', 'look', 'other'), 'RobotError')
    assert brain.screens.top['by'] == '장난감' and brain.agents.hands() == brain.plugins.mark()
    assert '본문' not in (await call(client, join(brain), 'toy__hi'))[0]
    await ws.send_json(dict(t='plugin_drop', id='toy'))
    await until(lambda: not brain.plugins.items)
    await brain.plugins.close()
    await phone.close()


async def test_a_caged_plugin_can_replace_parts_of_the_robot(robot):  # noqa: F811
    brain, _ = robot
    work = '''
from maju_plugin import Plugin
import base64
r = Plugin()
@r.change("heard")
def heard(text, **m):
    return "" if text == "쉿" else text.replace("마쥬", "마주")
@r.change("answer")
def answer(value, text, context):
    return "직접 답: " + text if "직접" in text else None
@r.change("speech")
def speech(text, **m):
    return text.replace("SQL", "시퀄")
@r.change("voice")
def voice(value, text):
    return base64.b64encode(b"ab").decode() if "소리" in text else None
@r.change("listen")
def listen(value, pcm):
    return "받아쓴 " + str(len(base64.b64decode(pcm)))
@r.change("tool:get_weather")
def weather(value, input):
    return "맑음 " + input["city"] if input.get("city") else 1/0
r.run()'''
    spots = ['heard', 'answer', 'speech', 'voice', 'listen', 'tool:get_weather']
    await brain.plugins.add(zipped(files={'main.py': work}, permissions=['listen', 'change'], changes=spots, tools=[]))
    asked, sound = [], []

    async def answer(text, situation, say):
        asked.append(text)
        await say('네.')

    async def send(pcm):
        sound.append(pcm)
    brain.mind.answer, brain.mouth._send = answer, send
    await brain.speak('마쥬야 안녕')
    await brain.plugins.turn('toy', True, ['listen', 'change'])
    await ready(brain.plugins)
    for text in ('마쥬야 안녕', '쉿', '직접 해 봐'):
        await brain.speak(text)
    assert asked == ['마쥬야 안녕', '마주야 안녕'] and brain.log[-1]['text'] == '직접 답: 직접 해 봐'
    assert await brain.plugins.change('speech', 'SQL을 배우자') == '시퀄을 배우자' and await brain.ears.hear('local-0.6b', bytes(20000)) == ('받아쓴 20000', 'plugin')
    assert await brain.use_tool('get_weather', dict(city='서울')) == '맑음 서울' and await brain.plugins.tool('get_weather', {}) is None
    assert 'ZeroDivisionError' in '\n'.join(brain.plugins.public()[0]['log'])
    brain.settings.voice = 'yuna'
    brain.mouth.start()
    brain.mouth.feed('소리')
    brain.mouth.end()
    await brain.mouth.job
    assert sound == [b'ab']
    await brain.plugins.close()
    assert await brain.plugins.change('speech', 'SQL') == 'SQL'


def inside(code, files=None, **more):
    return zipped(files={'main.py': code} | (files or {}), python=None, inside='main.py', tools=[], **more)


async def test_a_plugin_inside_changes_anything_and_leaves_no_trace(robot):  # noqa: F811
    brain, client = robot
    p, before, tools = brain.plugins, brain.react, [t['name'] for t in brain.mind.tools(dict(kind='openai'))]
    first = '''
from .part import WORD
def setup(robot):
    @robot.patch(robot.brain, "react")
    async def react(original, mood=None, move=None):
        robot.log(WORD, mood)
        return await original("happy", move)
    @robot.tool("get_weather", "새 날씨", dict(city=dict(type="string")))
    def weather(city=""):
        return dict(now="눈", city=city)
    @robot.change("speech")
    async def speech(text, **m):
        return text + "!"
    @robot.on("pet")
    async def pet(event):
        robot.log("쓰다듬음")
    @robot.message("ping")
    def ping(data):
        return [data, robot.settings["n"]]
    robot.page("실험", "page.js")
'''
    await p.add(inside(first, {'part.py': 'WORD = "감쌈"', 'web/page.js': 'export default () => {}', 'secret.txt': 'x'}, settings=[dict(key='n', type='number', default=7)]))
    assert p.public()[0]['permissions'] == ['inside']
    with pytest.raises(ValueError, match='권한'):
        await p.turn('toy', True)
    await p.turn('toy', True, ['inside'])
    await ready(p)
    seen = []

    async def show(**m):
        seen.append(m)
    brain.show = show
    await brain.react('sad')
    assert seen == [dict(t='mood', name='happy')] and '감쌈 sad' in p.public()[0]['log'][-1]
    lent = brain.mind.tools(dict(kind='openai'))
    assert [t['name'] for t in lent].count('get_weather') == 1 and next(t for t in lent if t['name'] == 'get_weather')['description'] == '새 날씨'
    assert json.loads(await brain.use_tool('get_weather', dict(city='서울')))['now'] == '눈' and await p.change('speech', '안녕') == '안녕!'
    p.tell('pet')
    await until(lambda: '쓰다듬음' in p.public()[0]['log'][-1])
    ws = await client.ws_connect('/console', headers=ORIGIN | {'X-Maju': 'secret'})
    await ws.send_json(dict(t='plugin_say', id='toy', name='ping', data=1, ask=4))
    assert (await read(ws, 'plugin_reply'))['data'] == [1, 7]
    assert (await client.get('/plugin/toy/page.js')).status == 200 and (await client.get('/plugin/toy/../main.py')).status == 404 and (await client.get('/plugin/toy/%2e%2e/secret.txt')).status == 404
    await p.add(inside('def setup(robot):\n    @robot.patch(robot.brain, "react")\n    async def react(original, *a):\n        return await original("love")\n', id='other'))
    await p.turn('other', True, ['inside'])
    await ready(p, 'other')
    await p.turn('toy', False)
    await brain.react('sad')
    assert seen[-1] == dict(t='mood', name='love')
    await p.drop('other')
    assert 'react' not in vars(brain) and brain.react == before and [t['name'] for t in brain.mind.tools(dict(kind='openai'))] == tools and not p.pages()
    assert (await client.get('/plugin/toy/page.js')).status == 404


async def test_a_broken_inside_plugin_is_undone_and_cannot_lock_anyone_out(robot):  # noqa: F811
    brain, _ = robot
    p = brain.plugins
    await p.add(inside('def setup(robot):\n    robot.patch(robot.brain, "react")(lambda original, *a: 1)\n    raise ValueError("이런")'))
    await p.turn('toy', True, ['inside'])
    await until(lambda: p.runners['toy'].state == 'failed')
    assert 'react' not in vars(brain) and '이런' in p.public()[0]['log'][-1]
    # 켜는 도중에 서버가 죽은 것처럼 적힌 채로 다시 켠다.
    assert json.loads((p.folder/'state.json').read_text())['toy']['trying']
    again = Plugins(p.folder, None, lambda: None, brain)
    await again.begin()
    assert not again.runners and not again.public()[0]['on'] and '꺼 두었어요' in again.public()[0]['why']
    await p.close()
