import asyncio
import json

from aiohttp import web
from aiohttp.test_utils import TestServer
import pytest

from maju import models as shelf_models
from maju import server
from maju.llm import Links, clean_url, models, to_openai
from maju.mind import Mind
from maju.models import Shelf
from maju.motors import FakeMotors
from maju.server import Brain
from maju.settings import Settings


def chunk(**delta):
    return b'data: '+json.dumps(dict(choices=[dict(index=0, delta=delta)])).encode()+b'\n\n'


def call(i, id=None, name=None, args='', **more):
    return dict(index=i, function={k: v for k, v in dict(name=name, arguments=args).items() if v is not None}) | (dict(id=id) if id else {}) | more


@pytest.fixture
async def api():
    """OpenAI 방식 서버. replies에 넣은 조각을 차례로 흘려보낸다."""
    box = dict(asked=[], keys=[], replies=[], status=200)

    async def chat(request):
        box['asked'].append(await request.json())
        box['keys'].append(request.headers.get('Authorization'))
        if box['status'] != 200:
            return web.json_response(dict(error=dict(message='bad key')), status=box['status'])
        r = web.StreamResponse(headers={'Content-Type': 'text/event-stream'})
        await r.prepare(request)
        for c in box['replies'].pop(0):
            await r.write(c)
        await r.write(b'data: [DONE]\n\n')
        return r

    async def listing(request):
        box['keys'].append(request.headers.get('Authorization'))
        return web.json_response(dict(data=[dict(id=i) for i in ('b-chat', 'a-chat', 'text-embedding-3', 'gpt-image-2', 'whisper-1')]))
    app = web.Application()
    app.add_routes([web.post('/v1/chat/completions', chat), web.get('/v1/models', listing)])
    async with TestServer(app) as s:
        box['url'] = str(s.make_url('/v1'))
        yield box


async def quiet(*_):
    pass


async def test_talks_and_uses_tools_over_an_openai_api(api):
    links = Links(None)
    links.save(links.draft('custom', api['url'], 'openai', 'k1'))
    used, said = [], []

    async def use(name, given):
        used.append((name, given))
        return '했다'

    async def say(piece):
        said.append(piece)
    api['replies'] = [
        [chunk(role='assistant', content='찾아'), chunk(content='볼게!'),
         chunk(tool_calls=[call(0, 'c1', 'act', '{"mood":"hap', extra_content=dict(google=dict(thought_signature='s')))]),
         chunk(tool_calls=[call(0, args='py","move":"nod"}')]), chunk(tool_calls=[call(1, 'c2', 'get_weather', '{}')])],
        [chunk(content='맑아')]]
    mind = Mind(Settings(model='a-chat'), use, links)
    await mind.answer('날씨', '상황', say)
    assert ''.join(said) == '찾아볼게! 맑아' and used == [('act', dict(mood='happy', move='nod')), ('get_weather', {})]
    second = api['asked'][1]['messages']
    assert [m['role'] for m in second] == ['system', 'user', 'assistant', 'tool', 'tool']
    assert second[2]['tool_calls'][0]['extra_content'] == dict(google=dict(thought_signature='s')) and second[3]['tool_call_id'] == 'c1'
    assert api['keys'][0] == 'Bearer k1' and 'search_web' not in [t['function']['name'] for t in api['asked'][0]['tools']]


async def test_calls_that_share_an_index_stay_apart(api):
    links = Links(None)
    link = links.draft('custom', api['url'], 'openai', '')
    api['replies'] = [[chunk(tool_calls=[call(0, 'a', 'x', '{"n":1}')]), chunk(tool_calls=[call(0, 'b', 'y', '{"n":2}')])]]
    made = await Mind(Settings(), quiet, links).trial(link, 'm')
    assert made[1] and api['keys'] == [None]


async def test_model_list_drops_what_cannot_talk(api):
    assert await models(Links(None).draft('custom', api['url'], 'openai', 'k')) == ['a-chat', 'b-chat']


def test_saved_key_never_goes_to_another_server(tmp_path):
    links = Links(tmp_path)
    links.save(links.draft('openai', '', '', 'secret-key'))
    assert links.draft('openai')['key'] == 'secret-key'
    assert links.draft('openai', 'https://evil.example/v1')['key'] == ''
    assert links.draft('openai', 'https://api.openai.com:444/v1')['key'] == ''
    assert 'secret-key' not in json.dumps(links.public()) and (tmp_path/'llm.json').stat().st_mode & 0o77 == 0
    assert Links(tmp_path).get()['key'] == 'secret-key'


def test_keys_only_travel_over_https_outside_home():
    for good in ('https://api.example.com/v1/', 'http://127.0.0.1:11434/v1', 'http://192.168.0.5:8080', 'http://100.90.1.2:1'):
        assert clean_url(good) == good.rstrip('/')
    for bad in ('http://api.example.com/v1', 'ftp://x', 'https://user:pw@x.com', 'api.example.com', 'https://x.com/?key=1'):
        with pytest.raises(ValueError):
            clean_url(bad)


