import json

import pytest

from maju.body import STAND, REST
from maju.space import frame
from test_body import World
from test_server import ORIGIN, read, robot, until  # noqa: F401


def mapped():
    w = World()
    w.run(.2)
    s = w.body.space
    w.body.space_action('manual')
    for angle in range(-15, 16):
        w.motors.pos.update(STAND, wrist_roll=-angle, gripper=-45)
        w.run(.1)
        arm, front, left, up = frame(w.body.actual)
        tracks = []
        for key, point in enumerate([(580, 20, 340), (585, 24, 342), (120, 235, 340)], 1):
            v = [p-c+72*l-4*f for p,c,l,f in zip(point,arm[-1],left,front)]
            z,x,y = [sum(a*b for a,b in zip(v,axis)) for axis in (front,left,up)]
            if z > 100:
                tracks.append([key, x/z, y/z])
        s.observe(dict(t='scan',scan=s.scan_id,tracks=tracks), w.body.actual, w.now)
    w.motors.pos.update(REST)
    w.run(.1)
    w.body.space_action('finish')
    return w


def test_scene_uses_observed_rays_and_never_fills_space_behind_a_hit(tmp_path):
    w = mapped()
    s = w.body.space
    scene = s.scene()
    assert any(b['x'] == 575 and b['z'] == 325 for b in scene['obstacles'])
    assert any(275 <= p[0] <= 425 for p in scene['free'])
    assert all(p[0] < 550 for p in scene['free'])
    assert not any(p[1] > 150 for p in scene['free'])
    path = tmp_path/'map.json'
    s.save_map(path)
    assert 'face' not in path.read_text() and 'tracks' not in path.read_text()
    s.clear_map()
    assert not s.scene()['free']
    s.load_map(path)
    assert s.scene() == scene
    data = json.loads(path.read_text())
    data['poses'] = [[0,0,0,0,float('nan')]]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        s.load_map(path)
    assert s.scene() == scene


def test_reach_uses_swept_arm_and_observed_poses_not_face_or_coverage():
    w = World()
    w.run(.1)
    s = w.body.space
    s.coverage = [1]*9
    s.points.append((w.now, (167,0,320)))
    assert {p['state'] for p in w.body.reach()} == {'unknown'}
    w = mapped()
    def lookup():
        return {(p['rise'],p['pitch'],p['yaw']):p['state'] for p in w.body.reach()}
    rows = lookup()
    assert rows[0,0,15] == 'candidate'
    assert rows[0,0,60] == rows[100,0,0] == 'unknown'
    w.body.space.landmarks[200] = (120,235,340)
    assert lookup()[0,0,60] == 'blocked'
    w.body.space.landmarks.clear()
    w.body.space.boxes = [dict(x=-43,y=-18,z=145,w=10,d=10,h=10)]
    assert lookup()[100,0,0] == 'blocked'


def test_saved_old_points_cannot_grant_clearance(tmp_path):
    s = World().body.space
    path = tmp_path/'old.json'
    path.write_text(json.dumps(dict(version=1,landmarks=[[590,0,310]],coverage=[1]*9)))
    s.load_map(path)
    assert s.scene()['obstacles'] and not s.scene()['free'] and not s.poses


def test_unmatched_tracks_never_extend_candidate_range():
    w = mapped()
    s = w.body.space
    s.poses.clear()
    s.phase = 'manual'
    for i in range(16):
        s.observe(dict(t='scan', scan=s.scan_id, tracks=[[100+i,0,0]]), STAND | dict(wrist_roll=-i), w.now)
    assert not s.poses


async def test_disabled_empty_map_does_not_compute_or_stream_routes(robot):
    brain, client = robot
    console = await client.ws_connect('/console', headers=ORIGIN)
    await read(console, 'setup')
    for _ in range(3):
        s = (await read(console, 'status'))['space']
        assert not s.get('review') and not brain.review_task
    await console.close()


async def test_exclusions_keep_geometry_and_screen_level_without_camera(robot):
    brain, client = robot
    b = brain.body
    b.motors.pos['gripper'] = 45
    b.space_action('add', box=dict(x=190, y=0, z=270, w=30, d=30, h=30))
    console = await client.ws_connect('/console', headers=ORIGIN)
    await read(console, 'setup')
    s = (await read(console, 'status'))['space']
    assert not s['enabled'] and not s['level'] and s['arm']
    await until(lambda: brain.review is not None)
    assert brain.review['routes'] and not b.motors.on
    await console.close()


async def test_console_reports_motion_review_and_invalidates_after_clear(robot):
    brain, client = robot
    console = await client.ws_connect('/console', headers=ORIGIN)
    await read(console, 'setup')
    with brain.body.lock:
        s = brain.body.space
        s.landmarks[2] = (120,235,340)
        s.origins[2] = (175,-72,320)
    await until(lambda: bool(getattr(brain, 'review', None) and brain.review['obstacles']))
    for _ in range(8):
        msg = await read(console, 'status')
        review = msg['space'].get('review')
        if review and review['obstacles']:
            break
    assert review['free'] and any(r['state']=='blocked' for r in review['routes'])
    await brain.from_console(dict(t='space', do='clear'))
    await until(lambda: brain.review is None)
    assert not (await read(console,'status'))['space'].get('review') and not brain.body.motors.on
    await console.close()


async def test_review_does_not_move_motors_and_confirmation_adds_only_current_box(robot):
    brain,_ = robot
    b = brain.body
    s = b.space
    s.landmarks[1] = (120,235,340)
    b.tick()
    scene = s.scene()
    box = scene['obstacles'][0]
    assert not s.boxes and not b.motors.on
    with pytest.raises(ValueError):
        await brain.from_console(dict(t='space',do='confirm',box=box | dict(x=777)))
    w = STAND | dict(shoulder_pan=-45,wrist_roll=-15)
    assert not s.blocked(STAND,w)
    await brain.from_console(dict(t='space',do='confirm',box=box))
    assert s.boxes == [box] and s.blocked(STAND,w) and not b.motors.on
    assert brain.settings.space_boxes == s.boxes
    with pytest.raises(ValueError):
        await brain.from_console(dict(t='space',do='confirm',box=box))
    s.clear_map()
    assert s.blocked(STAND,w)
