import asyncio

import pytest

from aiohttp import web
from aiohttp.test_utils import TestServer

from maju.mouth import Mouth
from maju.settings import Settings


@pytest.fixture(autouse=True)
def have_models(monkeypatch):
    monkeypatch.setattr('maju.mouth.ready', lambda name: True)


def make(tmp_path, **settings):
    heard = dict(started=0, sound=[], notes=[])

    async def start():
        heard['started'] += 1

    async def send(pcm):
        heard['sound'].append(pcm)

    async def note(text):
        heard['notes'].append(text)
    return Mouth(Settings(**settings), lambda: 'key', start, send, note, tmp_path/'used.json'), heard


async def test_beep_mode_makes_no_voice(tmp_path):
    mouth, heard = make(tmp_path)
    mouth.start()
    mouth.feed('안녕! 반가워.')
    mouth.end()
    assert mouth.job is None and not heard['started']


async def test_automatic_voice_finishing_synthesis_during_quiet_hours_is_dropped(tmp_path, monkeypatch):
    mouth, heard = make(tmp_path, voice='yuna')
    quiet = False
    monkeypatch.setattr(mouth.settings, 'is_quiet', lambda: quiet)
    async def change(kind, value, **extra):
        nonlocal quiet
        if kind == 'speech':
            return value
        quiet = True
        return b'1234'
    mouth.change = change
    mouth.start(automatic=True)
    mouth.feed('안녕')
    mouth.end()
    await mouth.job
    assert not heard['sound']
    mouth.start()
    mouth.feed('대답')
    mouth.end()
    await mouth.job
    assert heard['sound'] == [b'1234']


async def test_sentences_are_read_as_soon_as_they_end(tmp_path, monkeypatch):
    mouth, heard = make(tmp_path, voice='yuna')
    read = []

    async def yuna(text):
        read.append(text)
    monkeypatch.setattr(mouth, '_yuna', yuna)
    mouth.start()
    mouth.feed('찾아볼게! 지금 3.')
    await asyncio.sleep(.01)
    assert read == ['찾아볼게!']
    mouth.feed('5도야. ')
    mouth.feed('**춥다**')
    mouth.end()
    await mouth.job
    assert read == ['찾아볼게!', '지금 3.5도야.', '춥다'] and heard['started'] == 1


async def test_stop_drops_the_rest(tmp_path, monkeypatch):
    mouth, _ = make(tmp_path, voice='yuna')
    read = []

    async def yuna(text):
        read.append(text)
        await asyncio.sleep(5)
    monkeypatch.setattr(mouth, '_yuna', yuna)
    mouth.start()
    mouth.feed('하나. 둘. 셋. ')
    await asyncio.sleep(.01)
    mouth.stop()
    await asyncio.sleep(.01)
    mouth.feed('넷. ')
    assert read == ['하나.']


async def test_eleven_streams_counts_and_falls_back(tmp_path, monkeypatch):
    mouth, heard = make(tmp_path, voice='elevenlabs', eleven_model='eleven_flash_v2_5')
    monkeypatch.setattr('maju.mouth.ready', lambda name: False)
    status, asked, read = [200], [], []

    async def speak(request):
        asked.append((dict(request.query), await request.json()))
        return web.Response(status=status[0], body=b'\1\2\3\4')

    async def yuna(text):
        read.append(text)
    monkeypatch.setattr(mouth, '_yuna', yuna)
    app = web.Application()
    app.add_routes([web.post('/v1/text-to-speech/{voice}/stream', speak)])
    async with TestServer(app) as server:
        mouth.base = str(server.make_url('')).rstrip('/')
        for code in (200, 401):
            status[0] = code
            mouth.start()
            mouth.feed('안녕')
            mouth.end()
            await mouth.job
    assert b''.join(heard['sound']) == b'\1\2\3\4' and mouth.used() == 2
    assert asked[0][0]['output_format'] == 'pcm_22050' and asked[0][1]['model_id'] == 'eleven_flash_v2_5'
    assert read == ['안녕'] and '401' in heard['notes'][0]


