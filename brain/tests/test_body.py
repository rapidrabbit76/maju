import math

import pytest

from maju.body import HARD_YAW, RATE, STAND, Body
from maju.motors import FakeMotors
from maju.settings import Settings


class World:
    """시간을 직접 흘리며 폰이 계속 신호를 보내는 상황을 흉내 낸다."""

    def __init__(self, **values):
        self.now = 100.
        self.settings = Settings(signs_checked=True, **values)
        self.motors = FakeMotors()
        self.body = Body(self.motors, self.settings, lambda: self.now)
        self.phone = True
        self.person, self.height = None, 0
        self.trace = []

    def gaze(self):
        p, s = self.motors.pos, self.settings
        return s.yaw_sign*(p['wrist_roll']+p['shoulder_pan']), 90+p['shoulder_lift']+p['elbow_flex']+p['wrist_flex']

    def above(self):
        """0.6 m 앞 얼굴의 높이 차이(mm)를 각도로 바꾼다. 팔을 펴면 폰이 11 cm 올라간다."""
        return math.degrees(math.atan2(self.height-140*(75-self.motors.pos['elbow_flex'])/85, 600))

    def run(self, seconds, latency=0.):
        for _ in range(round(seconds*RATE)):
            self.now += 1/RATE
            if self.phone:
                head = self.gaze()[0]
                past = self.trace[-max(1, round(latency*RATE))] if latency and self.trace else head
                if self.person is None:
                    self.body.phone(dict(t='face', seen=False))
                else:
                    self.body.phone(dict(t='face', seen=True, yaw=self.person-past, pitch=self.above()-self.gaze()[1], age=latency*1000))
            self.body.tick()
            self.trace.append(self.gaze()[0])

    def standing(self, alone=False):
        self.person = None if alone else 0
        self.run(.2)
        self.body.stand()
        self.run(6)
        self.person = None
        assert self.body.state == 'standing'
        return self


def test_does_not_stand_by_itself_or_without_phone():
    w = World()
    w.phone = False
    w.run(1)
    assert w.body.state == 'resting' and not w.motors.on
    with pytest.raises(ValueError):
        w.body.stand()


def test_follows_a_face_without_shaking():
    w = World().standing()
    w.person = 30
    w.run(4, latency=.15)
    late = w.trace[-RATE:]
    assert all(abs(v-30) < 3 for v in late)
    assert max(late)-min(late) < 1
    assert max(w.trace) < 34


def late_camera(w, seconds, where, delay=.2, every=3):
    """초당 10번만 보이고 0.2초 늦게 오는 카메라. (사람 자리, 고개)의 기록을 돌려준다."""
    past, out = [], []
    for n in range(round(seconds*RATE)):
        w.now += 1/RATE
        past.append((where(n/RATE), w.gaze()[0]))
        w.body.heartbeat()
        if n % every == 0:
            there, head = past[max(0, n-round(delay*RATE))]
            w.body.phone(dict(t='face', seen=True, yaw=there-head, pitch=-w.gaze()[1], dist=.6, age=delay*1000))
        w.body.tick()
        out.append((past[-1][0], w.gaze()[0]))
    return out


def test_keeps_up_with_someone_walking_and_stops_without_overshoot():
    w = World(speed=80, yaw_range=80).standing()
    walk = late_camera(w, 8, lambda t: 35*math.sin(t*math.pi/2))[2*RATE:]
    assert sum(abs(a-b) for a, b in walk)/len(walk) < 12
    w = World(speed=80, yaw_range=80).standing()
    late_camera(w, 2, lambda t: 0)
    jump = late_camera(w, 4, lambda t: 40)
    assert next(i for i, (a, b) in enumerate(jump) if abs(a-b) < 4) < 1.3*RATE
    assert max(b for _, b in jump) < 44 and max(b for _, b in jump[-RATE:])-min(b for _, b in jump[-RATE:]) < .5
    assert w.body.state == 'standing'


