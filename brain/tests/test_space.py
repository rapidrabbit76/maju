import asyncio
import json
import math

import pytest
from aiohttp import WSServerHandshakeError

from maju import server
from maju.body import RATE, REST, STAND
from maju.motors import Motors, NAMES
from maju.space import frame, geometry, intersects, triangulate
from maju.settings import load
from test_body import World
from test_server import ORIGIN, read, robot, until  # noqa: F401


def signal(seq=1, **values):
    return dict(t='space', seq=seq, cm=0, near=False, approach=False, age=20, yaw=0, pitch=0) | values


def guarded():
    w = World().standing()
    w.body.space.enabled = w.body.space.guard = True
    w.body.space.report(signal(), w.now)
    return w


def test_manual_verifies_every_servo_before_hand_guidance(monkeypatch):
    motors = Motors.__new__(Motors)
    feedback = dict.fromkeys(NAMES, 0)
    monkeypatch.setattr(motors, '_all', lambda register: {'Torque_Enable': feedback}[register])
    assert motors.relaxed()
    feedback['gripper'] = 1
    assert not motors.relaxed()
    del feedback['gripper']
    assert not motors.relaxed()


async def test_manual_packets_keep_capture_alive_but_never_authorize_motion(robot):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await phone.send_json(dict(t='hello', version=20))
    await until(lambda: brain.phone_version == 20 and bool(brain.body.actual))
    await brain.from_console(dict(t='space', do='manual'))
    cmd = await read(phone, 'space')
    assert cmd.get('manual') and cmd['scan'] > 0
    b, s = brain.body, brain.body.space
    clock = await read(phone,'space_clock')
    msg = clock | dict(t='scan', scan=cmd['scan'], seq=1, age=0, portrait=False, tracks=[[7,.15,.2]])
    for bad in [dict(epoch=0), dict(scan=0), dict(age=900), dict(seq=True), dict(tracks=[[1,0,0]]*49)]:
        await brain.from_phone(msg | bad)
    assert not any(s.coverage)
    await brain.from_phone(msg)
    await brain.from_phone(msg)
    assert any(s.coverage) and s.tracks == 1 and not s.ready(b.clock())
    assert s.public(b.clock(), b.actual)['samples'] == 1
    await brain.from_console(dict(t='space', do='finish'))
    await brain.from_phone(msg | dict(seq=2))
    assert s.public(b.clock(), b.actual)['samples'] == 1 and not b.motors.on
    assert not s.ready(b.clock())
    await phone.close()


async def test_split_auto_frames_only_refresh_mapping_and_require_a_matching_guard(robot):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await phone.send_json(dict(t='hello', version=21))
    await until(lambda: brain.phone_version == 21 and bool(brain.body.actual))
    await brain.from_console(dict(t='space', do='auto'))
    cmd = await read(phone, 'space')
    clock = await read(phone, 'space_clock')
    b, s = brain.body, brain.body.space
    guard = clock | signal(1, scan=cmd['scan'], age=0)
    sample = clock | dict(t='scan', scan=cmd['scan'], seq=2, age=0, portrait=False, tracks=[[1, .1, .2]])
    await brain.from_phone(sample)
    assert not s.samples and not s.ready(b.clock())
    await brain.from_phone(guard)
    assert s.ready(b.clock()) and not s.samples
    at = s.at
    for bad in [dict(seq=4), dict(epoch=0), dict(scan=0), dict(age=351), dict(portrait=True)]:
        await brain.from_phone(sample | bad)
    assert not s.samples
    await brain.from_phone(sample)
    await brain.from_phone(sample)
    await brain.from_phone(sample | dict(seq=3))
    assert s.samples == 1 and s.at == at and s.scan_at <= at
    assert not s.ready(at+.51)
    await brain.from_console(dict(t='space', do='cancel'))
    assert cmd.get('split') and not b.motors.on
    await phone.close()


def test_manual_map_survives_slow_face_analysis_and_uses_capture_time():
    w = World(space_enabled=True, space_guard=True)
    w.run(.2)
    b, s = w.body, w.body.space
    s.version = 20
    b.space_action('manual')
    w.run(.4)
    for i in range(48):
        w.motors.pos.update(STAND, wrist_roll=15-i*.65)
        w.run(.1)
        joints = s.history[-4][1]
        arm,front,left,up = frame(joints)
        delta = [p-(c-72*l+4*f) for p,c,l,f in zip((570,40,345),arm[-1],left,front)]
        z,x,y = [sum(a*v for a,v in zip(axis,delta)) for axis in (front,left,up)]
        m = dict(t='scan',scan=s.scan_id,seq=i+1,age=100,portrait=False,tracks=[[7,x/z,y/z]])
        assert s.scan_report(m,w.now,.02)
    assert s.scanning and s.landmarks[7] == (570,40,345)
    assert not s.ready(w.now) and not w.motors.on
    w.run(3.2)
    assert s.phase == 'park' and s.landmarks[7] == (570,40,345)


