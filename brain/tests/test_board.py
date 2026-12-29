import asyncio
import base64
import json
import os
from pathlib import Path
import stat
import time

import aiohttp
import aiohttp.test_utils
import pytest

from maju import air, board, faces
from maju.board import Board, follow_opencode
from maju.hooks import EVENTS, Hooks
from maju.llm import Links, to_openai
from maju.mind import Mind, Photo, fade
from maju.settings import Settings
from test_agents import FAKE, call, join, phone_on, png
from test_server import ORIGIN, read, robot, until  # noqa: F401


@pytest.fixture
def desk():
    now, rung = [1000.], []

    async def changed():
        pass

    async def ring(i):
        rung.append((i['project'], i['state']))
    b = Board(changed, ring, lambda s: s == 'robot', lambda: now[0])
    b.now, b.rung = now, rung
    return b


def event(name, session='s', **more):
    return dict(hook_event_name=name, session_id=session, cwd='/Users/me/blog', **more)


async def test_board_follows_an_agent_and_only_rings_when_it_matters(desk, monkeypatch):
    monkeypatch.setattr(board, 'PATIENCE', .05)
    await desk.hear('claude', event('UserPromptSubmit', prompt='테스트\n고쳐 줘 token=abcdefgh'))
    i = desk.public()[0]
    assert (i['project'], i['state'], i['what']) == ('blog', 'work', '테스트 고쳐 줘 token=●●●')
    await desk.hear('claude', event('Stop'))
    assert desk.rung == []
    await desk.hear('claude', event('UserPromptSubmit', prompt='다시'))
    desk.now[0] += 30
    await desk.hear('claude', event('PermissionRequest', tool_name='Bash'))
    await desk.hear('claude', event('PostToolUse'))
    await asyncio.sleep(.1)
    assert desk.rung == [] and desk.public()[0]['state'] == 'work'
    await desk.hear('claude', event('PermissionRequest', tool_name='Bash'))
    await asyncio.sleep(.1)
    assert desk.rung == [('blog', 'wait')]
    await desk.hear('claude', event('PostToolUse'))
    await desk.hear('claude', event('Stop'))
    await desk.hear('claude', event('PostToolUse'))
    assert desk.rung[-1] == ('blog', 'done') and desk.public()[0]['state'] == 'done'


async def test_board_ignores_the_robot_itself_helpers_and_nonsense(desk):
    for e in (event('UserPromptSubmit', 'robot'), event('UserPromptSubmit', agent_id='x'), event('Other'), dict(hook_event_name='Stop'), {}):
        await desk.hear('claude', e)
    assert desk.public() == []
    for n in range(12):
        await desk.hear('codex', event('UserPromptSubmit', f's{n}'))
    await desk.hear('codex', event('PermissionRequest', 's3'))
    assert len(desk.public()) == 8 and desk.public()[0]['state'] == 'wait'
    await desk.hear('codex', event('SessionEnd', 's3'))
    assert not any(i['key'] == 'codex/s3' for i in desk.public())
    await desk.hear('codex', event('Stop', 's4'))
    await desk.hear('codex', event('SessionEnd', 's4'))
    assert 'codex/s4' in desk.items
    desk.now[0] += 8000
    await desk.tidy()
    assert desk.public() == []


async def test_opencode_needs_no_hook(desk, tmp_path, monkeypatch):
    lines = [dict(type='session.execution.started', data=dict(sessionID='a')), dict(type='session.execution.started', data=dict(sessionID='child')), dict(type='permission.asked', data=dict(sessionID='a'))]
    (tmp_path/'opencode').write_text('#!/bin/sh\ncat <<X\n'+'\n'.join('data: '+json.dumps(x) for x in lines)+'\ndata: 깨짐\nX\nexec sleep 5\n')
    (tmp_path/'opencode').chmod(0o755)
    monkeypatch.setenv('PATH', f'{tmp_path}:{os.environ["PATH"]}')

    async def api(method, path):
        return dict(data=dict(location=dict(directory='/x/api'), title='고치기', **(dict(parentID='a') if 'child' in path else {})))
    job = asyncio.create_task(follow_opencode(desk, api, lambda: True))
    await until(lambda: desk.public() and desk.public()[0]['state'] == 'wait')
    assert len(desk.public()) == 1 and desk.public()[0]['project'] == 'api' and desk.public()[0]['what'] == '고치기'
    job.cancel()
    await asyncio.gather(job, return_exceptions=True)


