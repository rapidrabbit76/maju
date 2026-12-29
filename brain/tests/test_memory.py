import asyncio
from datetime import date
import stat
import time

import pytest

from maju.memory import Memory, secret
from test_agents import call, join, phone_on
from test_server import ORIGIN, read, robot, until  # noqa: F401


def memory(**more):
    day = [date(2026, 12, 25)]
    return Memory(today=lambda: day[0], **more), day


def test_notes_are_kept_changed_and_dropped(tmp_path):
    m, _ = memory(path=tmp_path/'memory.db')
    a, new = m.put('커피는  디카페인만 마신다')
    assert new and a['text'] == '커피는 디카페인만 마신다' and stat.S_IMODE((tmp_path/'memory.db').stat().st_mode) == 0o600
    assert m.put('커피는 디카페인만 마신다.')[1] is False and len(m.all()) == 1
    m.put('커피는 끊었다', key=a['id'])
    assert [n['text'] for n in memory(path=tmp_path/'memory.db')[0].all()] == ['커피는 끊었다']
    m.drop(a['id'])
    with pytest.raises(ValueError):
        m.drop(a['id'])
    assert not m.all() and '디카페인'.encode() not in (tmp_path/'memory.db').read_bytes() and '끊었다'.encode() not in (tmp_path/'memory.db').read_bytes()


def test_directions_survive_restart_without_entering_notes(tmp_path):
    path = tmp_path/'memory.db'
    m = Memory(path)
    m.put('차를 마신다')
    d = m.load_directions(500, 10000)
    for t in range(500, 560, 5):
        d.observe(t, (-45, 12), 0)
    d.observe(560, (30, 8), -15)
    d.result((-45, 12), True)
    m.save_directions(d.snapshot(565, 10065))
    m = Memory(path)
    loaded = m.load_directions(2, 10070)
    assert loaded.preferred(2) == (30, 8, -1)
    assert loaded.preferred(302) == pytest.approx((-45, 12, 0))
    assert [n['text'] for n in m.near('방향')] == ['차를 마신다']
    assert not m.find('45') and not loaded.dirty
    assert m.load_directions(2, 10070+31*86400).preferred(2) is None
    m.clear()
    assert Memory(path).load_directions(2, 10070).preferred(2) is None


@pytest.mark.parametrize('data', ['not json', '{}', '{"last":[99999,0,0,1],"seats":[]}',
                                 '{"last":[9990,0,0,1],"sampled":9988,"seats":[[NaN,0,5,0,0]]}'])
def test_bad_directions_do_not_block_startup_or_move_the_arm(data):
    m = Memory()
    m.put('차를 마신다')
    with m.db:
        m.db.execute('insert into directions values (1, ?)', (data,))
    assert m.load_directions(100, 10000).preferred(100) is None
    assert len(m.all()) == 1


def test_damaged_text_does_not_block_loading_notes():
    m = Memory()
    m.put('차를 마신다')
    with m.db:
        m.db.execute("insert into directions values (1, cast(x'ff' as text))")
    assert m.load_directions(100, 10000).last is None and len(m.all()) == 1


def test_direction_only_delete_removes_bytes_from_file(tmp_path):
    path = tmp_path/'memory.db'
    m = Memory(path)
    m.put('차를 마신다')
    d = m.load_directions(100, 10000)
    for i in range(10):
        d.observe(100+i*5, (-123.456789, 10*i-18), 0)
    m.save_directions(d.snapshot(150, 10050))
    assert b'123.456789' in path.read_bytes()
    m.save_directions(None)
    assert b'123.456789' not in path.read_bytes() and len(m.all()) == 1


@pytest.mark.parametrize('command', ['directions_clear', 'memory_clear'])
async def test_console_clears_learned_directions_even_before_next_save(robot, command):
    brain, client = robot
    b = brain.body
    brain.memory.put('차를 마신다')
    b.directions.observe(b.clock(), (-45, 15), 5)
    ws = await client.ws_connect('/console', headers=ORIGIN)
    await until(lambda: not b.directions.dirty)
    assert brain.memory.load_directions(b.clock(), time.time()).preferred(b.clock()) == (-45, 15, 1)
    b.directions.observe(b.clock(), (25, 4), 0)
    await ws.send_json(dict(t=command))
    msg = await read(ws, 'memory')
    assert not b.snapshot()['directions'] and bool(msg['items']) == (command == 'directions_clear')
    assert b.directions.preferred(b.clock()) is None
    assert brain.memory.load_directions(b.clock(), time.time()).preferred(b.clock()) is None
    assert not b.motors.on
    await ws.close()