def test_empty_scan_distinguishes_missing_frames_from_no_texture_and_no_parallax():
    for tracks, outcome in [(None,'no_frames'),([], 'no_features'),([[8,0,0]],'no_depth')]:
        w = World()
        w.run(.2)
        b,s = w.body,w.body.space
        b.space_action('manual')
        w.run(.1)
        if tracks is not None:
            s.report(signal(scan=s.scan_id,tracks=tracks),w.now)
        b.space_action('finish')
        assert s.outcome == outcome


def test_manual_refuses_to_drop_a_powered_arm():
    w = World().standing()
    with pytest.raises(ValueError):
        w.body.space_action('manual')
    assert w.motors.on and w.body.state == 'standing'
    w.body.state = 'resting'
    with pytest.raises(ValueError):
        w.body.space_action('manual')
    assert w.motors.on and not w.body.space.scanning


def test_manual_requires_measured_rest_and_survives_reconnect_retries():
    w = World()
    w.run(.1)
    b = w.body
    w.motors.pos.update(STAND)
    with pytest.raises(ValueError):
        b.space_action('manual')
    w.motors.pos.update(REST)
    b.space_action('manual')
    w.motors.broken = True
    w.run(1)
    b.detach()
    b.detach()
    assert b.space.phase == 'park'


def test_android_portrait_frames_pause_manual_capture_without_unlocking():
    w = World()
    w.run(.1)
    b, s = w.body, w.body.space
    b.space_action('manual')
    w.motors.pos['gripper'] = 45
    for seq in range(1,45):
        w.run(.1)
        s.report(signal(seq), w.now)
    assert s.phase == 'manual' and not any(s.coverage)
    w.motors.pos['gripper'] = -45
    w.run(.1)
    s.report(signal(45, age=0, scan=s.scan_id, tracks=[]), w.now)
    assert any(s.coverage)


@pytest.mark.parametrize('action', ['auto', 'guard'])
def test_standing_protection_checks_return_before_accepting(action):
    w = World().standing()
    b = w.body
    b.space.boxes = [dict(x=200, y=0, z=90, w=10, d=10, h=10)]
    b.space_action('enable')
    b.space.report(signal(), w.now)
    with pytest.raises(ValueError, match='복귀'):
        b.space_action(action)
    assert not b.space.guard and not b.space.scanning


def test_auto_brakes_before_waiting_for_camera():
    w = World().standing()
    w.person = 55
    w.run(.4)
    b = w.body
    assert abs(b.yaw.vel) > 5
    b.space_action('auto')
    target = w.motors.goal.copy()
    w.run(.3)
    assert b.yaw.vel == 0 and w.motors.goal == target and b.actual == target


def test_servo_refusal_ends_scan_without_dropping_powered_arm(monkeypatch):
    w = World().standing()
    b = w.body
    b.space_action('auto')
    def refuse():
        raise RuntimeError('sync read refused')
    monkeypatch.setattr(w.motors,'read',refuse)
    w.run(.1)
    assert b.state == 'fault' and b.lost and w.motors.on and not b.space.scanning


async def test_console_gets_new_direction_check_state(robot):
    brain, client = robot
    console = await client.ws_connect('/console', headers=ORIGIN)
    assert (await read(console,'setup'))['signs']
    await brain.from_console(dict(t='recheck'))
    assert not (await asyncio.wait_for(read(console,'setup'), 1))['signs']
    brain.settings.signs_checked = True
    assert (await asyncio.wait_for(read(console,'setup'), 1))['signs']
    await console.close()


def test_manual_reads_encoders_without_driving_and_keeps_points(tmp_path):
    w = World()
    w.run(.2)
    b, s = w.body, w.body.space
    before = w.motors.goal.copy()
    b.space_action('manual')
    assert s.phase == 'manual' and s.scanning and s.enabled and not s.guard
    for act in (b.stand, b.detach, lambda: b.aim([('left', 30)], 1), lambda: b.space_action('auto')):
        with pytest.raises(ValueError):
            act()
    w.person = 25
    for i in range(25):
        w.motors.pos.update(STAND, wrist_roll=12-i)
        w.run(.1)
        b.play('shake')
        assert not w.motors.on and w.motors.goal == before
        arm, front, left, up = frame(b.actual)
        delta = [p-(c-72*l+4*f) for p,c,l,f in zip((570,40,345),arm[-1],left,front)]
        z, x, y = [sum(a*v for a,v in zip(axis,delta)) for axis in (front,left,up)]
        assert s.report(signal(i+1, age=0, near=True, scan=s.scan_id, tracks=[[7,x/z,y/z]]), w.now)
    assert s.landmarks[7] == (570,40,345) and sum(s.coverage) >= 3
    with pytest.raises(ValueError):
        b.space_action('finish')
    w.motors.pos.update(REST)
    w.run(.1)
    b.space_action('finish')
    assert not s.scanning and not s.enabled and not w.settings.space_enabled
    assert not w.motors.on and b.state == 'resting'
    s.save_map(tmp_path/'manual.json')
    assert s.landmarks[7] == (570,40,345)


