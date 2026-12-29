import asyncio
import sys
import threading
import types

import pytest

from maju import ears
from maju.ears import RATE, Ears

SPEECH = bytes(RATE*2)


@pytest.fixture
def model(monkeypatch):
    """모델 대신 정해 둔 글을 돌려준다. 첫 글은 문맥을 주고 들은 앞부분, 둘째는 이름 뒤에 이어 적은 글이다."""
    said, asked = [], []

    def write(session, sound, context, start, most):
        asked.append((context, start, threading.current_thread().name))
        return said.pop(0)

    monkeypatch.setattr(Ears, '_session', lambda self, choice: choice)
    monkeypatch.setattr(ears, '_sound', lambda session, pcm: None)
    monkeypatch.setattr(ears, '_write', write)
    return said, asked


@pytest.mark.parametrize('first, more, result', [
    ('마주야.', '.', ('', '마주야.')),
    ('마주야, 오늘 날씨', ' 오늘 날씨 어때?', ('오늘 날씨 어때', '마주야 오늘 날씨 어때?')),
    ('헤이 마주 노래', '노래 틀어줘.', ('노래 틀어줘', '헤이 마주 노래 틀어줘.')),
    ('마주 어디', ' 보고 앉자', (None, '마주 보고 앉자'))])
async def test_wake_takes_the_rest_without_context(model, first, more, result):
    said, asked = model
    said += [(first, 0), (more, -1)]
    assert await Ears().wake(SPEECH) == result
    assert asked[0][0] == ears.CALLS and asked[1][0] == ''


async def test_wake_needs_the_name_to_be_heard_without_context(model):
    model[0].extend([('마주야.', 0), ('', -9)])
    assert await Ears().wake(SPEECH) == (None, '마주야.')


@pytest.mark.parametrize('text', ['우리 집 고양이는 잠이 많아.', '엄마 나 왔어', ''])
async def test_other_sound_stops_after_the_first_look(model, text):
    model[0].append((text, 0))
    assert await Ears().wake(SPEECH) == (None, text)
    assert len(model[1]) == 1


async def test_too_short_sound_never_reaches_the_model(model):
    assert await Ears().wake(bytes(100)) == (None, '')
    assert await Ears().hear('local-0.6b', bytes(100)) == ('', 'local-0.6b')
    assert not model[1]


async def test_wake_and_hear_share_one_thread_and_leave_the_loop_free(monkeypatch):
    gate, names = threading.Event(), []

    def slow(self, *args):
        names.append(threading.current_thread().name)
        gate.wait(2)
        return None, ''

    monkeypatch.setattr(Ears, '_wake', slow)
    monkeypatch.setattr(Ears, '_local', slow)
    e = Ears()
    both = asyncio.gather(e.wake(SPEECH), e.hear('local-0.6b', SPEECH))
    await asyncio.sleep(.05)
    assert len(names) == 1 and not both.done()
    gate.set()
    await both
    assert len(set(names)) == 1


def test_wake_model_stays_when_the_conversation_model_changes(monkeypatch):
    monkeypatch.setitem(sys.modules, 'mlx_qwen3_asr', types.SimpleNamespace(Session=lambda name: name))
    e = Ears()
    e._session(ears.WAKE)
    kept = e.loaded[ears.WAKE]
    e._session('local-0.6b')
    e._session(ears.WAKE)
    assert set(e.loaded) == {ears.WAKE, 'local-0.6b'} and e.loaded[ears.WAKE] is kept


@pytest.mark.parametrize('first, language, result, asked', [
    (' 안녕 ', 'Korean', '안녕', [None]), ('', '', '', [None]), ('你好', 'Chinese', '안녕', [None, 'Korean'])])
def test_conversation_gets_no_context_and_only_korean(monkeypatch, first, language, result, asked):
    given = []

    class Fake:
        def transcribe(self, audio, language=None, max_new_tokens=None):
            given.append(language)
            return types.SimpleNamespace(text='안녕' if language else first, language=language or heard)

    heard = language
    monkeypatch.setattr(Ears, '_session', lambda self, choice: Fake())
    assert Ears()._local('local-0.6b', SPEECH) == result
    assert given == asked
