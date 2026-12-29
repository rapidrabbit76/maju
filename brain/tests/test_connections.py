import asyncio

import pytest
from lerobot.motors import SerialMotorsBus

from maju import motors, server
from maju.motors import FakeMotors, Motors
from maju.settings import Settings
from test_server import until


class Wire:
    def __init__(self, replies):
        self.replies = replies
        self.reads = []
        self.closed = False

    def read_register_with_error(self, motor, name, retries):
        assert name == 'model_number'
        self.reads.append(motor)
        if motor not in self.replies:
            raise TimeoutError('silent')
        return self.replies[motor], 0

    def close(self):
        self.closed = True


@pytest.fixture
def usb(monkeypatch):
    found = [dict(key='mock', port='/dev/mock')]
    monkeypatch.setattr(motors, 'boards', lambda: list(found))
    monkeypatch.setattr(server, 'boards', lambda: list(found))
    return found


@pytest.mark.parametrize('ids', [[], [1, 2, 4, 5], [1, 2, 3, 4, 5, 6]])
async def test_handshake_diagnosis_uses_only_the_existing_reads(usb, monkeypatch, ids):
    wire = Wire({i: 777 for i in ids})
    if len(ids) == 6:
        wire.replies[3] = 123
    monkeypatch.setattr(SerialMotorsBus, '_open_bus', lambda _: wire)
    b = server.Brain(None, Settings(), 'secret', lambda _: None, arm=lambda: Motors(check=False))
    await b.fit('arm', 'connect')
    a = b.setup()['arm']
    assert wire.closed and wire.reads == [1, 2, 3, 4, 5, 6]
    assert a['state'] == 'absent' and not a['differs']
    assert a['replies'] == [i in ids for i in range(1, 7)]
    if len(ids) == 6:
        assert '12V' not in a['note']
    elif ids:
        assert '3, 6' in a['note']
    else:
        assert '12V' in a['note'] and '1번' in a['note']
    b.arm = FakeMotors
    await b.fit('arm', 'connect')
    assert b.setup()['arm']['replies'] is None and not b.body.motors.on


def test_no_port_opened_for_missing_or_ambiguous_selection(usb, monkeypatch):
    monkeypatch.setattr(SerialMotorsBus, '_open_bus', lambda _: pytest.fail('unexpected port open'))
    with pytest.raises(ConnectionError):
        Motors(check=False, board='other')
    usb.append(dict(key='another', port='/dev/other'))
    with pytest.raises(ConnectionError):
        Motors(check=False)


def test_failed_calibration_read_closes_port_without_torque_write(usb, monkeypatch, tmp_path):
    f = tmp_path/'cal.json'
    f.write_text('{}')
    wire = Wire({})
    monkeypatch.setattr(motors, 'CALIBRATION', f)
    monkeypatch.setattr(SerialMotorsBus, '_open_bus', lambda _: wire)
    monkeypatch.setattr(SerialMotorsBus, '_handshake', lambda _: None)
    def fail(_):
        raise ConnectionError('calibration read lost')
    monkeypatch.setattr(SerialMotorsBus, 'read_calibration', fail)
    with pytest.raises(ConnectionError):
        Motors()
    assert wire.closed