@pytest.mark.parametrize('reason', ['cancel', 'phone', 'stale', 'motor'])
def test_manual_interruption_does_not_unlock_stand(reason):
    w = World(space_enabled=True, space_guard=True)
    w.run(.2)
    b, s = w.body, w.body.space
    b.space_action('manual')
    if reason == 'cancel':
        b.space_action('cancel')
    elif reason == 'phone':
        s.phone_lost()
    elif reason == 'motor':
        w.motors.broken = True
    w.run(5)
    assert not s.scanning and s.phase == 'park' and s.guard and s.enabled
    w.motors.broken = False
    if reason == 'motor':
        assert b.lost
        b.detach()
        b.attach(w.motors)
    s.report(signal(), w.now)
    with pytest.raises(ValueError):
        b.stand()
    assert not w.motors.on
    b.space_action('finish')
    assert not s.phase and s.guard and s.enabled


async def test_manual_console_disconnect_stops_phone_tracking_but_keeps_lock(robot):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await phone.send_json(dict(t='hello', version=19))
    console = await client.ws_connect('/console', headers=ORIGIN)
    await read(console, 'setup')
    await until(lambda: bool(brain.body.actual) and brain.phone_version == 19)
    await console.send_json(dict(t='space', do='manual'))
    packet = await read(phone, 'space')
    assert packet['on'] and packet['scan'] > 0
    await phone.send_json(dict(t='stand'))
    await console.close()
    assert not (await read(phone, 'space'))['on']
    assert not brain.body.motors.on and brain.body.space.phase == 'park'
    await brain.from_console(dict(t='space', do='finish'))
    assert brain.body.state == 'resting'


def test_enable_detection_and_guard_while_standing():
    w = World().standing()
    b = w.body
    b.space_action('enable')
    b.space.report(signal(), w.now)
    b.space_action('guard')
    assert b.space.guard and b.state == 'standing'
    with pytest.raises(ValueError):
        b.space_action('disable')


@pytest.mark.parametrize('standing', [False, True])
def test_auto_prepares_from_either_posture_then_sweeps_both_axes(standing):
    w = World(pan_range=85, yaw_range=75)
    if standing:
        w.standing()
        w.person = 70
        w.run(5)
        assert w.gaze()[0] > 60
    else:
        w.run(.2)
    b, s = w.body, w.body.space
    b.space_action('auto')
    assert s.phase == 'prepare' and s.guard and s.enabled
    initial = w.motors.goal.copy()
    w.run(.3)
    assert w.motors.goal == initial and w.motors.on == standing
    pitches, yaws = [], []
    for i in range(35*RATE):
        s.report(signal(i+1, scan=s.scan_id, tracks=[]), w.now)
        w.run(1/RATE)
        if s.phase == 'sweep':
            yaws.append(w.gaze()[0])
            pitches.append(w.gaze()[1])
        if not s.scanning:
            break
    assert s.held == 'review' and s.outcome == 'done' and b.state == 'standing'
    assert -16 < min(yaws) < -12 and 12 < max(yaws) < 16
    assert min(pitches) < -4 and max(pitches) > 4
    assert max(map(abs, w.gaze())) < 2 and w.settings.follow
    assert w.settings.space_guard and w.settings.space_enabled
    frozen = w.motors.goal.copy()
    w.person = 45
    for j in range(15):
        s.report(signal(i+2+j), w.now)
        w.run(.1)
    assert w.motors.goal == frozen
    b.space_action('reset')
    assert not s.held


@pytest.mark.parametrize('block', ['near','missing','cancel','box','lie','moving'])
def test_auto_never_energizes_until_ready(block):
    w = World()
    w.run(.2)
    b, s = w.body, w.body.space
    if block == 'box':
        b.space_action('add', box=dict(x=200, y=0, z=90, w=10, d=10, h=10))
    b.space_action('auto')
    with pytest.raises(ValueError):
        b.stand()
    for i in range(6*RATE):
        if block == 'moving':
            w.motors.pos['shoulder_pan'] += .4
        if i == 5 and block == 'cancel':
            b.space_action('cancel')
        if i == 5 and block == 'lie':
            b.lie()
        s.report(signal(i+1, near=block == 'near', scan=s.scan_id if block != 'missing' else 0, tracks=[]), w.now)
        w.run(1/RATE)
        assert not w.motors.on
    assert not s.scanning and not s.held and b.state == 'resting' and s.outcome != 'done'


def test_auto_stops_on_sensor_loss_while_rising():
    w = World()
    w.run(.2)
    b, s = w.body, w.body.space
    b.space_action('auto')
    for i in range(32):
        s.report(signal(i+1, scan=s.scan_id, tracks=[]), w.now)
        w.run(1/RATE)
    assert w.motors.on and b.state == 'rising'
    w.run(1)
    assert s.held and not s.scanning
    held = w.motors.goal.copy()
    w.run(1)
    assert w.motors.goal == held


