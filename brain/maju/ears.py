"""말소리(16 kHz, 16비트, 한 채널)를 글로 바꾼다."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import io
import os
import wave

import aiohttp
import numpy as np

from .i18n import about, current
from .wake import OURS, called, find

RATE = 16000
MODELS = {'local-0.6b': 'Qwen/Qwen3-ASR-0.6B', 'local-1.7b': 'Qwen/Qwen3-ASR-1.7B'}
WAKE = 'local-1.7b'
# 또렷하지 않은 소리에는 모델이 이 글을 처음부터 그대로 읊는다. 그래서 부르는 말로 시작하지 않게 둔다.
CALLS = '우리 집 고양이는 잠이 많아. 마주야, 사진 찍어 줘. 헤이 마주, 우산 챙겨. 야 마주야, 어디 갔어?'


def calls(names):
    if current() != 'ko':
        hey = dict(en='Hey {0}, take a photo. {0}, where did you go?', ja='ねえ{0}、写真を撮って。{0}、どこに行ったの？', zh='嘿{0}，拍张照。{0}，你去哪儿了？')[current()]
        return ' '.join(hey.format(n) for n in names)
    others = [n for n in names if n not in OURS]
    if not others:
        return CALLS
    asks = '사진 찍어 줘', '우산 챙겨', '어디 갔어?', '이리 와', '잘 잤어?'
    said = [f'{n}, {a}.' for n, a in zip(others, asks)]+[f'헤이 {others[0]}, 불 켜.']
    return (CALLS if len(others) < len(names) else CALLS.split('.')[0]+'.')+' '+' '.join(said)


# 문맥 없이도 이름으로 들리는 정도. 글자마다 가장 그럴듯한 글자와의 로그 확률 차이를 평균한 값
CLOSE = -4
ENDS = 151643, 151645


class Ears:
    def __init__(self, eleven_key=lambda: os.environ.get('ELEVENLABS_API_KEY', '')):
        self.pool = ThreadPoolExecutor(1)
        self.loaded = {}
        self.eleven_key = eleven_key
        # 플러그인이 받아쓰기를 대신하는 곳
        self.change = None

    def _session(self, choice):
        if choice not in self.loaded:
            from mlx_qwen3_asr import Session
            if choice != WAKE:
                self.loaded = {k: v for k, v in self.loaded.items() if k == WAKE}
            self.loaded[choice] = Session(MODELS[choice])
        return self.loaded[choice]

    def _local(self, choice, pcm):
        # 문맥은 주지 않는다. 흐린 소리에서 그 낱말을 지어낸다.
        # 처음부터 한국어로 정하면 잡음에도 말을 지어내서, 말이 들렸는데 다른 언어로 적었을 때만 다시 시킨다.
        session, sound = self._session(choice), (_wave(pcm), RATE)
        said = session.transcribe(sound, max_new_tokens=200)
        if said.text.strip() and said.language != about(2):
            said = session.transcribe(sound, language=about(2), max_new_tokens=200)
        return said.text.strip()

    def _wake(self, pcm, names=('마주',)):
        import mlx.core as mx
        session = self._session(WAKE)
        try:
            sound = _sound(session, pcm)
            text = _write(session, sound, calls(names), '', 14)[0].strip()
            found = find(text, names)
            if not found:
                return None, text
            name = text[:found[1]].strip(' .,!?')
            rest, close = _write(session, sound, '', name, 20+len(pcm)//3200)
            if close < CLOSE:
                return None, text
            text = (name+(' ' if rest[:1].isalnum() else '')+rest).strip()
            return called(text, names), text
        finally:
            mx.clear_cache()

    async def _eleven(self, pcm):
        clip = io.BytesIO()
        with wave.open(clip, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        form = aiohttp.FormData()
        form.add_field('model_id', 'scribe_v2')
        form.add_field('file', clip.getvalue(), filename='speech.wav', content_type='audio/wav')
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as http:
            async with http.post('https://api.elevenlabs.io/v1/speech-to-text', data=form,
                                 headers={'xi-api-key': self.eleven_key()}) as r:
                r.raise_for_status()
                return (await r.json())['text'].strip()

    async def hear(self, choice, pcm):
        """(글, 쓴 엔진). ElevenLabs가 안 되면 로컬로 돌아간다."""
        if len(pcm) < RATE*2*.25:
            return '', choice
        if self.change and isinstance(text := await self.change('listen', None, pcm=pcm), str):
            return text.strip(), 'plugin'
        if choice == 'elevenlabs':
            try:
                if self.eleven_key():
                    return await self._eleven(pcm), choice
            except (aiohttp.ClientError, asyncio.TimeoutError, KeyError):
                pass
            choice = 'local-0.6b'
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._local, choice, pcm), choice

    async def wake(self, pcm, names=('마주',)):
        """(부른 말을 뺀 나머지 또는 None, 받아쓴 글). 부르지 않았으면 글은 앞부분만 있다."""
        if len(pcm) < RATE*2*.25:
            return None, ''
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._wake, pcm, tuple(names))

    def forget(self, choice):
        """메모리에서 내린다. 모델을 쓰는 스레드에서 해야 안전하다."""
        return self.pool.submit(self.loaded.pop, choice, None)

    def warm(self, choice, wake=True):
        if wake:
            self.pool.submit(self._wake, bytes(RATE*2))
        if choice in MODELS:
            self.pool.submit(self._local, choice, bytes(RATE*2))


def _wave(pcm):
    return np.frombuffer(pcm, '<i2').astype(np.float32)/32768


def _sound(session, pcm):
    from mlx_qwen3_asr.audio import compute_features
    mel, lengths = compute_features(_wave(pcm))
    return session.model.audio_tower(mel.astype(session.dtype), lengths)[0]


def _write(session, sound, context, start, most):
    """start로 시작한다고 보고 이어서 받아쓴다. (이어진 글, start가 소리와 맞는 정도)"""
    import mlx.core as mx
    model, words = session.model, session.tokenizer
    ask = words.build_prompt_tokens(n_audio_tokens=sound.shape[1], language=about(2), context=context)
    given = words.encode(start) if start else []
    cache = model.create_cache(max_seq_len=len(ask)+len(given)+most)

    def place(a, b):
        return mx.broadcast_to(mx.arange(a, b)[None, None], (1, 3, b-a))

    logits = model.prefill(input_ids=mx.array([ask]), audio_features=sound, position_ids=place(0, len(ask)), cache=cache)[0]
    at, close = len(ask), 0.
    if given:
        after = model.step_many(input_ids=mx.array([given]), position_ids=place(at, at+len(given)), cache=cache)[0]
        guess = mx.concatenate([logits, after[:-1]]).astype(mx.float32)
        close = float((guess[mx.arange(len(given)), mx.array(given)]-guess.max(axis=-1)).mean())
        logits, at = after, at+len(given)
        if close < CLOSE:
            return '', close
    made = []
    while len(made) < most:
        token = int(mx.argmax(logits[-1]))
        if token in ENDS:
            break
        made.append(token)
        logits = model.step(input_ids=mx.array([[token]]), position_ids=place(at, at+1), cache=cache, validate_input_ids=False)[0]
        at += 1
    return words.decode(made), close