async def test_v4_speaks_through_its_socket_and_says_what_is_wrong_with_the_key(tmp_path, monkeypatch):
    import base64
    mouth, heard = make(tmp_path, voice='elevenlabs')
    monkeypatch.setattr('maju.mouth.ready', lambda name: False)
    wrong, asked, plain, read = [''], [], [], []

    async def talk(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        asked.append(dict(request.query))
        for _ in range(3):
            asked.append(await ws.receive_json())
        if wrong[0]:
            await ws.send_json(dict(error=wrong[0], message='x', code=1008))
        else:
            for part in (b'\1\2\3', b'\4'):
                await ws.send_json(dict(audio=base64.b64encode(part).decode()))
            await ws.send_json(dict(is_final=True))
        await ws.close()
        return ws

    async def speak(request):
        plain.append((await request.json())['model_id'])
        return web.Response(body=b'\5\6')

    async def yuna(text):
        read.append(text)
    monkeypatch.setattr(mouth, '_yuna', yuna)
    app = web.Application()
    app.add_routes([web.get('/v1/text-to-dialogue/stream-input', talk), web.post('/v1/text-to-speech/{voice}/stream', speak)])
    async with TestServer(app) as server:
        mouth.base = str(server.make_url('')).rstrip('/')
        for why in ('', 'model_not_available', 'missing_permissions'):
            wrong[0] = why
            mouth.start()
            mouth.feed('안녕')
            mouth.end()
            await mouth.job
    assert asked[0]['model_id'] == 'eleven_v4_turbo' and asked[2]['inputs'][0]['text'] == '안녕'
    assert b''.join(heard['sound']) == b'\1\2\3\4\5\6' and plain == ['eleven_flash_v2_5']
    assert read == ['안녕'] and len(heard['notes']) == 1 and 'Text to Speech' in heard['notes'][0]


async def test_local_voice_streams_and_falls_back(tmp_path, monkeypatch):
    mouth, heard = make(tmp_path, voice='qwen')
    read = []

    def good(kind, text, out, stopped):
        out(b'ab')
        out(b'cd')

    def bad(kind, text, out, stopped):
        raise ValueError('모델 없음')

    async def yuna(text):
        read.append(text)
    monkeypatch.setattr(mouth, '_yuna', yuna)
    for work in (good, bad):
        monkeypatch.setattr(mouth, '_make', work)
        mouth.start()
        mouth.feed('안녕')
        mouth.end()
        await mouth.job
    assert heard['sound'] == [b'ab', b'cd'] and read == ['안녕'] and '모델 없음' in heard['notes'][0]


def test_resampling_in_pieces_matches_one_piece():
    import numpy as np
    from maju.mouth import Slower
    x = np.sin(np.arange(24000)*2*np.pi*440/24000)
    whole = Slower(24000)(x)
    slower = Slower(24000)
    pieces = np.concatenate([slower(p) for p in np.array_split(x, 13)])
    assert abs(len(whole)-22050) < 3 and len(pieces) == len(whole) and abs(pieces-whole).max() < 1e-6


async def test_voices_and_models_are_offered_to_match_the_language(tmp_path):
    mouth, _ = make(tmp_path, voice='elevenlabs')

    def voice(name, use, *pairs):
        return dict(voice_id=name, public_owner_id='o', name=name, use_case=use, preview_url='https://p/all',
                    verified_languages=[dict(language=a, model_id=m, preview_url=f'https://p/{a}/{m}') for a, m in pairs])
    seen = []

    async def shared(request):
        seen.append(dict(request.query))
        return web.json_response(dict(voices=[voice('story', 'narrative_story', ('ko', 'eleven_v4_turbo')), voice('old', 'conversational', ('ko', 'eleven_flash_v2_5'), ('en', 'eleven_v4_turbo')),
                                              voice('foreign', 'conversational', ('en', 'eleven_v4_turbo'))]))
    app = web.Application()
    app.add_routes([web.get('/v1/shared-voices', shared)])
    async with TestServer(app) as server:
        mouth.base = str(server.make_url('')).rstrip('/')
        found = await mouth.library('male')
        assert [(v['id'], v['model'], v['preview']) for v in found] == [('old', 'eleven_flash_v2_5', 'https://p/ko/eleven_flash_v2_5'), ('story', 'eleven_v4_turbo', 'https://p/ko/eleven_v4_turbo')]
        assert seen[0]['language'] == 'ko' and seen[0]['gender'] == 'male'
        mouth.settings.eleven_model = 'eleven_v4_turbo'
        assert [v['id'] for v in await mouth.library()] == ['story']


async def test_checking_the_key_sends_no_words(tmp_path):
    mouth, _ = make(tmp_path, voice='elevenlabs')
    got, wrong = [], ['']

    async def talk(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for m in ws:
            got.append(m.json())
            if 'close_socket' in got[-1]:
                await ws.send_json(dict(error=wrong[0], message='x', code=1008) if wrong[0] else dict(is_final=True))
                break
        await ws.close()
        return ws
    app = web.Application()
    app.add_routes([web.get('/v1/text-to-dialogue/stream-input', talk)])
    async with TestServer(app) as server:
        mouth.base = str(server.make_url('')).rstrip('/')
        await mouth.check()
        assert mouth.trouble == '' and not any('inputs' in m for m in got)
        wrong[0] = 'missing_permissions'
        await mouth.check()
        assert 'Text to Speech' in mouth.trouble