def test_display_frames_follow_pan_lift_neck_and_screen_independently():
    s = World().body.space
    def frames(**changes):
        return s.public(100, STAND | dict(gripper=-45) | changes)['frames']
    base = frames()
    pan = frames(shoulder_pan=-90)
    lift = frames(shoulder_lift=-60)
    yaw = frames(wrist_roll=-45)
    roll = frames(gripper=45)
    assert base[0] == pan[0] and base[1][0] == pan[1][0]
    assert base[2][0] == pytest.approx([69.235,-18.278,116.6],abs=.01)
    assert pan[2][0] == pytest.approx([57.113,30.399,116.6],abs=.01)
    assert base[:2] == lift[:2] and base[2][0] == lift[2][0] and base[3][0] != lift[3][0]
    assert base[:5] == yaw[:5] and base[5][0] == yaw[5][0] and base[6][0] != yaw[6][0]
    assert base[:6] == roll[:6] and base[6][0] == roll[6][0]
    assert base[6][3] == roll[6][3] and roll[6][1] == pytest.approx([0,0,-1])


def test_v2_neck_is_coaxial_with_wrist_and_rotor_is_fixed_to_dock():
    s = World().body.space
    for pitch in (-18, 0, 25, 60):
        f = s.public(100, STAND | dict(wrist_flex=-75+pitch, gripper=-45))['frames']
        assert f[5][2] == pytest.approx(f[4][1])
        assert f[6][0] == pytest.approx([p+74*u+81*d for p,u,d in zip(f[5][0], f[5][2], f[5][3])])


def test_auto_enable_failure_does_not_terminate_control_loop(monkeypatch):
    w = World()
    w.run(.2)
    s = w.body.space
    w.body.space_action('auto')
    def fail():
        raise RuntimeError('servo')
    monkeypatch.setattr(w.motors, 'enable', fail)
    for i in range(42):
        s.report(signal(i+1, scan=s.scan_id, tracks=[]), w.now)
        w.run(1/RATE)
    assert not s.scanning and not w.motors.on and w.body.state == 'fault'


@pytest.mark.parametrize('interrupt', [True,False])
def test_real_servo_preparation_allows_camera_updates_before_torque(monkeypatch, interrupt):
    w = World()
    w.run(.2)
    b, s = w.body, w.body.space
    class Bus:
        def __init__(self):
            self.on = False
            self.prepared = []

        def enable_torque(self, **_):
            self.on = True

    motors = Motors.__new__(Motors)
    bus = motors.bus = Bus()
    def prepare(names):
        bus.prepared.extend(names)
        w.now += .11*len(names)

    motors._prepare = prepare
    motors.read = w.motors.read
    motors.health = w.motors.health
    motors.relaxed = w.motors.relaxed
    motors.limits = w.motors.limits
    motors.write = w.motors.write
    b.motors = motors
    b.space_action('auto')
    for i in range(100):
        s.report(signal(i+1, near=interrupt and len(bus.prepared) >= 4, scan=s.scan_id, tracks=[]),w.now)
        w.run(1/RATE)
        if not s.scanning or bus.on:
            break
    if interrupt:
        assert not bus.on and not s.scanning
    else:
        assert bus.on and bus.prepared == list(NAMES)
        assert s.ready(w.now) and b.state == 'rising'


def test_auto_rejects_stale_or_interrupted_camera_during_preparation():
    w = World()
    w.run(.2)
    s = w.body.space
    w.body.space_action('auto')
    s.report(signal(1, scan=s.scan_id, tracks=[]),w.now)
    w.run(.7)
    for i in range(50):
        s.report(signal(i+2, scan=s.scan_id, tracks=[]),w.now)
        w.run(1/RATE)
    assert not s.scanning and not w.motors.on


def test_resting_auto_waits_for_new_stream_without_reusing_previous_monitor_frame():
    w = World(space_enabled=True, space_guard=True)
    b, s = w.body, w.body.space
    w.run(.3)
    s.report(signal(1, age=190), w.now, .12)
    w.run(.1)
    assert s.ready(w.now)
    b.space_action('auto')
    w.run(.2)
    assert s.phase == 'prepare' and not s.ready(w.now) and not w.motors.on
    for seq in range(2, 11):
        s.report(signal(seq, age=40, scan=s.scan_id, tracks=[]), w.now, .03)
        w.run(.1)
        if seq < 9:
            assert not w.motors.on
    assert b.state == 'rising' and w.motors.on


def test_auto_rejects_hazard_present_before_start():
    w = World(space_enabled=True, space_guard=True)
    w.run(.2)
    s = w.body.space
    s.report(signal(1, near=True), w.now)
    w.body.space_action('auto')
    w.run(.1)
    assert not s.scanning and not w.motors.on and s.outcome == 'near'


