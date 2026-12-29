import asyncio
import sys
from types import SimpleNamespace

from aiohttp.test_utils import TestClient, TestServer
import pytest

from maju import llm, mind, server
from maju.settings import Settings, load, save
from test_server import ORIGIN, read, robot, until  # noqa: F401


async def test_weather_requires_a_city_and_clearing_it_stops_refresh(robot, tmp_path, monkeypatch):
    brain, _ = robot
    path = tmp_path/'settings.json'
    calls = []

    async def fetch(city):
        calls.append(city)
        return dict(city=city, sky='맑음')

    monkeypatch.setattr(mind, '_fetch_weather', fetch)
    monkeypatch.setattr(mind, '_kept', {})
    assert load(path).city == '' and '사는 곳' not in brain.situation()
    for given in ({}, {'city': '  '}):
        with pytest.raises(ValueError, match='도시'):
            await brain.use_tool('get_weather', given)
    assert not calls
    assert (await brain.use_tool('get_weather', dict(city='Oslo')))['city'] == 'Oslo'
    assert not brain.settings.city and 'Oslo' not in brain.situation()
    save(Settings(city='Paris'), path)
    brain.settings.update(dict(city=load(path).city))
    assert 'Paris' in brain.situation()
    visits = []

    async def refresh(city):
        visits.append(city)
        await mind.weather(city)

    async def tick(seconds):
        if not brain.settings.city:
            raise asyncio.CancelledError
        brain.settings.update(dict(city='  '))

    monkeypatch.setattr(server, 'weather', refresh)
    with monkeypatch.context() as local, pytest.raises(asyncio.CancelledError):
        local.setattr(asyncio, 'sleep', tick)
        await brain.sky()
    assert visits == ['Paris'] and calls == ['Oslo', 'Paris']
    assert 'Paris' not in brain.situation() and '지금 날씨' not in brain.situation()


