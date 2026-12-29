import asyncio
from datetime import datetime

import pytest

from maju.settings import Settings, load, save
from test_server import ORIGIN, read, robot  # noqa: F401


@pytest.mark.parametrize('start,end,at,expected', [
    ('22:30','07:15','22:29',False), ('22:30','07:15','22:30',True),
    ('22:30','07:15','00:00',True), ('22:30','07:15','07:14',True),
    ('22:30','07:15','07:15',False), ('08:10','09:20','08:10',True),
    ('08:10','09:20','09:20',False), ('08:10','09:20','00:00',False),
    ('10:00','10:00','10:00',False), ('10:00','10:00','15:00',False),
])
def test_quiet_schedule_uses_mac_local_time_and_survives_restart(tmp_path, start, end, at, expected):
    s = Settings()
    now = datetime.fromisoformat('2026-12-28T'+at)
    assert not s.is_quiet(now)
    s.update(dict(quiet_hours=True, quiet_start=start, quiet_end=end))
    path = tmp_path/'settings.json'
    save(s, path)
    assert load(path).is_quiet(now) is expected


@pytest.mark.parametrize('value', ['7:00', '26:01', '00:60', '09:12:30', '', '０９:３０', 10])
def test_bad_hours_do_not_partially_enable_quiet_mode(value):
    s = Settings()
    with pytest.raises(ValueError):
        s.update(dict(quiet_hours=True, quiet_end=value))
    assert not s.quiet_hours


async def test_quiet_board_keeps_card_and_explicit_speech_and_timers(robot, monkeypatch):
    brain, _ = robot
    messages, speech = [], []
    async def show(**msg):
        messages.append(msg)
    monkeypatch.setattr(brain, 'show', show)
    monkeypatch.setattr(brain.mouth, 'feed', speech.append)
    monkeypatch.setattr(brain.mouth, 'start', lambda **kwargs: None)
    monkeypatch.setattr(brain.mouth, 'end', lambda: None)
    brain.settings.board_say = True
    monkeypatch.setattr(brain.settings, 'is_quiet', lambda: True, raising=False)
    await brain.ring_board(dict(agent='opencode', project='App', what='Test', state='done'))
    assert not speech and [m['t'] for m in messages] == ['card']
    await brain.utter('console', '요청한 답변')
    assert speech == ['요청한 답변']
    await brain.timer(0, 'tea')
    assert any(m.get('lines') == ['tea'] for m in messages)


async def test_queued_board_speech_rechecks_schedule(robot, monkeypatch):
    brain, _ = robot
    quiet = False
    monkeypatch.setattr(brain.settings, 'is_quiet', lambda: quiet, raising=False)
    brain.settings.board_say = True
    speech = []
    monkeypatch.setattr(brain.mouth, 'feed', speech.append)
    monkeypatch.setattr(brain.mouth, 'start', lambda **kwargs: None)
    monkeypatch.setattr(brain.mouth, 'end', lambda: None)
    async with brain.uttering:
        job = asyncio.create_task(brain.ring_board(dict(agent='opencode', project='App', what='Test', state='wait')))
        await asyncio.sleep(0)
        quiet = True
    await job
    assert not speech


async def test_return_during_quiet_is_consumed_without_delayed_greeting(robot, monkeypatch):
    brain, _ = robot
    talks = []
    monkeypatch.setattr(brain, 'start_talk', lambda text, **kwargs: talks.append(text))
    brain.settings.talk_minutes = 1
    brain.last_talk = 0
    s = dict(face=True, state='standing', asleep=False)
    brain.away_since = 10
    brain.check_presence(100, s, quiet=True)
    brain.check_presence(101, s, quiet=False)
    brain.check_presence(110, s, quiet=False)
    assert not talks
    brain.check_presence(120, s | dict(face=False), quiet=False)
    brain.check_presence(220, s, quiet=False)
    brain.check_presence(223, s, quiet=False)
    brain.check_presence(230, s, quiet=False)
    assert len(talks) == 1


async def test_auto_greeting_never_interrupts_a_user_conversation(robot, monkeypatch):
    brain, _ = robot
    talks = []
    monkeypatch.setattr(brain, 'start_talk', lambda text, **kwargs: talks.append(text))
    brain.settings.talk_minutes = 1
    brain.last_talk, brain.away_since = 0, 10
    s = dict(face=True, state='standing', asleep=False)
    brain.talk = asyncio.get_running_loop().create_future()
    brain.check_presence(100, s, quiet=False)
    brain.check_presence(104, s, quiet=False)
    brain.talk.set_result(None)
    brain.check_presence(500, s, quiet=False)
    assert not talks


async def test_no_dozing_prompt_in_quiet_hours(robot, monkeypatch):
    brain, _ = robot
    brain.settings.nudge = True
    talks = []
    monkeypatch.setattr(brain, 'start_talk', lambda text, **kwargs: talks.append(text))
    monkeypatch.setattr(brain.settings, 'is_quiet', lambda: True, raising=False)
    now = 2000.
    monkeypatch.setattr('maju.server.time.monotonic', lambda: now)
    for i in range(80):
        now += .2
        brain.watch_eyes(dict(facing=True, eyes=.1))
    assert brain.drowsy and not talks


async def test_console_reports_quiet_mode_without_changing_phone_audio_config(robot):
    brain, client = robot
    ws = await client.ws_connect('/console', headers=ORIGIN)
    assert not (await read(ws,'status'))['quiet']
    config = brain.phone_config()
    await brain.from_console(dict(t='set',values=dict(quiet_hours=True,quiet_start='23:10',quiet_end='06:20')))
    assert (await read(ws,'settings'))['settings']['quiet_start'] == '23:10'
    assert config == brain.phone_config()
    await ws.close()


async def test_do_not_replay_suppressed_greeting_after_a_brief_face_gap(robot, monkeypatch):
    brain, _ = robot
    talks = []
    monkeypatch.setattr(brain, 'start_talk', lambda text, **kwargs: talks.append(text))
    brain.settings.talk_minutes = 1
    brain.last_talk, brain.away_since = 0, 10
    s = dict(face=True, state='standing', asleep=False)
    brain.check_presence(100, s, quiet=True)
    brain.check_presence(101, s | dict(face=False), quiet=True)
    brain.check_presence(102, s, quiet=False)
    brain.check_presence(106, s, quiet=False)
    assert not talks


@pytest.mark.parametrize('error', [False, True])
async def test_automatic_answer_delayed_until_quiet_hours_stays_silent(robot, monkeypatch, error):
    brain, _ = robot
    speech = []
    quiet = False
    monkeypatch.setattr(brain.settings, 'is_quiet', lambda: quiet)
    monkeypatch.setattr(brain.mouth, 'feed', speech.append)
    async def answer(text, context, say):
        nonlocal quiet
        quiet = True
        if error:
            raise RuntimeError('no reply')
        await say('hello')
    monkeypatch.setattr(brain.mind, 'answer', answer)
    brain.last_talk, brain.away_since = 0, 100
    s = dict(face=True, state='standing', asleep=False)
    brain.check_presence(1100, s, quiet=False)
    brain.check_presence(1104, s, quiet=False)
    await brain.talk
    assert not speech and not brain.open_until
    brain.start_talk('말해줘')
    await brain.talk
    assert len(speech) == 1