def test_center_to_sweep_accepts_in_flight_scan_without_extending_freshness():
    w = World()
    w.run(.2)
    b, s = w.body, w.body.space
    b.space_action('auto')
    for seq in range(1, 250):
        if seq % 5 == 0:
            s.report(signal(seq, age=180, scan=s.scan_id, tracks=[]), w.now, .035)
        w.run(1/RATE)
        if s.phase == 'sweep':
            break
    assert s.phase == 'sweep'
    before = s.samples
    for step in range(1, 11):
        if step in (1, 6):
            s.report(signal(seq+step, age=180, scan=s.scan_id, tracks=[]), w.now, .035)
        w.run(1/RATE)
    assert s.samples == before+2 and s.scanning and not s.held
    w.run(.51)
    assert s.held == 'stale' and not s.scanning


def test_web_model_has_meshes_for_all_six_axes_and_base():
    from pathlib import Path
    import struct
    data = (Path(server.HERE)/'web'/'maju.mesh').read_bytes()
    assert data[:4] == b'MAJ1'
    groups = set()
    start = 4
    while start < len(data):
        group, red, green, blue, vertices, triangles = struct.unpack_from('<4BHH',data,start)
        groups.add(group)
        assert vertices and triangles
        start += 8 + vertices*6
        assert max(struct.unpack_from(f'<{triangles*3}H',data,start)) < vertices
        start += triangles*6
    assert start == len(data) and groups == set(range(7))


def test_geometry_and_intermediate_obstacle():
    arm = geometry(STAND)
    assert arm[-2] == pytest.approx([85.6, -.2, 245.6], abs=.2)
    assert geometry(REST)[-2] == pytest.approx([98.8, -.2, 201.9], abs=.2)
    assert geometry(STAND | dict(shoulder_lift=-30, elbow_flex=-48, wrist_flex=-12))[-2][2] == pytest.approx(422.2, abs=.2)
    assert intersects((-80, 0, 0), (80, 0, 0), (-2, -2, -2), (2, 2, 2))
    assert not intersects((-80, 3, 0), (80, 3, 0), (-2, -2, -2), (2, 2, 2))


def test_triangulation_requires_parallax_and_positive_depth():
    assert triangulate(((0, 0, 0), (1, 0, 0)), ((0, 60, 0), (1, -.1, 0))) == pytest.approx((600, 0, 0), abs=1)
    for ray in [((0, 60, 0), (1, 0, 0)), ((0, 60, 0), (1, .1, 0)), ((0, 1, 0), (1, -.1, 0))]:
        assert triangulate(((0, 0, 0), (1, 0, 0)), ray) is None


def test_feature_tracks_make_a_3d_map_and_save_only_geometry(tmp_path):
    s = guarded().body.space
    s.start_scan(100)
    point = (570, 40, 345)
    for i, angle in enumerate([-15, -8, 0, 8, 15]):
        joints = STAND | dict(wrist_roll=-angle)
        arm, front, left, up = frame(joints)
        delta = [p-(c-72*l+4*f) for p, c, l, f in zip(point, arm[-1], left, front)]
        def project(axis):
            return sum(x*y for x, y in zip(delta, axis))
        track = [7, project(left)/project(front), project(up)/project(front)]
        now = 100+i*.1
        s.history.append((now, joints))
        s.report(signal(i+2, age=0, scan=s.scan_id, tracks=[track]), now)
    s.finish_scan()
    assert list(s.landmarks.values()) == [point]
    path = tmp_path/'space.json'
    s.save_map(path)
    saved = json.loads(path.read_text())
    assert set(saved) == {'version', 'landmarks', 'coverage', 'origins', 'poses'}
    assert saved['version'] == 2 and saved['poses'] and saved['origins']
    assert not path.stat().st_mode & 0o077
    s.clear_map()
    s.load_map(path)
    assert list(s.landmarks.values()) == [point] and s.loaded
    path.write_text('{"landmarks":[[0,0,NaN]]}')
    with pytest.raises(ValueError):
        s.load_map(path)


def test_transient_proximity_cannot_be_missed_between_ticks():
    w = guarded()
    w.body.space.report(signal(2, near=True), w.now)
    w.body.space.report(signal(3), w.now+.01)
    w.run(1/RATE)
    assert w.body.space.held == 'near'


def test_unconfirmed_scan_never_moves_and_cancel_stays_held():
    w = guarded()
    w.body.space_action('scan')
    for seq in range(2, 14):
        w.body.space.report(signal(seq), w.now)
        w.run(1/RATE)
    assert abs(w.gaze()[0]) < .5
    w.body.space_action('cancel')
    assert w.body.space.held and not w.body.space.scanning


def test_scan_stops_if_feature_stream_stops():
    w = guarded()
    w.body.space_action('scan')
    w.body.space.report(signal(2, scan=w.body.space.scan_id, tracks=[]), w.now)
    for seq in range(3, 17):
        w.body.space.report(signal(seq), w.now)
        w.run(.1)
    assert w.body.space.held and not w.body.space.scanning
    state = w.body.space.public(w.now, w.body.actual)
    assert state['reason'] == 'clear' and state['stop']['cause'] == 'frames'
    assert state['stop']['phase'] == 'sweep'