def test_fake_without_phone_is_an_isolated_demo(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('demo tried to access local data, devices or services')

    for name in ('load', 'private', 'write_private', 'boards', 'Motors', 'adb', 'nearby', 'keep_phone'):
        monkeypatch.setattr(server, name, unexpected)
    monkeypatch.setattr(llm, 'proxy_key', unexpected)
    monkeypatch.setattr(server.Hooks, 'on', unexpected)
    monkeypatch.setattr(server.Clients, 'skills', unexpected)
    monkeypatch.setattr(server.Shelf, 'state', unexpected)
    monkeypatch.setenv('ELEVENLABS_API_KEY', 'example')
    monkeypatch.setenv('MAJU_LANG', 'ko')
    monkeypatch.setenv('MAJU_DATA', str(tmp_path))
    monkeypatch.setattr(sys, 'argv', ['maju.server', '--fake', '--no-phone'])
    folders = []

    async def check(brain, phone):
        folders.append(brain.auth.folder)
        assert not phone and isinstance(brain.body.motors, server.FakeMotors)
        assert not brain.ears.eleven_key() and not brain.mind.links.data['active']
        async with TestClient(TestServer(server.build(brain, phone))) as client:
            assert (await client.get('/phone', headers={'X-Maju': brain.token})).status == 404
            assert (await client.post('/api/create', headers=ORIGIN, json={})).status == 404
            ws = await client.ws_connect('/console', headers=ORIGIN)
            assert (await read(ws, 'hello'))['demo']
            assert (await read(ws, 'setup'))['onboarded']
            await ws.send_json(dict(t='phones'))
            assert (await read(ws, 'phones'))['items'] == []
            for message in (dict(t='set', values=dict(brain='acp')), dict(t='air', on=True), dict(t='eleven', key='test'),
                            dict(t='shelf', name='qwen', do='get'), dict(t='plugin_link', folder='.'), dict(t='arm', do='connect')):
                await ws.send_json(message)
                assert (await read(ws, 'error'))['text']
            assert brain.settings.brain == 'builtin' and not brain.air.on
            await ws.send_json(dict(t='set', values=dict(face='cat')))
            assert (await read(ws, 'settings'))['settings']['face'] == 'cat'
            await ws.send_json(dict(t='react', mood='happy'))
            assert (await read(ws, 'mirror'))['say']['name'] == 'happy'
            await ws.send_json(dict(t='stand'))
            await until(lambda: brain.body.state == 'rising')
            await ws.send_json(dict(t='lie'))
            await ws.close()

    monkeypatch.setattr(server, 'serve', check)
    server.main()
    assert folders and not folders[0].exists() and not list(tmp_path.iterdir())


def test_sensitive_files_are_private_after_replacement_and_restart(tmp_path, monkeypatch):
    folder = tmp_path/'data'
    path = folder/'settings.json'
    save(Settings(city='Paris'), path)
    assert folder.stat().st_mode & 0o077 == 0 and path.stat().st_mode & 0o077 == 0
    path.chmod(0o644)
    assert load(path).city == 'Paris' and path.stat().st_mode & 0o077 == 0
    monkeypatch.setattr(server, 'DATA', folder)
    (folder/'token').write_text('')
    assert server.private('token', lambda: 'fresh') == 'fresh'
    assert (folder/'token').stat().st_mode & 0o077 == 0
    for name in ('usage.db', 'agent-session.json', 'agent-mcp.json'):
        (folder/name).touch(mode=0o644)
        (folder/name).chmod(0o644)
    server.Usage(folder/'usage.db').db.close()
    agent = server.Agents(Settings(brain='acp', agent_resume=True), 'secret', 'url', None, None, None, folder)
    agent._note(SimpleNamespace(id='session'))
    agent._file()
    for name in ('usage.db', 'agent-session.json', 'agent-mcp.json'):
        assert (folder/name).stat().st_mode & 0o077 == 0


async def test_console_account_is_separate_from_phone_authentication(robot):
    brain, client = robot
    await brain.auth.create('tester', 'fake-password')
    assert (await client.get('/console', headers=ORIGIN | {'X-Maju': brain.token})).status == 401


@pytest.mark.parametrize('contents', ['{', '{}', '[]'])
def test_unreadable_account_does_not_open_a_fresh_console(tmp_path, contents):
    (tmp_path/'account.json').write_text(contents)
    with pytest.raises(ValueError):
        server.Auth(tmp_path)


async def test_session_creation_is_exclusive(tmp_path):
    auth = server.Auth(tmp_path)
    made = await asyncio.gather(auth.create('first', 'password1'), auth.create('second', 'password2'), return_exceptions=True)
    assert sum(isinstance(m, ValueError) for m in made) == 1 and len(auth.sessions) == 1


async def test_approval_buttons_cannot_answer_other_prompts(robot):
    brain, _ = robot
    brain.work = dict(state='running', ask=None)
    for choices, button, choice in [(None, 'answer', 'yes'), (['left', 'right'], 'always', None), (['left', 'right'], 'answer', 'other')]:
        job = asyncio.create_task(brain.ask_person('title', 'details', choices))
        await until(lambda: brain.reply)
        await brain.press_agent(button, choice)
        if not brain.reply.done():
            await brain.press_agent('reject', None)
        assert await job is None and not brain.trusted


async def test_display_log_redacts_credentials_and_forget_clears_replay(robot):
    brain, client = robot
    ws = await client.ws_connect('/console', headers=ORIGIN)
    await read(ws, 'hello')
    await brain.note('오류', 'token=token123 Bearer abcdef1234 x-api-key: example123')
    entry = (await read(ws, 'log'))['entry']
    assert all(key not in entry['text'] for key in ('token123', 'abcdef1234', 'example123'))
    brain.voiced, brain.queued = 'old speech', 'pending'
    await brain.from_console(dict(t='forget'))
    assert not brain.log and not brain.voiced and not brain.queued
    await read(ws, 'log_clear')
    await ws.close()
    ws = await client.ws_connect('/console', headers=ORIGIN)
    assert not (await read(ws, 'hello'))['log']
    await ws.close()


def test_local_proxy_key_does_not_follow_an_edited_address(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, 'proxy_key', lambda: 'local-example')
    links = llm.Links(tmp_path)
    assert links.get('cliproxy')['key'] == 'local-example'
    links.save(links.draft('cliproxy', 'http://192.168.0.5:8317'))
    assert not llm.Links(tmp_path).get()['key']
    with pytest.raises(ValueError):
        llm.clean_url('https://:password@example.com')


async def test_changing_provider_drops_old_history_only_on_success(robot, monkeypatch):
    brain, _ = robot
    brain.mind.history = [dict(role='user', content='private')]

    async def trial(link, model):
        if model == 'wrong':
            raise RuntimeError('rejected '+link['key'])
        return .2, True

    messages = []

    async def tell(**message):
        messages.append(message)

    monkeypatch.setattr(brain.mind, 'trial', trial)
    monkeypatch.setattr(brain, 'tell_consoles', tell)
    details = dict(name='openai', key='key-example')
    await brain.connect_llm('llm_save', details | dict(model='wrong'))
    assert brain.mind.history and 'key-example' not in messages[-1]['text']
    await brain.connect_llm('llm_save', details | dict(model='ok'))
    assert not brain.mind.history