async def test_another_brain_uses_the_same_seat_without_access_to_chat(tmp_path):
    from maju.auth import Auth
    from maju.motors import FakeMotors
    from maju.server import Brain
    from maju.settings import Settings

    def start():
        return Brain(FakeMotors(), Settings(signs_checked=True), 'test', lambda _: None, Auth(tmp_path))

    first = start()
    b = first.body
    b.directions.observe(b.clock(), (-40, 12), 0)
    await first.save_directions()
    second = start()
    assert second.body.directions.preferred(second.body.clock()) == (-40, 12, 0)
    assert second.remembered('어디에 앉았지?') == ''
    assert second.body.state == 'resting' and not second.body.motors.on
    await second.from_console(dict(t='directions_clear'))
    assert not start().body.snapshot()['directions']


async def test_save_failure_retries_and_clear_wins_over_an_inflight_save(robot, monkeypatch):
    import sqlite3
    import threading

    brain, _ = robot
    b = brain.body
    b.directions.observe(b.clock(), (37, 3), 0)
    save = brain.memory.save_directions
    started, release = threading.Event(), threading.Event()

    def blocked(snapshot):
        if snapshot:
            started.set()
            assert release.wait(3)
        save(snapshot)

    def fail(snapshot):
        raise sqlite3.OperationalError('busy')

    monkeypatch.setattr(brain.memory, 'save_directions', fail)
    await brain.save_directions()
    assert b.directions.dirty
    monkeypatch.setattr(brain.memory, 'save_directions', blocked)
    pending = asyncio.create_task(brain.save_directions())
    await until(started.is_set)
    clear = asyncio.create_task(brain.from_console(dict(t='directions_clear')))
    await asyncio.sleep(0)
    release.set()
    await asyncio.gather(pending, clear)
    assert not b.snapshot()['directions'] and not brain.memory.load_directions(b.clock(), time.time()).last


async def test_direction_snapshot_is_dirty_until_committed_and_keeps_newer_samples(monkeypatch, tmp_path):
    import threading
    from maju.auth import Auth
    from maju.motors import FakeMotors
    from maju.server import Brain
    from maju.settings import Settings

    brain = Brain(FakeMotors(), Settings(), 'test', lambda _: None, Auth(tmp_path))
    b = brain.body
    b.directions.observe(b.clock(), (-45, 15), 5)
    started, release = threading.Event(), threading.Event()
    save = brain.memory.save_directions
    def hold(snapshot):
        started.set()
        assert release.wait(3)
        save(snapshot)
    monkeypatch.setattr(brain.memory, 'save_directions', hold)
    pending = asyncio.create_task(brain.save_directions())
    try:
        await until(started.is_set)
        assert b.directions.dirty
        b.directions.observe(b.clock(), (25, 4), 0)
    finally:
        release.set()
        await pending
    assert b.directions.dirty
    assert brain.memory.load_directions(b.clock(), time.time()).preferred(b.clock()) == (-45, 15, 1)
    await brain.save_directions()
    assert not b.directions.dirty
    assert brain.memory.load_directions(b.clock(), time.time()).preferred(b.clock()) == (25, 4, 0)


async def test_direction_controls_are_local_and_disconnect_clears_stale_senses(robot):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju':'secret'})
    await read(phone, 'config')
    await phone.send_json(dict(t='senses', battery=43, near=True))
    await until(lambda: brain.senses.get('battery') == 43)
    await phone.close()
    await until(lambda: not brain.phone)
    assert 'battery' not in brain.senses and 'near' not in brain.senses
    assert not {'learn_directions', 'direction_summary'} & brain.phone_config().keys()
    b = brain.body
    b.directions.observe(b.clock(), (-65, 13), 0)
    ws = await client.ws_connect('/console', headers=ORIGIN)
    assert (await read(ws,'status'))['direction_summary'] == dict(recent='right', frequent=None)
    await brain.from_console(dict(t='set', values=dict(learn_directions=False)))
    assert not b.direction_summary() and b.directions.last and brain.settings.memory
    assert not brain.remembered('방향')
    await ws.close()