def test_recovered_signal_does_not_erase_stop_or_allow_early_resume():
    w = guarded()
    b, s = w.body, w.body.space
    w.run(.6)
    s.report(signal(2), w.now)
    view = s.public(w.now, b.actual)
    assert view['held'] and view['reason'] == 'clear'
    assert view['stop']['cause'] == 'stale' and view['stop']['elapsed_ms'] >= 500
    for seq in range(3, 11):
        assert b.resume_state(w.now) == 'wait'
        with pytest.raises(ValueError):
            b.space_action('reset')
        w.run(.1)
        s.report(signal(seq), w.now)
    w.run(1/RATE)
    assert b.resume_state(w.now) == 'ready' and s.held
    s.report(signal(12, near=True), w.now)
    assert b.resume_state(w.now) == 'wait'
    assert s.public(w.now, b.actual)['stop'] == view['stop']
    assert s.public(w.now, b.actual)['reason'] == 'near'


@pytest.mark.parametrize('delay,age,cause', [(None, 50, 'clock'), (.3, 210, 'late'), (.02, 400, 'invalid')])
def test_bad_report_stays_latched_after_next_good_frame(delay, age, cause):
    w = guarded()
    b, s = w.body, w.body.space
    assert not s.report(signal(2, age=age), w.now, delay)
    assert s.report(signal(3), w.now)
    w.run(1/RATE)
    info = s.public(w.now, b.actual)
    assert info['held'] and info['ready']
    assert info['stop']['cause'] == cause
    assert info['stop']['echo_ms'] == (None if delay is None else round(delay*1000))
    assert b.resume_state(w.now) == 'wait'


def test_resting_monitor_remembers_expiry_between_console_updates():
    w = World(space_enabled=True, space_guard=True)
    w.run(.1)
    s = w.body.space
    s.report(signal(age=180), w.now, .035)
    w.run(.3)
    s.report(signal(2), w.now, .02)
    view = s.public(w.now, w.body.actual)
    assert view['ready'] and not view['held']
    assert view['timing']['gap_ms'] == 300
    assert view['last_gap'] == dict(gap_ms=300, age_ms=180, echo_ms=35, elapsed_ms=515)


def test_scan_timeout_and_rising_hold_require_different_actions():
    w = guarded()
    b, s = w.body, w.body.space
    b.space_action('scan')
    s.sweep_at = w.now-25
    w.run(1/RATE)
    assert s.held == 'timeout' and s.outcome == 'timeout'
    w = World(space_enabled=True, space_guard=True)
    w.run(.2)
    b, s = w.body, w.body.space
    s.report(signal(), w.now)
    b.stand()
    w.run(.6)
    for i in range(2, 13):
        s.report(signal(i), w.now)
        w.run(.1)
    assert b.resume_state(w.now) == 'lower'
    with pytest.raises(ValueError, match='눕혀'):
        b.space_action('reset')


def test_motor_error_during_scan_is_not_a_camera_timeout():
    w = guarded()
    w.body.space_action('scan')
    w.motors.broken = True
    w.run(1/RATE)
    s = w.body.space.public(w.now, w.body.actual)
    assert s['held'] and s['stop']['cause'] == 'motor' and s['stop']['phase'] == 'sweep'


@pytest.mark.parametrize('stop', ['near', 'lie', 'drop', None])
def test_guarded_stand_accepts_live_reports_between_servos_and_can_cancel(stop):
    w = World(space_enabled=True, space_guard=True)
    w.run(.2)
    b, s = w.body, w.body.space
    m = Motors.__new__(Motors)
    def prepare(names):
        w.now += .11*len(names)
    m._prepare = prepare
    m.engage = w.motors.enable
    m.read, m.limits, m.health, m.write = w.motors.read, w.motors.limits, w.motors.health, w.motors.write
    b.motors = m
    s.report(signal(), w.now)
    b.stand()
    assert not w.motors.on
    for i in range(2, 80):
        if stop == 'lie' and i == 6:
            b.lie()
        if stop != 'drop':
            s.report(signal(i, near=stop == 'near' and i == 6), w.now, .02)
        w.run(1/RATE)
    if stop:
        assert not w.motors.on and b.state == 'resting'
    else:
        assert w.motors.on and not s.held and b.state in ('rising', 'standing')


@pytest.mark.parametrize('hazard', [dict(near=True), dict(cm=23), dict(approach=True)])
def test_hazard_holds_and_requires_explicit_reset(hazard):
    w = guarded()
    w.body.aim([('left', 50)], 2)
    w.run(.1)
    w.body.space.report(signal(2, **hazard), w.now)
    w.run(1/RATE)
    held = w.motors.goal.copy()
    assert w.body.space.held and not w.body.aims and w.motors.on
    w.body.play('shake')
    w.body.space.report(signal(3), w.now)
    w.run(.15)
    assert w.motors.goal == held and w.body.space.held
    with pytest.raises(ValueError):
        w.body.space_action('reset')
    for seq in range(4, 15):
        w.body.space.report(signal(seq), w.now)
        w.run(.1)
    w.body.space_action('reset')
    assert not w.body.space.held and not w.body.gesture