@pytest.mark.parametrize('temperature, age, limit', [(30, 40, 120), (52, 0, 55), (30, 80, 110), (30, 100, 110), (30, 500, 110)])
def test_fast_follow_requires_a_cool_arm_and_recent_frame(temperature, age, limit):
    w = World(yaw_range=80, pan_range=0).standing()
    w.settings.update(dict(speed=120))
    w.motors.temperature = temperature
    w.person = 0
    w.run(4)
    speeds = []
    for _ in range(RATE):
        w.now += 1/RATE
        w.body.phone(dict(t='face', seen=True, yaw=75, pitch=40, age=age))
        w.body.tick()
        speeds.append(abs(w.body.yaw.vel))
        assert abs(w.body.pitch.vel) <= 60
    assert max(speeds) == pytest.approx(limit)
    assert w.body.state == 'standing'


def test_fast_follow_does_not_increase_overshoot_with_slow_camera():
    w = World(speed=120, yaw_range=80, pan_range=0).standing()
    late_camera(w, 2, lambda t: 0, delay=.1)
    jump = late_camera(w, 4, lambda t: 65, delay=.1)
    assert max(head for _, head in jump) < 68
    assert w.body.state == 'standing'


def test_never_passes_the_range_or_speed():
    w = World(yaw_range=45, pan_range=0, speed=45).standing()
    w.person = 170
    begin = len(w.trace)
    w.run(5)
    path = w.trace[begin-1:]
    assert max(path) < 46
    assert max(abs(a-b) for a, b in zip(path, path[1:]))*RATE < 60
    w.settings.yaw_range = 999
    w.run(5)
    assert max(w.trace) <= HARD_YAW+.1


def test_pauses_then_lies_down_when_phone_is_lost():
    w = World().standing()
    w.person = 40
    w.run(.4)
    w.phone = False
    w.run(.7)
    held = w.trace[-1]
    w.run(2)
    assert abs(w.trace[-1]-held) < 1.5 and w.body.state == 'standing'
    w.run(16)
    assert w.body.state == 'resting' and not w.motors.on


def test_resumes_after_a_short_disconnect():
    w = World().standing()
    w.person, w.phone = 25, False
    w.run(3)
    w.phone = True
    w.run(3)
    assert abs(w.trace[-1]-25) < 3


def test_stuck_motor_lies_down_and_runaway_cuts_power():
    w = World().standing()
    w.motors.stuck.add('wrist_roll')
    w.person = 40
    w.run(1.5)
    assert w.body.state == 'lowering' and 'wrist_roll' in w.body.note
    w = World().standing()
    w.motors.away.add('wrist_roll')
    w.person = 40
    w.run(1.5)
    assert w.body.state == 'fault' and not w.motors.on


def test_heat_shows_then_lies_down_and_waits_to_cool():
    w = World().standing()
    w.motors.temperature = 52
    w.run(5)
    assert w.body.state == 'standing' and w.body.hot and w.body.snapshot()['hot']
    w.motors.temperature = 60
    w.run(6)
    assert w.body.state == 'lowering'
    w.run(14)
    assert w.body.state == 'resting' and not w.motors.on
    with pytest.raises(ValueError):
        w.body.stand()
    w.motors.temperature = 40
    w.run(4)
    assert not w.body.hot
    w.body.stand()


def test_stop_wins_over_gestures():
    w = World().standing()
    w.body.lie()
    w.body.play('nod')
    w.run(10)
    assert w.body.state == 'resting'


def test_turns_upright_only_above_the_arm_and_returns():
    w = World().standing()
    w.person, w.height = 0, -200
    w.run(3)
    low, high = w.motors.limits('gripper')
    w.body.upright(6)
    for _ in range(6*RATE):
        w.run(1/RATE)
        if w.motors.pos['gripper'] > low+15:
            assert w.motors.pos['elbow_flex'] < 75-85*.12
    assert abs(w.motors.pos['gripper']-high) < 2 and w.gaze()[1] > -11
    w.run(5)
    assert abs(w.motors.pos['gripper']-low) < 2
    w.body.upright(30)
    w.run(5)
    w.body.lie()
    w.run(14)
    assert w.body.state == 'resting' and abs(w.motors.pos['gripper']-low) < 2


