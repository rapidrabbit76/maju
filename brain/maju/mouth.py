"""대답을 목소리로 읽는다. 문장이 끝날 때마다 만들어 폰으로 보내서 다 쓰기 전에 말하기 시작한다."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import wave

import aiohttp
import numpy as np

from .i18n import about, current, tr
from .models import ready
from .settings import DATA
from .storage import read_private, write_private

RATE = 22050
CHUNK = 8192
ELEVEN = 'https://api.elevenlabs.io'
QWEN = 'mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit'
# 목소리마다 소리 크기가 달라서 비슷하게 맞춘다.
GAIN = dict(sohee=2., vivian=1.3, serena=2.5, ono_anna=3.1, ryan=1.6, aiden=.85, eric=1.9, dylan=2.5)
ENDS = re.compile(r'.+?[.!?…~\n]+(?=\s)', re.S)


def _pcm(wave_form):
    return (np.tanh(wave_form)*32000).astype('<i2').tobytes()


class Refused(Exception):
    def __init__(self, why):
        super().__init__(why)
        self.why = why


async def refuse(r):
    """거절당했으면 까닭을 담아 던진다."""
    if r.status == 200:
        return
    try:
        detail = (await r.json(content_type=None))['detail']
        why = detail.get('status') or detail.get('code')
    except (ValueError, KeyError, TypeError, AttributeError):
        why = None
    raise Refused(why or str(r.status))


# 앞에 있을수록 먼저 고른다. ElevenLabs는 목소리마다 검증한 언어와 모델을 이 이름으로 알려준다.
MODELS = 'eleven_v4_turbo', 'eleven_v4', 'eleven_flash_v2_5'


def fits(voice):
    """지금 쓰는 언어로 이 목소리를 자연스럽게 읽는 모델."""
    good = {x.get('model_id') for x in voice.get('verified_languages') or [] if x.get('language') == current()}
    return [m for m in MODELS if m in good]


KEY_TROUBLE = ('missing_permissions', 'invalid_api_key', 'quota_exceeded')


def trouble(why):
    """사람이 고쳐야 하는 문제만 말로 바꾼다."""
    return {'missing_permissions': tr('API 키에 음성을 만들 권한이 없어서 무료 목소리로 읽고 있어요. ElevenLabs의 API 키 설정에서 Text to Speech를 켜 주세요'),
            'invalid_api_key': tr('ElevenLabs API 키가 맞지 않아서 무료 목소리로 읽고 있어요. 키를 다시 넣어 주세요'),
            'quota_exceeded': tr('ElevenLabs 사용량을 다 써서 무료 목소리로 읽고 있어요')}.get(why, '')


class Slower:
    """이어지는 조각의 표본 수를 줄인다. 조각이 바뀌는 곳에서 튀지 않게 위치를 기억한다."""
    def __init__(self, rate):
        self.step, self.at, self.last = rate/RATE, 0., np.zeros(0)

    def __call__(self, part):
        x = np.concatenate([self.last, part])
        spots = np.arange(self.at, len(x)-1, self.step)
        keep = max(len(x)-1, 0)
        self.at = (spots[-1]+self.step if len(spots) else self.at)-keep
        self.last = x[keep:]
        return np.interp(spots, np.arange(len(x)), x) if len(x) else x


class Mouth:
    def __init__(self, settings, eleven_key, start, send, note, usage=DATA/'voice_usage.json', base=ELEVEN,
                 mlx_pool=None):
        self.settings, self.eleven_key, self.usage, self.base = settings, eleven_key, usage, base
        self._start, self._output, self._note = start, send, note
        self.automatic = False
        self.job, self.queue, self.text = None, None, ''
        # MLX 모델은 음성인식과 같은 스레드에서만 돌린다.
        self.pools = dict(qwen=mlx_pool or ThreadPoolExecutor(1), supertonic=ThreadPoolExecutor(1))
        self.models = {}
        self.fits = {}
        # 플러그인이 읽을 글이나 목소리를 바꾸는 곳
        self.change = None
        self.trouble = ''

    def start(self, *, automatic=False):
        self.stop()
        self.automatic = automatic
        if self.settings.voice != 'beep':
            self.queue = asyncio.Queue()
            self.job = asyncio.create_task(self._run(self.queue))

    def feed(self, piece):
        if not self.queue:
            return
        self.text += piece
        while found := ENDS.match(self.text):
            self.queue.put_nowait(found[0])
            self.text = self.text[found.end():]

    def end(self):
        if self.queue:
            self.queue.put_nowait(self.text)
            self.queue.put_nowait(None)
            self.queue, self.text = None, ''

    def stop(self):
        if self.job:
            self.job.cancel()
        self.job, self.queue, self.text = None, None, ''

    async def _send(self, pcm):
        if not self.automatic or not self.settings.is_quiet():
            await self._output(pcm)

    async def _run(self, queue):
        await self._start()
        while (text := await queue.get()) is not None:
            if self.automatic and self.settings.is_quiet():
                return
            text = re.sub(r'[\[\]*_#`]', ' ', text).strip()
            if not re.search(r'\w', text):
                continue
            if self.change:
                text = await self.change('speech', text)
                made = await self.change('voice', None, text=text) if text else b''
                if made is not None:
                    for i in range(0, len(made) & ~1, CHUNK):
                        await self._send(made[i:i+CHUNK])
                    continue
            try:
                kind = self.settings.voice
                # Supertonic은 중국어를 못 읽는다.
                if kind == 'supertonic' and current() == 'zh':
                    kind = 'yuna'
                if kind == 'elevenlabs':
                    if await self._eleven(text):
                        continue
                    kind = 'supertonic' if current() != 'zh' else 'yuna'
                if kind in self.pools and (kind in self.models or ready(kind)) and await self._local(kind, text):
                    continue
                await self._yuna(text)
            except (OSError, RuntimeError, wave.Error) as e:
                await self._note(tr('목소리를 만들지 못했어요: {0}', e)[:200])

    def warm(self):
        """고른 목소리를 미리 올려 첫 대답이 늦지 않게 한다."""
        kind = self.settings.voice
        if kind in self.pools and kind not in self.models and ready(kind):
            self.pools[kind].submit(self._make, kind, tr('안녕'), lambda pcm: None, threading.Event())

    def forget(self, kind):
        return self.pools[kind].submit(self.models.pop, kind, None)

    def _make(self, kind, text, out, stopped):
        if kind == 'supertonic':
            if kind not in self.models:
                from supertonic import TTS
                self.models[kind] = TTS()
            model = self.models[kind]
            sound, _ = model.synthesize(text, voice_style=model.get_voice_style(voice_name=self.settings.super_voice), lang=current())
            sound = sound.reshape(-1)
            sound = sound[:len(sound)//2*2].reshape(-1, 2).mean(1)
            sound = _pcm(sound*.9/max(abs(sound).max(), .05))
            for i in range(0, len(sound), CHUNK):
                out(sound[i:i+CHUNK])
            return
        import mlx.core as mx
        if kind not in self.models:
            from mlx_audio.tts.utils import load_model
            self.models[kind] = load_model(QWEN)
        model, who = self.models[kind], self.settings.qwen_voice
        slower = Slower(model.sample_rate)
        try:
            for part in model.generate_custom_voice(text=text, speaker=who, language=about(2).lower(), stream=True, streaming_interval=.4):
                if stopped.is_set():
                    return
                out(_pcm(slower(np.array(part.audio, dtype=np.float32))*GAIN[who]))
        finally:
            mx.clear_cache()

    async def _local(self, kind, text):
        """소리가 나갔으면 True. 못 만들면 유나가 대신 읽는다."""
        loop, parts, stopped, sent = asyncio.get_running_loop(), asyncio.Queue(), threading.Event(), False

        def out(pcm):
            loop.call_soon_threadsafe(parts.put_nowait, pcm)

        def work():
            try:
                if not stopped.is_set():
                    self._make(kind, text, out, stopped)
            except Exception as e:
                loop.call_soon_threadsafe(parts.put_nowait, e)
            else:
                out(None)
        self.pools[kind].submit(work)
        try:
            while (part := await parts.get()) is not None:
                if isinstance(part, Exception):
                    await self._note(tr('{0} 목소리 실패: {1}', kind, part)[:200])
                    return sent
                if part:
                    await self._send(part)
                    sent = True
        finally:
            stopped.set()
        return sent

    async def _yuna(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'voice.wav'
            process = await asyncio.create_subprocess_exec(
                'say', '-v', about(3), '-f', '-', '-o', str(path), '--file-format=WAVE', f'--data-format=LEI16@{RATE}',
                stdin=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                _, error = await asyncio.wait_for(process.communicate(text.encode()), 15)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                process.kill()
                raise
            if process.returncode:
                raise RuntimeError(error.decode()[:100])
            with wave.open(str(path)) as w:
                sound = w.readframes(w.getnframes())
        for i in range(0, len(sound), CHUNK):
            await self._send(sound[i:i+CHUNK])

    async def _eleven(self, text):
        """소리가 한 조각이라도 나갔으면 True. 못 하면 무료 목소리가 대신 읽는다."""
        key, voice, model, sent = self.eleven_key(), self.settings.voice_id, self.settings.eleven_model, False
        if model == 'auto':
            model = (self.fits.get(voice) or MODELS)[0]

        async def send(parts):
            nonlocal sent
            rest = b''
            async for part in parts:
                rest += part
                even = len(rest) & ~1
                for i in range(0, even, CHUNK):
                    await self._send(rest[i:min(i+CHUNK, even)])
                    sent = True
                rest = rest[even:]
            if sent:
                self.trouble = ''
                self._count(len(text))
        if not key or not re.fullmatch(r'\w+', voice):
            return False
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30, sock_connect=4, sock_read=8), headers={'xi-api-key': key}) as http:
                try:
                    if model.startswith('eleven_v4'):
                        await send(self._dialogue(http, text, voice, model))
                except Refused as e:
                    if sent or e.why in KEY_TROUBLE:
                        raise
                if not sent:
                    await send(self._plain(http, text, voice))
        except Refused as e:
            self.trouble = trouble(e.why)
            if not sent:
                await self._note(trouble(e.why) or tr('ElevenLabs {0}: 무료 목소리로 대신 읽을게요', e.why))
        except (aiohttp.ClientError, asyncio.TimeoutError):
            if not sent:
                await self._note(tr('ElevenLabs에 연결하지 못해 무료 목소리로 읽을게요'))
        return sent

    async def _dialogue(self, http, text, voice, model):
        """v4는 이 통로로만 실시간으로 나온다."""
        async with http.ws_connect(f'{self.base}/v1/text-to-dialogue/stream-input', params=dict(
                model_id=model, output_format=f'pcm_{RATE}', language_code=current())) as ws:
            await ws.send_json(dict(voices=[voice]))
            if text:
                await ws.send_json(dict(inputs=[dict(text=text, voice_id=voice)]))
            await ws.send_json(dict(close_socket=True))
            while (m := await ws.receive(timeout=10)).type == aiohttp.WSMsgType.TEXT:
                m = json.loads(m.data)
                if m.get('error'):
                    raise Refused(m['error'])
                if m.get('audio'):
                    yield base64.b64decode(m['audio'])
                if m.get('is_final'):
                    return

    async def _plain(self, http, text, voice):
        async with http.post(f'{self.base}/v1/text-to-speech/{voice}/stream', params=dict(output_format=f'pcm_{RATE}'),
                             json=dict(text=text, model_id='eleven_flash_v2_5', language_code=current())) as r:
            await refuse(r)
            async for part in r.content.iter_chunked(CHUNK):
                yield part

    def used(self):
        """이번 달에 ElevenLabs로 읽은 글자 수."""
        try:
            return json.loads(read_private(self.usage)).get(time.strftime('%Y-%m'), 0)
        except (OSError, ValueError):
            return 0

    def _count(self, letters):
        total = self.used()+letters
        write_private(self.usage, json.dumps({time.strftime('%Y-%m'): total}))

    def _http(self):
        return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8), headers={'xi-api-key': self.eleven_key()})

    async def voices(self):
        if not self.eleven_key():
            return []
        async with self._http() as http, http.get(f'{self.base}/v1/voices') as r:
            r.raise_for_status()
            found = (await r.json())['voices']
            if self.settings.voice_id not in {v['voice_id'] for v in found}:
                async with http.get(f'{self.base}/v1/voices/{self.settings.voice_id}') as r:
                    if r.status == 200:
                        found.append(await r.json())
        self.fits = {v['voice_id']: fits(v) for v in found}
        return [dict(id=v['voice_id'], name=v['name'], lang=(v.get('labels') or {}).get('language') or '', fits=self.fits[v['voice_id']]) for v in found]

    async def check(self):
        """이 키로 말할 수 있는지 본다. 말하는 통로를 열었다가 글 없이 닫아서 크레딧을 쓰지 않는다."""
        self.trouble = ''
        if not self.eleven_key():
            return
        async with self._http() as http:
            try:
                async for _ in self._dialogue(http, '', self.settings.voice_id, MODELS[0]):
                    pass
            except Refused as e:
                self.trouble = trouble(e.why)

    async def library(self, gender='', search=''):
        """지금 쓰는 언어로 만들고 고른 모델과 맞는 목소리. 대화용을 앞에, 나머지는 많이 쓰는 순서로 둔다."""
        params = dict(language=current(), page_size=60, sort='usage_character_count_1y')
        params |= {k: v for k, v in dict(gender=gender, search=search.strip()[:60]).items() if v}
        async with self._http() as http, http.get(f'{self.base}/v1/shared-voices', params=params) as r:
            try:
                await refuse(r)
            except Refused as e:
                raise ValueError(trouble(e.why) or tr('ElevenLabs가 거절했어요: {0}', e.why)) from None
            found = (await r.json())['voices']
        model = self.settings.eleven_model
        found = [v for v in found if (fits(v) if model == 'auto' else model in fits(v))]
        found.sort(key=lambda v: v.get('use_case') != 'conversational')
        return [dict(id=v['voice_id'], owner=v['public_owner_id'], name=v['name'], gender=v.get('gender') or '', age=v.get('age') or '',
                     use=v.get('use_case') or '', model=fits(v)[0] if model == 'auto' else model, preview=self._sample(v)) for v in found[:30]]

    def _sample(self, v):
        """쓸 모델과 언어로 녹음한 미리듣기가 있으면 그것을 고른다."""
        model = self.settings.eleven_model if self.settings.eleven_model != 'auto' else fits(v)[0]
        own = [x.get('preview_url') for x in v.get('verified_languages') or [] if x.get('language') == current() and x.get('model_id') == model]
        return next((u for u in [*own, v.get('preview_url')] if u), '')

    async def adopt(self, voice, owner, name):
        """라이브러리 목소리를 내 목소리에 담고 그 번호를 돌려준다."""
        if not re.fullmatch(r'\w+', voice) or not re.fullmatch(r'\w+', owner):
            raise ValueError(tr('없는 목소리예요'))
        async with self._http() as http, http.post(f'{self.base}/v1/voices/add/{owner}/{voice}', json=dict(new_name=name[:100])) as r:
            try:
                await refuse(r)
            except Refused as e:
                if e.why == 'missing_permissions':
                    # 담을 권한이 없는 키로도 번호만 알면 읽을 수 있다.
                    return voice
                raise ValueError(trouble(e.why) or tr('ElevenLabs가 거절했어요: {0}', e.why)) from None
            return (await r.json())['voice_id']