def test_missing_data_stops_motion_but_not_phone_loss_recovery():
    w = guarded()
    w.run(.8)
    assert w.body.space.held and w.body.space.reason(w.now) == 'stale'
    w.phone = False
    w.run(20)
    assert w.body.state == 'resting' and not w.motors.on


def test_scan_cannot_continue_after_disconnect_or_camera_change():
    w = guarded()
    w.body.space_action('scan')
    w.body.space.phone_lost()
    w.run(1/RATE)
    assert w.body.space.held and not w.body.space.scanning


def test_preview_only_does_not_drive_or_block_motors():
    w = World()
    w.body.space_action('enable')
    w.body.space.report(signal(near=True), w.now)
    w.run(.2)
    assert not w.motors.on
    w.body.stand()
    w.run(4)
    assert w.body.state == 'standing' and not w.body.space.held


def test_nearby_face_reduces_tracking_speed():
    w = guarded()
    w.person = 65
    for seq in range(2, 25):
        w.body.space.report(signal(seq, cm=50), w.now)
        w.run(1/RATE)
        assert abs(w.body.yaw.vel) <= 25
    assert not w.body.space.held


def test_risk_while_rising_and_hot_recovery():
    w = World()
    w.run(.2)
    s = w.body.space
    s.enabled = s.guard = True
    with pytest.raises(ValueError):
        w.body.stand()
    assert not w.motors.on
    s.report(signal(), w.now)
    w.body.stand()
    w.run(.2)
    s.report(signal(2, near=True), w.now)
    w.run(3)
    assert s.held and w.motors.on
    w.motors.temperature = 60
    w.run(16)
    assert w.body.state == 'resting' and not w.motors.on


def test_box_rejects_stand_and_bad_inputs():
    w = World()
    w.run(.2)
    s = w.body.space
    s.enabled = s.guard = True
    s.report(signal(), w.now)
    box = dict(x=160, y=0, z=310, w=40, d=40, h=40)
    for bad in (box | dict(x=math.nan), box | dict(w=0), {}, box | dict(y=True)):
        with pytest.raises(ValueError):
            w.body.space_action('add', box=bad)
    w.body.space_action('add', box=box)
    with pytest.raises(ValueError):
        w.body.stand()
    assert not w.motors.on
    w.body.space_action('remove', index=0)
    w.body.stand()
    assert w.motors.on


def test_reports_reject_replay_stale_and_nonfinite():
    w = guarded()
    s = w.body.space
    s.report(signal(2, near=True), w.now)
    for m in [signal(1), signal(3, age=800), signal(4, cm=-1), signal(5, yaw=math.inf), signal(6, near=0)]:
        s.report(m, w.now)
        assert s.reason(w.now) != 'clear'
    assert not s.ready(w.now+1)


def test_invalid_zone_does_not_silently_drop_guard(tmp_path):
    f = tmp_path/'settings.json'
    f.write_text(json.dumps(dict(space_guard=True, space_enabled=True, space_boxes=[dict(w=1)])))
    with pytest.raises(ValueError):
        load(f)


def test_forbidden_space_on_return_path_prevents_standing():
    w = World()
    w.run(.2)
    w.motors.pos.update(STAND)
    s = w.body.space
    s.enabled = s.guard = True
    s.report(signal(), w.now)
    w.body.space_action('add', box=dict(x=200, y=0, z=90, w=10, d=10, h=10))
    assert not s.blocked(STAND, STAND)
    assert s.blocked(STAND, REST)
    with pytest.raises(ValueError):
        w.body.stand()


async def test_replacement_phone_requires_pairing_and_monitor_opt_in(robot):
    brain, client = robot
    brain.body.space_action('enable')
    brain.pairing = dict(serial='other', code='1234')
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await phone.send_json(dict(t='hello', version=19))
    await until(lambda: brain.phone_version == 19)
    assert not brain.space_command or not brain.space_command[0]
    await brain.pair('paired', '', True)
    assert not brain.body.space.enabled
    await brain.from_console(dict(t='space', do='enable'))
    assert brain.space_command[0]
    await phone.close()


async def test_clock_requires_recent_challenge(robot):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await phone.send_json(dict(t='hello', version=19))
    await until(lambda: brain.phone_version == 19)
    await brain.from_console(dict(t='space', do='enable'))
    await brain.from_phone(signal())
    assert not brain.body.space.ready(brain.body.clock())
    tick = await read(phone, 'space_clock')
    await brain.from_phone(signal(2, stamp=tick['stamp']-999, epoch=tick['epoch']))
    assert not brain.body.space.ready(brain.body.clock())
    await brain.from_phone(signal(3, stamp=tick['stamp'], epoch=tick['epoch']))
    assert brain.body.space.ready(brain.body.clock())