async def test_saved_only_after_the_model_answers(api):
    links = Links(None)
    links.data['active'] = 'cliproxy'
    brain = Brain(FakeMotors(), Settings(model='old'), 'secret', lambda s: None, links=links)
    heard = []

    async def tell(**m):
        heard.append(m)
    brain.tell_consoles = tell
    api['status'] = 401
    await brain.connect_llm('llm_save', dict(name='custom', url=api['url'], kind='openai', key='k', model='a-chat'))
    assert heard[-1]['t'] == 'llm_failed' and '키가 맞지 않아요' in heard[-1]['text']
    assert brain.settings.model == 'old' and links.data['active'] == 'cliproxy'
    api['status'], api['replies'] = 200, [[chunk(content='안녕')]]
    await brain.connect_llm('llm_save', dict(name='custom', url=api['url'], kind='openai', key='k', model='a-chat'))
    assert brain.settings.model == 'a-chat' and links.data['active'] == 'custom' and heard[-1]['t'] == 'llm_saved' and heard[-1]['tools'] is False


def test_history_moves_between_api_styles():
    history = [dict(role='user', content='안녕'), dict(role='assistant', content=[dict(type='tool_use', id='1', name='act', input=dict(a=1))]),
               dict(role='user', content=[dict(type='tool_result', tool_use_id='1', content='했다')])]
    out = to_openai('s', history)
    assert out[2]['content'] is None and json.loads(out[2]['tool_calls'][0]['function']['arguments']) == dict(a=1) and out[3]['content'] == '했다'


async def test_turned_off_abilities_are_hidden_and_refused():
    brain = Brain(FakeMotors(), Settings(allow_move=False, allow_web=False), 'secret', lambda s: None)
    names = [t['name'] for t in brain.mind.tools(brain.mind.links.get('cliproxy'))]
    assert not {'set_posture', 'move_head', 'search_web'} & set(names) and 'start_task' in names
    with pytest.raises(ValueError, match='권한'):
        await brain.use_tool('move_head', dict(moves=[]))


def fake_model(tmp_path, monkeypatch):
    home = tmp_path/'models--x'
    monkeypatch.setattr(shelf_models, '_place', lambda name: home)
    (home/'refs').mkdir(parents=True)
    (home/'refs/main').write_text('abc')
    snap = home/'snapshots/abc'
    snap.mkdir(parents=True)
    (snap/'config.json').write_text('{}')
    (snap/'model.safetensors.index.json').write_text(json.dumps(dict(weight_map=dict(a='1.safetensors', b='2.safetensors'))))
    (snap/'1.safetensors').write_text('x'*100)
    return home, snap


def test_half_downloaded_model_is_not_ready(tmp_path, monkeypatch):
    home, snap = fake_model(tmp_path, monkeypatch)
    assert not shelf_models.ready('asr-1.7b')
    (snap/'2.safetensors').write_text('x'*100)
    assert shelf_models.ready('asr-1.7b')
    seen = {m['name']: m for m in Shelf(quiet).state({'asr-1.7b'})}['asr-1.7b']
    assert seen['have'] and seen['used'] and seen['disk'] >= 200


async def test_model_in_use_is_kept_and_unused_one_goes(tmp_path, monkeypatch):
    home, snap = fake_model(tmp_path, monkeypatch)
    brain = Brain(FakeMotors(), Settings(voice='qwen'), 'secret', lambda s: None)
    with pytest.raises(ValueError, match='쓰는 모델'):
        await brain.keep_model('drop', 'qwen')
    brain.settings.voice = 'beep'
    brain.mouth.models['qwen'] = object()
    await brain.keep_model('drop', 'qwen')
    assert not home.exists() and 'qwen' not in brain.mouth.models


async def test_phone_rights_open_only_while_lying(monkeypatch):
    calls = []

    async def adb(*args, wait=10):
        calls.append(args)
        return 'versionName=1 android.permission.CAMERA: granted=true android.permission.RECORD_AUDIO: granted=false' if 'package' in args else ''
    monkeypatch.setattr(server, 'adb', adb)
    brain = Brain(FakeMotors(), Settings(phone_serial='b1'), 'secret', lambda s: None)
    heard = []

    async def tell(**m):
        heard.append(m)
    brain.tell_consoles = tell
    brain.body.state = 'standing'
    with pytest.raises(ValueError, match='눕혀'):
        await brain.rights('open_right', 'mic')
    brain.body.state = 'resting'
    await brain.rights('open_right', 'mic')
    assert any('android.settings.APPLICATION_DETAILS_SETTINGS' in c for c in calls)
    assert {r['name']: r['ok'] for r in heard[-1]['phone']} == dict(camera=True, mic=False, install=False, battery=False)


async def test_stopping_a_download_kills_it(monkeypatch):
    monkeypatch.setattr(shelf_models, 'ready', lambda name: False)
    monkeypatch.setattr(shelf_models.sys, 'executable', '/bin/sleep')
    real = asyncio.create_subprocess_exec
    monkeypatch.setattr(shelf_models.asyncio, 'create_subprocess_exec', lambda *a, **k: real('/bin/sleep', '30'))
    shelf = Shelf(quiet)
    job = asyncio.create_task(shelf.get('supertonic'))
    await asyncio.sleep(.2)
    assert shelf.jobs
    shelf.halt('supertonic')
    await asyncio.wait_for(job, 3)
    assert not shelf.jobs and not shelf.errors