def test_wrong_direction_is_found_with_phone_sensors():
    w = World()
    w.settings.signs_checked = False
    w.settings.yaw_sign = 1
    w.run(.2)
    w.body.stand()
    last = w.motors.pos['wrist_roll']
    for _ in range(12*RATE):
        w.run(1/RATE)
        here = w.motors.pos['wrist_roll']
        w.body.phone(dict(t='imu', turn=-(here-last)*RATE, pitch=w.gaze()[1]))
        last = here
    assert w.body.state == 'standing'
    assert (w.settings.yaw_sign, w.settings.pitch_sign, w.settings.signs_checked) == (-1, 1, True)


def test_gestures_return_to_the_face():
    w = World().standing()
    w.person = 20
    w.run(3)
    for name in ('nod', 'shake', 'tilt'):
        w.body.play(name)
        w.run(3)
        assert abs(w.trace[-1]-20) < 3 and w.body.gesture is None


def test_settings_reject_nonsense():
    s = Settings()
    s.update(dict(speed=500, yaw_range=1))
    assert s.speed == 120 and s.yaw_range == 10
    for bad in (dict(speed='빠르게'), dict(nope=1), dict(stt='x'), dict(follow=1), dict(yaw_sign=5)):
        with pytest.raises(ValueError):
            s.update(bad)


def test_stretches_up_to_a_tall_person_and_comes_back_down():
    w = World().standing()
    w.person, w.height = 0, 260
    w.run(8)
    assert w.motors.pos['elbow_flex'] < -5 and abs(w.gaze()[1]-w.above()) < 3
    w.height = -80
    w.run(8)
    assert w.motors.pos['elbow_flex'] > 70 and -21 < w.gaze()[1] < 0


@pytest.mark.parametrize('limit, shoulder, elbow', [(100, -60, -10), (125, -30, -48)])
def test_height_limit_preserves_the_original_pose_and_extends_above_it(limit, shoulder, elbow):
    w = World().standing()
    w.settings.update(dict(rise=limit))
    w.person, w.height = 0, 600
    speeds = dict(shoulder_lift=0, elbow_flex=0)
    for _ in range(12*RATE):
        previous = w.motors.goal.copy()
        w.run(1/RATE)
        for joint, last in speeds.items():
            speeds[joint] = (w.motors.goal[joint]-previous[joint])*RATE
            assert abs(speeds[joint]) <= 19
            if .96 < w.body.rise.pos < 1.04:
                assert abs(speeds[joint]-last)*RATE <= 45
    assert w.motors.pos['shoulder_lift'] == pytest.approx(shoulder, abs=1)
    assert w.motors.pos['elbow_flex'] == pytest.approx(elbow, abs=1)
    assert w.gaze()[1] == pytest.approx(w.above(), abs=3)
    w.settings.update(dict(rise=100))
    w.run(5)
    assert w.motors.pos['shoulder_lift'] == pytest.approx(-60, abs=1)


def test_tall_extension_retracts_when_warm_and_lowers_on_disconnect():
    w = World(rise=125, lie_speed=35).standing()
    w.person, w.height = 0, 600
    w.run(12)
    assert w.body.snapshot()['rise'] == 125
    w.motors.temperature = 50
    w.run(8)
    assert w.body.hot and w.body.snapshot()['rise'] == 100
    w.motors.temperature = 30
    w.run(10)
    assert w.body.snapshot()['rise'] == 125
    w.phone = False
    w.run(22)
    assert w.body.state == 'resting' and not w.motors.on


def test_the_trunk_turns_when_the_neck_is_not_enough():
    w = World(yaw_range=60, pan_range=45).standing()
    w.person = 90
    w.run(8)
    assert abs(w.gaze()[0]-90) < 3
    assert w.settings.yaw_sign*w.motors.pos['shoulder_pan'] > 40
    w.person = 0
    w.run(8)
    assert abs(w.gaze()[0]) < 3


@pytest.mark.parametrize('height_limit', [100, 125])
def test_lies_down_from_the_tallest_pose(height_limit):
    w = World(rise=height_limit).standing()
    w.person, w.height = 60, 600
    w.run(12)
    assert w.body.snapshot()['rise'] == height_limit
    w.body.lie()
    w.run(16)
    assert w.body.state == 'resting' and not w.motors.on
    assert abs(w.motors.pos['shoulder_lift']+107) < 1 and abs(w.gaze()[0]) < 1