@pytest.mark.parametrize('scan', [True, False])
async def test_guard_clock_does_not_charge_a_whole_idle_interval_to_a_fresh_frame(robot, scan):
    brain, client = robot
    phone = await client.ws_connect('/phone', headers={'X-Maju':'secret'})
    await phone.send_json(dict(t='hello', version=20))
    await until(lambda: brain.phone_version == 20 and bool(brain.body.actual))
    if scan:
        await brain.from_console(dict(t='space',do='auto'))
    else:
        await brain.from_console(dict(t='space',do='enable'))
        brain.body.space.report(signal(), brain.body.clock())
        await brain.from_console(dict(t='space',do='guard'))
    await read(phone,'space')
    clocks = [await read(phone,'space_clock') for _ in range(4)]
    elapsed = clocks[-1]['stamp']-clocks[0]['stamp']
    assert 0 < elapsed < 240
    assert brain.main_clock.delay(clocks[0], clocks[0]['stamp']/1000+.34) == pytest.approx(.34)
    assert brain.main_clock.delay(clocks[0], clocks[0]['stamp']/1000+.36) is None
    assert not brain.body.motors.on
    await brain.from_console(dict(t='space',do='cancel'))
    await phone.close()


async def test_scan_storage_is_explicit_and_clear_preserves_boxes(robot, tmp_path):
    brain, _ = robot
    brain.space_file = tmp_path/'space-map.json'
    s = brain.body.space
    box = dict(x=500, y=200, z=100, w=40, d=40, h=40)
    await brain.from_console(dict(t='space', do='add', box=box))
    s.landmarks[8] = (500, 0, 100)
    assert not brain.space_file.exists()
    await brain.from_console(dict(t='space', do='save'))
    assert brain.space_file.is_file() and s.saved
    await brain.from_console(dict(t='space', do='clear'))
    assert not brain.space_file.exists() and not s.saved and not s.landmarks
    assert s.boxes == [box]


async def test_closing_last_console_aborts_active_scan(robot):
    brain, client = robot
    console = await client.ws_connect('/console', headers=ORIGIN)
    await read(console, 'setup')
    await until(lambda: bool(brain.body.actual))
    with brain.body.lock:
        brain.body.space.start_scan(brain.body.clock())
    await console.close()
    await until(lambda: not brain.consoles)
    assert not brain.body.space.scanning


def test_scan_has_bounded_motion_and_never_stores_frames():
    w = guarded()
    w.body.space_action('scan')
    s = w.body.space
    assert s.scanning
    for i in range(RATE*12):
        s.report(signal(i+2, scan=s.scan_id, tracks=[]), w.now)
        w.run(1/RATE)
        if not s.scanning:
            break
    assert not s.scanning and s.held == 'review'
    assert 12 < max(w.trace) <= 16 and -16 <= min(w.trace) < -12
    assert abs(w.trace[-1]) < 2
    assert sum(s.coverage) >= 3
    assert 'tracks' not in json.dumps(s.public(w.now, w.body.actual))
    w.body.space_action('clear')
    assert not any(s.coverage)


async def test_observer_is_single_use_and_isolated(robot, monkeypatch):
    brain, client = robot
    primary = await client.ws_connect('/phone', headers={'X-Maju': 'secret'})
    await primary.send_json(dict(t='hello', version=19))
    await until(lambda: brain.phone_version == 19)
    brain.settings.phone_serial = 'main'
    await brain.from_console(dict(t='space', do='enable'))
    assert (await read(primary, 'space'))['on']
    tick = await read(primary, 'space_clock')
    await primary.send_json(signal(stamp=tick['stamp'], epoch=tick['epoch']))
    await until(lambda: brain.body.space.ready(brain.body.clock()))
    seen = []

    async def phones():
        return [dict(serial=n, ready=True, app=True) for n in ('main', 'aux')]

    async def launch(serial, ticket):
        seen.append((serial, ticket))

    monkeypatch.setattr(server, 'phones', phones)
    monkeypatch.setattr(server, 'launch_observer', launch)
    with pytest.raises(ValueError):
        await brain.from_console(dict(t='space', do='observer', serial='main'))
    await brain.from_console(dict(t='space', do='observer', serial='aux'))
    assert seen[0][0] == 'aux' and len(seen[0][1]) == 64
    headers = {'X-Maju-Observer': seen[0][1]}
    with pytest.raises(WSServerHandshakeError):
        await client.ws_connect('/observer', headers={'X-Maju': 'secret'})
    obs = await client.ws_connect('/observer', headers=headers)
    with pytest.raises(WSServerHandshakeError):
        await client.ws_connect('/observer', headers=headers)
    beat = brain.body.phone_at
    tick = await read(obs, 'space_clock')
    await obs.send_json(dict(t='zone', state='blocked', cells=[1]*48, seq=1, age=10, stamp=tick['stamp'], epoch=tick['epoch']))
    await until(lambda: brain.body.space.observer == 'blocked')
    assert brain.body.space.reason(brain.body.clock()) == 'observer'
    await obs.send_json(dict(t='stand'))
    await until(lambda: brain.body.space.observer == 'lost')
    assert brain.body.phone_at == beat and brain.body.state == 'resting' and not primary.closed
    await brain.from_console(dict(t='space', do='disable'))
    assert not (await read(primary, 'space'))['on']
    assert brain.body.space.observer == 'off'