def test_appointments_say_how_soon_and_leave_after_the_day():
    m, day = memory()
    a = m.put('세 시에 치과', '2026-12-26')[0]
    assert m.line(a) == f'#{a["id"]} 세 시에 치과 (2026-12-26, 내일)'
    day[0] = date(2026, 12, 27)
    assert len(m.all()) == 1
    day[0] = date(2026, 12, 28)
    assert not m.all()
    for bad in ('2026-12-01', '내일'):
        with pytest.raises(ValueError):
            m.put('x', bad)


@pytest.mark.parametrize('text', ['비밀번호는 hunter22', '내 카드 번호 4242 4242 4242 4242', '주민번호 900101-1234567', 'API 키 sk-ant-REDACTED', '현관 비번 4821', 'my password is abc123', '토큰은 9f8e7d6c5b4a39281706f5e4d3c2'])
def test_secrets_are_never_written(text):
    assert secret(text)
    with pytest.raises(ValueError, match='비밀'):
        memory()[0].put(text)


@pytest.mark.parametrize('text', ['비밀번호 관리자로 Bitwarden을 쓴다', '전화는 010-1234-5678', '생일은 1990년 3월 5일이다', '프로젝트 이름은 maju이다', '자전거 암호 자물쇠를 싫어한다'])
def test_plain_facts_are_fine(text):
    assert not secret(text)


def test_only_what_matters_is_sent():
    m, _ = memory()
    for i in range(40):
        m.put(f'{i}번 책은 재미있었다')
    m.put('커피는 디카페인만 마신다')
    m.put('고양이 이름은 나비다')
    m.put('치과에 간다', '2026-12-28')
    m.put('여행을 간다', '2027-03-01')
    for i in range(3):
        m.put(f'요즘 {i}번 노래를 듣는다')
    near = [n['text'] for n in m.near('커피 한 잔 추천해 줘')]
    assert len(near) <= 10 and near[0] == '치과에 간다' and '커피는 디카페인만 마신다' in near and '고양이 이름은 나비다' not in near
    assert m.find('우리 고양이 이름이 뭐였지?')[0]['text'] == '고양이 이름은 나비다' and m.find('zzz') == []


async def test_the_phone_shows_it_and_a_tap_forgets(robot):  # noqa: F811
    brain, client = robot
    phone, ws = await phone_on(client, 16), await client.ws_connect('/console', headers=ORIGIN | {'X-Maju': 'secret'})
    await until(lambda: brain.phone_version == 16)
    assert '적었다: #1 커피는 디카페인만' in await brain.use_tool('remember', dict(text='커피는 디카페인만 마신다'))
    while not (m := await read(phone, 'board'))['items']:
        pass
    assert m['items'][0]['state'] == 'memo' and m['items'][0]['id'] == 1 and (await read(ws, 'memory'))['items'][0]['text'] == '커피는 디카페인만 마신다'
    assert '커피는 디카페인만' in brain.remembered('안녕') and '비슷한 기억이 있다' in await brain.use_tool('remember', dict(text='커피는 이제 디카페인만 마신다'))
    await phone.send_json(dict(t='memo_drop', id=1))
    await until(lambda: [n['id'] for n in brain.memory.all()] == [2])
    await ws.send_json(dict(t='memory_put', id=2, text='커피는 끊었다'))
    await until(lambda: brain.memory.get(2)['text'] == '커피는 끊었다')
    brain.settings.memory = False
    assert brain.remembered('커피') == '' and 'remember' not in {t['name'] for t in brain.mind.tools(dict(kind='openai'))}
    with pytest.raises(ValueError):
        await brain.use_tool('remember', dict(text='x'))


async def test_only_the_agent_that_speaks_for_it_can_read_memories(robot):  # noqa: F811
    brain, client = robot
    brain.memory.put('고양이 이름은 나비다')
    assert 'recall' in {t['name'] for t in brain.gate.tools('voice')} and 'recall' not in {t['name'] for t in brain.gate.tools('someone')}
    said, bad = await call(client, join(brain), 'recall', query='고양이')
    assert bad and '나비' not in said
    assert '나비' in (await call(client, brain.voice_token, 'recall', query='고양이'))[0]
    await asyncio.sleep(0)