def test_one_wrong_temperature_is_ignored():
    w = World().standing()
    w.run(3)
    w.motors.temperature = 66
    w.run(1)
    w.motors.temperature = 34
    w.run(3)
    assert w.body.state == 'standing' and w.body.note == ''


def test_follows_almost_straight_up():
    w = World(pitch_range=70).standing()
    w.person, w.height = 0, 1500
    w.run(10)
    assert abs(w.gaze()[1]-w.above()) < 3 and w.gaze()[1] > 60


def test_finding_a_face_while_searching_does_not_jump():
    w = World().standing()
    w.person = 0
    w.run(2)
    w.person = None
    w.run(4.6)
    w.person = 20
    begin = len(w.trace)
    w.run(3)
    path = w.trace[begin-1:]
    assert max(abs(a-b) for a, b in zip(path, path[1:]))*30 < 95 and abs(path[-1]-20) < 3


def test_searches_around_the_last_place_then_everywhere():
    w = World(yaw_range=60, pan_range=45, speed=45).standing()
    w.person = 20
    w.run(3)
    w.person, begin = None, len(w.trace)
    w.run(1.5)
    assert abs(w.trace[-1]-20) < 4
    w.run(16)
    near = w.trace[begin:]
    assert max(near) > 80 and min(near) < -40
    w.run(40)
    path = w.trace[begin:]
    assert max(path) > 98 and min(path) < -98 and max(map(abs, path)) < 107
    assert max(abs(a-b) for a, b in zip(path, path[1:]))*RATE < 60
    assert w.body.state == 'standing'


def test_search_starts_on_the_side_the_person_left():
    for way in (1, -1):
        w = World(speed=60).standing()
        w.person = 0
        w.run(2)
        for _ in range(RATE):
            w.person += way
            w.run(1/RATE)
        w.person, begin = None, len(w.trace)
        w.run(5)
        assert way*w.trace[-1] > 40


def test_search_finds_someone_far_to_the_side():
    w = World(yaw_range=60, pan_range=45).standing(alone=True)
    where = -85
    for _ in range(40*RATE):
        w.person = where if abs(w.gaze()[0]-where) < 28 else None
        w.run(1/RATE)
    assert abs(w.gaze()[0]-where) < 4 and w.body.rounds == 0


def test_search_gives_up_rests_and_starts_again_when_called():
    w = World().standing()
    w.run(600)
    begin = len(w.trace)
    w.run(60)
    assert max(map(abs, w.trace[begin:])) < 4
    w.body.seek()
    w.run(8)
    assert max(map(abs, w.trace[begin:])) > 50


def test_a_glimpse_is_not_a_face():
    w = World().standing(alone=True)
    for n in range(20):
        w.person = 60 if n % 2 else -50
        w.run(1/RATE)
        w.person = None
        w.run(.6)
        assert not w.body.snapshot()['face']
    assert 'found' not in w.body.events and 'cheer' not in w.body.events


def test_greets_when_it_finds_someone_and_more_after_a_long_time():
    w = World().standing()
    for away, name in ((8, 'found'), (60, 'cheer')):
        w.person = 0
        w.run(12)
        w.person = None
        w.run(away)
        w.body.events.clear()
        w.person = w.gaze()[0]
        w.run(.3)
        assert w.body.gesture[0] == name and list(w.body.events) == [name]
        begin = len(w.trace)
        w.run(4)
        path = w.trace[begin:]
        assert w.body.gesture is None and abs(w.gaze()[0]-w.person) < 3 and w.body.state == 'standing'
        assert max(abs(a-b) for a, b in zip(path, path[1:]))*RATE < 90
    w.person = None
    w.run(4)
    w.person = 0
    w.body.events.clear()
    w.run(2)
    assert not {'found', 'cheer'} & set(w.body.events)


def test_moves_its_head_while_searching():
    w = World().standing()
    w.run(20)
    assert {'seek', 'peek', 'scan', 'puzzled'} <= set(w.body.events)


def test_does_not_search_when_it_should_hold_still():
    for hold in ('follow', 'asleep', 'reading'):
        w = World().standing()
        w.person = 0
        w.run(3)
        w.person = None
        if hold == 'follow':
            w.settings.follow = False
        elif hold == 'asleep':
            w.body.sleep(True)
        else:
            w.body.upright(60)
        begin = len(w.trace)
        w.run(20)
        assert max(map(abs, w.trace[begin:])) < 4, hold