async def test_watcher_clears_unplugged_board_and_publishes_same_count_changes(usb, monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr(server.asyncio, 'sleep', lambda _: real(.01))
    monkeypatch.setattr(SerialMotorsBus, '_open_bus', lambda _: Wire({1:777}))
    b = server.Brain(None, Settings(), 'secret', lambda _: None, arm=lambda: Motors(check=False))
    events = []
    async def setup():
        events.append(b.setup()['arm'])
    monkeypatch.setattr(b, 'tell_setup', setup)
    watcher = asyncio.create_task(b.watch_arm())
    try:
        await until(lambda: bool(events))
        usb[0] = dict(key='changed', port='/dev/changed')
        await until(lambda: events[-1]['boards'] == usb, .4)
        usb.clear()
        await until(lambda: not events[-1]['boards'], .4)
        assert events[-1]['replies'] is None and '1번' not in events[-1]['note']
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


def test_lost_arm_does_not_report_old_angles_or_temperature():
    b = server.Body(FakeMotors(), Settings())
    b.tick()
    assert b.snapshot()['health'] and b.snapshot()['joints']
    b.motors.broken = True
    for _ in range(12):
        b.tick()
    assert b.lost and not b.snapshot()['joints'] and not b.snapshot()['health']
    b.detach()
    assert not b.snapshot()['joints']


@pytest.mark.parametrize('power', ['mWakefulness=Asleep', 'mWakefulness=Dozing', 'Display Power: state=OFF', '', 'Permission denied', 'unrecognized'])
async def test_auto_launch_waits_for_screen_and_only_checks_the_selected_phone(monkeypatch, power):
    b = server.Brain(None, Settings(phone_serial='paired'), 'test', lambda _: None)
    calls = []
    real = asyncio.sleep
    async def adb(*args):
        calls.append(args)
        if args == ('devices',):
            return 'other\tdevice\npaired\tdevice\n'
        if args[-2:] == ('dumpsys','power'):
            return power
        if 'pidof' in args:
            return '123'
        return ''
    monkeypatch.delenv('MAJU_PHONE', raising=False)
    monkeypatch.setattr(server, 'adb', adb)
    monkeypatch.setattr(server.asyncio, 'sleep', lambda _: real(.002))
    job = asyncio.create_task(server.keep_phone(b))
    try:
        await until(lambda: calls.count(('devices',)) >= 3)
        assert not any('start' in c or 'other' in c for c in calls)
        assert b.setup()['phone_asleep'] is (power.startswith('mWakefulness=') or 'state=OFF' in power)
        power = 'mWakefulness=Awake'
        await until(lambda: any('start' in c for c in calls))
        assert not b.setup()['phone_asleep']
        assert sum('start' in c for c in calls) == 1
    finally:
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)


async def test_adb_child_is_reaped_on_cancellation(monkeypatch):
    original = asyncio.create_subprocess_exec
    children = []
    async def run(*args, **kwargs):
        process = await original('/bin/sleep', '10', **kwargs)
        children.append(process)
        return process
    monkeypatch.setattr(server.asyncio, 'create_subprocess_exec', run)
    task = asyncio.create_task(server.adb('devices'))
    try:
        await until(lambda: children)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert children[0].returncode is not None
    finally:
        for child in children:
            if child.returncode is None:
                child.kill()
                await child.communicate()


async def test_connected_app_does_not_reopen_over_another_screen(monkeypatch):
    b = server.Brain(None, Settings(phone_serial='paired'), 'test', lambda _: None)
    calls = []
    real = asyncio.sleep
    async def adb(*args):
        calls.append(args)
        if args == ('devices',):
            return 'paired\tdevice\n'
        if 'pidof' in args:
            return '123'
        if 'start' in args:
            b.phone = object()
        if 'power' in args:
            return 'mWakefulness=Awake'
        return ''
    monkeypatch.delenv('MAJU_PHONE', raising=False)
    monkeypatch.setattr(server, 'adb', adb)
    monkeypatch.setattr(server.asyncio, 'sleep', lambda _: real(.002))
    job = asyncio.create_task(server.keep_phone(b))
    try:
        await until(lambda: calls.count(('devices',)) >= 3)
        b.phone = None
        await until(lambda: sum('reverse' in c for c in calls) >= 2)
        assert sum('start' in c for c in calls) == 1
    finally:
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)


async def test_replacing_phone_resets_recording_and_wake_window(monkeypatch):
    from aiohttp.test_utils import TestClient, TestServer
    from test_server import read
    b = server.Brain(FakeMotors(), Settings(board=False), 'secret', lambda _: None)
    heard = []
    async def listen(pcm):
        heard.append(pcm)
    monkeypatch.setattr(b, 'heard', listen)
    async with TestClient(TestServer(server.build(b, False))) as client:
        first = await client.ws_connect('/phone', headers={'X-Maju':'secret'})
        await read(first, 'config')
        b.open_until = b.body.clock()+10
        await first.send_json(dict(t='listen'))
        await first.send_bytes(b'old recording')
        await until(lambda: b.audio)
        second = await client.ws_connect('/phone', headers={'X-Maju':'secret'})
        await read(second, 'config')
        assert b.audio is None and b.open_until == 0
        await second.send_json(dict(t='audio_end'))
        await second.send_json(dict(t='listen'))
        await second.send_bytes(b'new recording')
        await second.send_json(dict(t='audio_end'))
        await until(lambda: heard)
        assert heard == [b'new recording']
        await second.close()
        await first.close()