async def test_board_shutdown_waits_for_its_listener_to_exit(desk, monkeypatch):
    run = asyncio.create_subprocess_exec
    children = []
    async def launch(*args, **kwargs):
        child = await run('/bin/sleep', '10', **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(board.asyncio, 'create_subprocess_exec', launch)
    job = asyncio.create_task(follow_opencode(desk, None, lambda: True))
    try:
        await until(lambda: children)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        assert children[0].returncode is not None
    finally:
        for child in children:
            if child.returncode is None:
                child.kill()
                await child.communicate()


async def test_stopping_during_session_lookup_reaps_both_children(desk, monkeypatch):
    from maju.tasks import opencode
    run = asyncio.create_subprocess_exec
    children = []
    async def launch(*args, **kwargs):
        if not children:
            event = 'data: '+json.dumps(dict(type='session.execution.started', data=dict(sessionID='local')))
            child = await run('/bin/sh','-c','echo "$1"; exec sleep 10', 'test', event, **kwargs)
        else:
            child = await run('/bin/sleep', '10', **kwargs)
        children.append(child)
        return child
    monkeypatch.setattr(board.asyncio, 'create_subprocess_exec', launch)
    job = asyncio.create_task(follow_opencode(desk, opencode, lambda: True))
    try:
        await until(lambda: len(children) == 2)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        assert all(child.returncode is not None for child in children)
    finally:
        for child in children:
            if child.returncode is None:
                child.kill()
                await child.communicate()


def test_hooks_keep_what_was_there_and_come_off_cleanly(tmp_path, monkeypatch):
    monkeypatch.delenv('CODEX_HOME', raising=False)
    h = Hooks(8420, tmp_path)
    old = dict(model='opus', hooks=dict(Stop=[dict(hooks=[dict(type='command', command='mine')])], PreToolUse=[dict(matcher='Bash', hooks=[])]))
    path = tmp_path/'.claude/settings.json'
    path.parent.mkdir()
    path.write_text(json.dumps(old))
    path.chmod(0o600)
    h.set('claude', True)
    h.set('claude', True)
    new = json.loads(path.read_text())
    assert h.on('claude') and len(new['hooks']['Stop']) == 2 and new['model'] == 'opus' and set(EVENTS['claude']) <= set(new['hooks'])
    assert stat.S_IMODE((tmp_path/'.maju/hook').stat().st_mode) == 0o600 and h.token() not in path.read_text()
    h.set('claude', False)
    assert json.loads(path.read_text()) == old and not h.on('claude') and len(list((tmp_path/'.maju/backups').iterdir())) == 2
    h.set('codex', True)
    assert h.on('codex')
    h.set('codex', False)
    assert json.loads((tmp_path/'.codex/hooks.json').read_text()) == {}
    for bad in ('{', '[]', '{"hooks": []}', '{"hooks": {"Stop": 3}}'):
        path.write_text(bad)
        with pytest.raises(ValueError):
            h.set('claude', True)
        assert path.read_text() == bad


async def test_the_real_hook_script_reaches_the_board(robot, tmp_path):  # noqa: F811
    brain, client = robot
    brain.hooks = Hooks(client.port, tmp_path)
    brain.hooks.set('claude', True)

    async def fire(data, **env):
        p = await asyncio.create_subprocess_exec('/bin/sh', '-c', '"$HOME/.maju/event" claude', env=dict(HOME=str(tmp_path), PATH='/usr/bin:/bin', **env), stdin=-1, stdout=-1, stderr=-1)
        out, err = await p.communicate(json.dumps(data).encode())
        assert (p.returncode, out, err) == (0, b'', b'')
    await fire(event('UserPromptSubmit', prompt='안녕'), MAJU_SELF='1')
    assert not brain.board.items
    (tmp_path/'.curlrc').write_text('proxy = "http://127.0.0.1:1"\n')
    await fire(event('UserPromptSubmit', prompt='local only'), http_proxy='http://127.0.0.1:1')
    assert brain.board.items
    phone = await phone_on(client, 12)
    await fire(event('UserPromptSubmit', prompt='안녕'))
    while not (m := await read(phone, 'board'))['items']:
        pass
    assert m['items'][0]['project'] == 'blog' and 'ago' in m['items'][0]
    r = await client.post('/hook/claude', json={}, headers={'X-Maju-Hook': 'wrong'})
    assert r.status == 401 and (await client.post('/hook/claude', json={})).status == 401
    await phone.send_json(dict(t='board_clear'))
    await fire(event('Stop'))
    await until(lambda: brain.board.public()[0]['state'] == 'done')


# 카메라


async def test_look_takes_one_photo_and_only_when_allowed(robot):  # noqa: F811
    brain, client = robot
    with pytest.raises(ValueError):
        await brain.look()
    phone = await phone_on(client, 12)
    await until(lambda: brain.phone_version == 12)
    data = base64.b64encode(png((40, 30))).decode()
    job = asyncio.create_task(brain.look())
    await read(phone, 'photo')
    await phone.send_json(dict(t='photo', data=data))
    assert isinstance(await job, Photo)
    job = asyncio.create_task(brain.look())
    await read(phone, 'photo')
    await phone.send_json(dict(t='photo', data=''))
    with pytest.raises(ValueError, match='취소'):
        await job
    brain.settings.allow_look = False
    with pytest.raises(ValueError, match='권한'):
        await brain.use_tool('look', {})


async def test_other_agents_need_a_tap_before_a_photo(robot):  # noqa: F811
    brain, client = robot
    token, phone = join(brain), await phone_on(client, 12)
    await until(lambda: brain.phone_version == 12)

    async def ask(label):
        job = asyncio.create_task(call(client, token, 'look'))
        await until(lambda: brain.screens.top and brain.screens.top['waiting'])
        await phone.send_json(dict(t='screen_press', key=brain.screens.top['key'], label=label))
        return job
    said, bad = await (await ask('안 돼요'))
    assert bad and '허락하지' in said
    job = await ask('찍기')
    await read(phone, 'photo')
    await phone.send_json(dict(t='photo', data=base64.b64encode(png((9, 9))).decode()))
    assert (await job) == ('방금 찍은 사진이다', False)


async def test_photo_consent_cannot_be_reused_by_another_agent_or_after_revocation(robot):
    brain, client = robot
    one, two, phone = join(brain), join(brain), await phone_on(client, 12)
    await until(lambda: brain.phone_version == 12)
    first = asyncio.create_task(call(client, one, 'look'))
    await until(lambda: brain.screens.top and brain.screens.top['waiting'])
    prompt = brain.screens.top.copy()
    second = asyncio.create_task(call(client, two, 'look'))
    try:
        await until(lambda: second.done() or brain.screens.top['by'] != prompt['by'])
        assert second.done() and (await second)[1] and brain.screens.top['by'] == prompt['by']
        brain.clients.drop(next(iter(brain.clients.items)))
        await phone.send_json(dict(t='screen_press', key=prompt['key'], label='찍기'))
        await until(lambda: first.done() or brain.shot)
        assert not brain.shot and (await first)[1]
    finally:
        await brain.screens.close('look')
        await asyncio.gather(first, second, return_exceptions=True)
        await phone.close()


async def test_replacing_a_phone_ends_an_unfinished_photo(robot):
    brain, client = robot
    first = await phone_on(client, 12)
    await until(lambda: brain.phone_version == 12)
    shot = asyncio.create_task(brain.look())
    await read(first, 'photo')
    second = await phone_on(client, 12)
    await second.send_json(dict(t='photo', data=base64.b64encode(png((9, 9))).decode()))
    with pytest.raises(ValueError):
        await shot
    assert not brain.shot and not brain.screens.top


def test_photos_are_sent_in_each_api_style_and_forgotten_later():
    shot = dict(role='user', content=[dict(type='tool_result', tool_use_id='1', content=Photo('QUJD').blocks())])
    sent = to_openai('s', [shot])
    assert sent[1]['role'] == 'tool' and isinstance(sent[1]['content'], str) and sent[2]['content'][0]['image_url']['url'] == 'data:image/jpeg;base64,QUJD'
    history = [dict(role='user', content='이게 뭐야?'), shot, *[dict(role='user', content=str(n)) for n in range(2)]]
    fade(history)
    assert isinstance(shot['content'][0]['content'], list)
    history.append(dict(role='user', content='3'))
    fade(history)
    assert 'QUJD' not in json.dumps(history)


# 얼굴


def test_made_faces_are_kept_in_range():
    f = faces.read('{"name": " 곰  돌이 ", "wide": 99, "color": "#FFD34F", "mouth": "<b>", "extra": 1}')
    assert f['name'] == '곰 돌이' and f['wide'] == 1.6 and f['color'] == '#ffd34f' and f['mouth'] == 'none' and 'extra' not in f
    for bad in ('', '[]', '{}', '{"name":"a","color":"red"}', '{"name":"a","wide":"1"}', '{"name":"a","tall":NaN}', '['*3000):
        with pytest.raises(ValueError):
            faces.read(bad)


async def test_a_made_face_reaches_the_phone_and_survives_restart(robot, tmp_path):  # noqa: F811
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    assert 'mine' not in await read(phone, 'config')
    console = await client.ws_connect('/console', headers=ORIGIN)
    await console.send_json(dict(t='face_save', face=dict(name='곰')))
    m = await read(phone, 'config')
    assert m['face'] == 'custom' and m['mine']['name'] == '곰'
    from maju.settings import load, save
    save(brain.settings, tmp_path/'s.json')
    assert load(tmp_path/'s.json').face == brain.settings.face
    face = next(t for t in brain.mind.tools(dict(kind='openai')) if t['name'] == 'set_face')['input_schema']['properties']['face']
    assert brain.settings.face in face['enum']
    await console.send_json(dict(t='face_drop', id=brain.settings.face))
    assert (await read(phone, 'config'))['face'] == 'round' and brain.settings.faces == []


# 무선


async def test_air_opens_only_the_phone_door(robot, tmp_path, monkeypatch):  # noqa: F811
    brain, client = robot
    site = air.web.TCPSite
    monkeypatch.setattr(air.web, 'TCPSite', lambda runner, host, port, **kw: site(runner, '127.0.0.1', port, **kw))
    monkeypatch.setattr(air, 'addresses', lambda: ['127.0.0.1'])
    async def no_advertisement(*args, **kwargs):
        return None
    monkeypatch.setattr(air.asyncio, 'create_subprocess_exec', no_advertisement)
    port = aiohttp.test_utils.unused_port()
    brain.air = air.Air(tmp_path, port, brain.phone_socket, brain.app_file, brain.leave_air)
    await brain.air.set(True)
    card, base = brain.air.card(), f'https://127.0.0.1:{port}'
    assert card['on'] and len(card['pin']) == 64 and stat.S_IMODE((tmp_path/'air.key').stat().st_mode) == 0o600
    pin = aiohttp.Fingerprint(bytes.fromhex(card['pin']))
    async with aiohttp.ClientSession() as h:
        for path in ('/', '/console', '/api/state', '/api/health', '/web/app.js'):
            assert (await h.get(base+path, ssl=pin)).status == 404
        assert (await h.post(base+'/mcp', ssl=pin)).status == 404 and (await h.get(base+'/phone', ssl=pin)).status == 403
        with pytest.raises(aiohttp.ServerFingerprintMismatch):
            await h.get(base+'/phone', ssl=aiohttp.Fingerprint(bytes(32)))
        phone = await h.ws_connect(base+'/phone', headers={'X-Maju': 'secret'}, ssl=pin)
        await read(phone, 'air')
        assert brain.wireless
        await asyncio.wait_for(brain.air.set(False), 6)
        await until(lambda: brain.phone is None)
    assert air.certificate(tmp_path)[2] == card['pin']


# 늘 켜 두는 에이전트


@pytest.mark.parametrize('resume', [False, True])
async def test_the_chosen_agent_starts_at_home_and_optionally_resumes(robot, tmp_path, resume):  # noqa: F811
    import sys
    from maju.agents import Agents
    (tmp_path/'fake.py').write_text(FAKE)
    s = Settings(brain='acp', agent_command=f'{sys.executable} {tmp_path/"fake.py"}')
    assert not s.agent_resume
    s.agent_resume = resume

    def make():
        return Agents(s, 'T', 'http://x/mcp', lambda: '성격', None, None, tmp_path)

    async def heard(a, text):
        said = []

        async def say(p):
            said.append(p)
        await a.answer(text, '', say)
        return ''.join(said)
    one = make()
    assert one.place() == Path.home() and await heard(one, '안녕') == '첫말'
    assert await heard(one, '이어서') == '이어서'
    await one.close()
    two = make()
    assert await heard(two, '또') == ('이어서' if resume else '첫말')
    await two.forget()
    three = make()
    assert await heard(three, '안녕') == '첫말'
    await three.forget()


async def test_allowing_for_this_chat_stops_asking(robot):  # noqa: F811
    brain, _ = robot
    brain.work = dict(state='running', ask=None)
    job = asyncio.create_task(brain.ask_person('셸', 'ls', kind='execute'))
    await until(lambda: brain.reply)
    await brain.press_agent('always', None)
    assert await job is True and await brain.ask_person('셸', 'pwd', kind='execute') is True
    job = asyncio.create_task(brain.ask_person('수정', 'a', kind='edit'))
    await until(lambda: brain.reply)
    await brain.press_agent('reject', None)
    assert await job is None


async def test_turning_and_then_looking_happens_in_one_answer(monkeypatch):
    done, said = [], []

    async def use(name, given):
        done.append(name)
        return '돌리는 중이다'
    mind = Mind(Settings(), use)
    turns = [[dict(type='text', text='뒤를 볼게요.'), dict(type='tool_use', id='1', name='move_head', input={})], [dict(type='tool_use', id='2', name='look', input={})],
             [dict(type='text', text='책장이 있어요.')]]

    async def turn(http, situation, say):
        return turns.pop(0)
    monkeypatch.setattr(mind, '_turn', turn)

    async def say(piece):
        said.append(piece)
    await mind.answer('뒤에 뭐 있어?', '', say)
    assert done == ['move_head', 'look'] and not turns


async def test_photo_waits_until_the_head_has_stopped(robot):  # noqa: F811
    brain, client = robot
    phone = await phone_on(client, 12)
    await until(lambda: brain.phone_version == 12)
    still = [False]
    brain.body.goal = dict(brain.body.motors.pos)
    brain.body.state = 'standing'
    brain.body.aim = lambda moves, hold: False
    brain.body.settled = lambda: still[0]
    job = asyncio.create_task(brain.look())
    await asyncio.sleep(.3)
    with pytest.raises(asyncio.TimeoutError):
        while (await phone.receive_json(timeout=.3))['t'] != 'photo':
            pass
    still[0] = True
    await read(phone, 'photo')
    await phone.send_json(dict(t='photo', data=base64.b64encode(png((9, 9))).decode()))
    assert isinstance(await job, Photo)
    brain.body.state = 'resting'


async def test_the_ai_hears_what_the_phone_feels(robot):  # noqa: F811
    brain, _ = robot
    assert '폰이 느낀 것' not in brain.situation()
    brain.senses.update(face=dict(yaw=0, pitch=0, dist=.52), battery=80, near=True, phone_temp=44)
    brain.bumps.append(time.monotonic())
    assert '사람까지 약 0.5 m, 화면 바로 앞에 무언가 있음, 폰 배터리 80%, 폰이 뜨거움(44도), 조금 전에 누가 건드림' in brain.situation()