def test_looks_where_told_then_follows_again():
    w = World(yaw_range=60, pan_range=45, speed=45).standing()
    w.person = 10
    w.run(3)
    assert not w.body.aim([('left', 40)], 5)
    w.run(3)
    assert abs(w.gaze()[0]-50) < 5 and w.body.snapshot()['aimed']
    w.run(6)
    assert abs(w.gaze()[0]-10) < 4 and not w.body.snapshot()['aimed']


def test_told_moves_run_in_order_and_stay_inside_limits():
    w = World(yaw_range=40, pan_range=30, pitch_range=50, speed=45).standing()
    begin = len(w.trace)
    assert w.body.aim([('left', 30), ('right', 60), ('up', 90)], 8)
    w.run(12)
    path = w.trace[begin:]
    assert max(path) > 26 and min(path) < -26 and path.index(max(path)) < path.index(min(path))
    assert 46 < max(w.body.pitch.pos, w.gaze()[1]) < 52
    w.body.aim([('right', 140)], 3)
    w.run(5)
    assert min(w.trace) > -72


def test_stays_until_released_and_needs_standing():
    w = World().standing()
    w.person = 0
    w.body.aim([('right', 30)], float('inf'))
    w.run(40)
    assert abs(w.gaze()[0]+30) < 4
    w.body.release()
    w.run(4)
    assert abs(w.gaze()[0]) < 4
    w.body.lie()
    w.run(14)
    with pytest.raises(ValueError):
        w.body.aim([('left', 30)], 5)


def test_higher_posture_limits_shorten_both_moves():
    def durations(stand, lie):
        w = World()
        w.settings.update(dict(stand_speed=stand, lie_speed=lie))
        w.run(.2)
        began = w.now
        w.body.stand()
        while w.body.state == 'rising' and w.now-began < 5:
            w.run(1/RATE)
        assert w.body.state == 'standing'
        stood = w.now
        w.body.lie()
        while w.body.state == 'lowering' and w.now-stood < 5:
            w.run(1/RATE)
        assert w.body.state == 'resting' and not w.motors.on and not w.body.note
        return stood-began, w.now-stood

    up, down = durations(40, 30)
    faster_up, faster_down = durations(45, 35)
    assert faster_up < up and faster_down < down


def test_first_rise_does_not_use_the_extra_speed():
    w = World(stand_speed=45)
    w.settings.signs_checked = False
    w.run(.2)
    w.body.stand()
    assert w.body.path[3] == pytest.approx((96.2-75)*1.5/40)


@pytest.mark.parametrize('reason, hot', [('', False), ('disconnect', False), ('', True)])
def test_faster_lowering_keeps_alignment_and_protective_speeds(reason, hot):
    w = World(lie_speed=35).standing()
    w.body.upright(30)
    w.run(5)
    w.body.hot = hot
    w.body.lie(reason)
    assert w.body.path[3] >= 90 / 45 * 1.5 - .05
    assert w.body.down == (30 if reason or hot else 35)
    w.run(8)
    assert w.body.state == 'resting' and not w.motors.on


@pytest.mark.parametrize('stand, lie, up, down', [(8, 8, (3, 5), (5, 9)), (20, 12, (1.2, 2.6), (3, 6.5)), (40, 30, (.5, 1.6), (1.5, 4)), (45, 35, (.5, 1.6), (1.5, 4))])
def test_standing_and_lying_have_their_own_speeds(stand, lie, up, down):
    w = World(stand_speed=stand, lie_speed=lie)
    w.run(.2)

    def until(state):
        t, last, fastest = 0, dict(w.motors.pos), 0
        while w.body.state != state and t < 15:
            w.run(1/RATE)
            t += 1/RATE
            fastest = max(fastest, max(abs(w.motors.pos[n]-last[n]) for n in last)*RATE)
            last = dict(w.motors.pos)
        assert w.body.state == state and not w.body.note
        return t, fastest
    w.body.stand()
    took, fastest = until('standing')
    assert up[0] < took < up[1] and fastest < 60
    w.body.lie()
    took, fastest = until('resting')
    assert down[0] < took < down[1] and fastest < 60
