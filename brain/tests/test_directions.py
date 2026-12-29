import pytest

from maju.body import RATE
from test_body import World


def rise(w):
    w.run(.2)
    w.body.stand()
    for _ in range(6*RATE):
        w.run(1/RATE)
        if w.body.state == 'standing':
            break
    assert w.body.state == 'standing' and abs(w.gaze()[0]) < 1


def rest(w, seconds=0):
    w.person = None
    w.body.lie()
    w.run(12)
    assert w.body.state == 'resting'
    w.now += seconds


def first_target(w):
    for _ in range(4*RATE):
        w.run(1/RATE)
        if w.body.spots:
            return w.body.spots[0]
    pytest.fail('no search')


@pytest.mark.parametrize('yaw', [-42, 42])
def test_rise_centers_then_looks_at_last_confirmed_seat(yaw):
    w = World().standing()
    w.person, w.height = yaw, 210
    w.run(7)
    height = w.above()
    rest(w)
    rise(w)
    assert first_target(w) == pytest.approx((yaw, height), abs=3)
    w.run(1.3)
    assert w.gaze()[0] == pytest.approx(yaw, abs=4)


def test_first_use_waits_at_center_and_alternates_without_evidence():
    w = World()
    rise(w)
    w.run(.8)
    assert abs(w.gaze()[0]) < 1
    yaw, _ = first_target(w)
    rest(w)
    rise(w)
    assert first_target(w)[0] == -yaw and yaw != 0


def test_after_long_break_prefers_frequent_seat_then_adapts_to_new_seat():
    w = World().standing()
    w.person = -40
    w.run(35)
    w.person = 28
    w.run(3)
    rest(w, 3600)
    rise(w)
    assert first_target(w)[0] == pytest.approx(-40, abs=3)
    w.person = 28
    w.run(60)
    rest(w, 3600)
    rise(w)
    assert first_target(w)[0] == pytest.approx(28, abs=3)


def test_live_face_beats_memory_and_smaller_limits_apply_to_recall():
    w = World().standing()
    w.person = -65
    w.run(4)
    rest(w)
    w.settings.yaw_range, w.settings.pan_range = 20, 5
    rise(w)
    assert first_target(w)[0] == -25
    w.person = 15
    w.run(.8)
    assert not w.body.spots and abs(w.gaze()[0]-15) < 3
    rest(w)
    w.person = -12
    rise(w)
    w.run(1)
    assert not w.body.spots and abs(w.gaze()[0]+12) < 3


@pytest.mark.parametrize('mode', ['memory', 'follow', 'asleep', 'held', 'aim', 'manual', 'brief', 'stale', 'multiple'])
def test_only_learns_from_reliable_free_tracking(mode):
    w = World().standing(alone=True)
    b = w.body
    if mode in ('memory', 'follow'):
        setattr(w.settings, mode, False)
    elif mode == 'asleep':
        b.sleep(True)
    elif mode == 'held':
        b.space.guard = True
        b._hold('near')
    elif mode == 'aim':
        b.aim([('right', 30)], 5)
    elif mode == 'manual':
        rest(w)
        b.space_action('manual')
    w.phone = False
    for _ in range(8 if mode == 'brief' else 65):
        b.phone(dict(t='face', seen=True, yaw=15, pitch=5, age=650 if mode == 'stale' else 0,
                     count=2 if mode == 'multiple' else 1))
        w.run(1/RATE)
    assert b.directions.preferred(w.now) is None


def test_search_success_breaks_tie_and_old_observations_expire():
    w = World()
    d = w.body.directions
    for i in range(12):
        d.observe(w.now, (-30 if i%2 == 0 else 30, 12), 0)
        w.now += 6
    for _ in range(3):
        d.result((-30, 12), True)
        d.result((30, 12), False)
    assert d.preferred(w.now+3600)[:2] == pytest.approx((-30, 12))
    assert d.preferred(w.now+31*86400) is None


def test_short_rest_does_not_count_as_a_long_absence():
    w = World().standing()
    w.person = -32
    w.run(4)
    rest(w)
    rise(w)
    first_target(w)
    w.person = -32
    w.run(.25)
    assert 'cheer' not in w.body.events


def test_relearns_only_after_sustained_sighting_at_the_new_position():
    w = World().standing()
    w.person = -32
    w.run(4)
    w.person = 42
    w.run(.3)
    assert w.body.directions.preferred(w.now)[0] == pytest.approx(-32, abs=3)


def test_remembered_direction_is_not_used_when_memory_is_disabled():
    w = World().standing()
    w.person = 62
    w.run(5)
    rest(w)
    w.settings.memory = False
    rise(w)
    assert abs(first_target(w)[0]) == 35


def test_disabling_memory_cancels_a_pending_recall():
    w = World().standing()
    w.person = -62
    w.run(5)
    rest(w)
    rise(w)
    assert first_target(w)[0] == pytest.approx(-62, abs=2)
    w.settings.memory = False
    w.run(.2)
    assert not any(abs(yaw+62) < 2 for yaw, _ in w.body.spots)
    assert w.body.directions.preferred(w.now) is not None


def test_clearing_directions_does_not_restart_a_finished_search():
    w = World().standing()
    w.run(600)
    w.body.forget_directions()
    begin = len(w.trace)
    w.run(10)
    assert max(map(abs, w.trace[begin:])) < 4


def test_habitual_seat_is_checked_after_recent_position_is_empty():
    w = World().standing()
    w.person = -42
    w.run(35)
    w.person = 40
    w.run(7)
    rest(w)
    rise(w)
    assert first_target(w)[0] == pytest.approx(40, abs=2)
    w.run(2.3)
    assert w.body.spots[0][0] == pytest.approx(-42, abs=3)


def test_reacquisition_and_miss_are_each_counted_once():
    w = World().standing()
    w.person = -45
    w.run(6)
    rest(w)
    rise(w)
    first_target(w)
    w.run(1)
    w.person = -45
    w.run(6)
    seat = w.body.directions.seats[-3, 0]
    assert seat.hits == seat.attempts == pytest.approx(1, abs=.04)
    hits = seat.hits
    rest(w)
    rise(w)
    first_target(w)
    w.run(2)
    assert (seat.hits, seat.attempts) == (hits, hits+1)


def test_old_profile_is_not_saved_again_after_a_miss():
    w = World()
    d = w.body.directions
    d.observe(w.now, (-45, 2), 0)
    w.now += 31*86400
    d.result((-45, 2), False)
    assert d.snapshot(w.now, 123456789) is None


def test_a_face_seen_only_while_rising_does_not_send_the_head_sideways():
    w = World()
    w.person = 35
    rise(w)
    w.person = None
    w.run(.8)
    assert abs(w.gaze()[0]) < 1
    assert not w.body.directions.last


def test_slow_turn_does_not_teach_a_seat_in_transit():
    w = World(speed=10).standing()
    w.person = 40
    w.run(1.3)
    assert w.gaze()[0] < 15
    assert w.body.directions.preferred(w.now)[0] == pytest.approx(0, abs=2)
    w.run(8)
    assert w.body.directions.preferred(w.now)[0] == pytest.approx(40, abs=2)


def test_one_frame_within_the_tracker_gate_does_not_replace_a_seat():
    w = World().standing()
    w.person = -32
    w.run(6)
    w.person = -12
    w.run(1/RATE)
    assert w.body.directions.preferred(w.now)[0] == pytest.approx(-32, abs=2)


def test_slow_search_reaches_both_remembered_targets():
    w = World(speed=10, yaw_range=80)
    for i in range(8):
        w.body.directions.observe(w.now-60+6*i, (-75, 0), 0)
    w.body.directions.observe(w.now, (80, 0), 0)
    rise(w)
    first_target(w)
    start = len(w.trace)
    w.run(26)
    assert max(w.trace[start:]) > 75 and min(w.trace[start:]) < -70


def test_direction_switch_pauses_learning_and_recall_without_disabling_notes():
    w = World().standing()
    w.person = -48
    w.run(12)
    rest(w)
    rise(w)
    assert first_target(w)[0] == pytest.approx(-48, abs=2)
    w.settings.update(dict(learn_directions=False))
    w.run(.3)
    assert not w.body.recalling and w.settings.memory
    last = w.body.directions.snapshot(w.now, w.now)
    w.person = 40
    w.run(12)
    assert w.body.directions.snapshot(w.now, w.now) == last
    assert abs(w.gaze()[0]-40) < 3
    rest(w)
    rise(w)
    assert abs(first_target(w)[0]) == 35
    assert w.body.directions.last


def test_interrupted_face_does_not_complete_the_previous_learning_window():
    w = World().standing()
    w.body.forget_directions()
    w.person = 0
    w.run(.45)
    w.person = None
    w.run(.1)
    w.person = 0
    w.run(.35)
    assert not w.body.directions.last
    w.run(.4)
    assert w.body.directions.last


def test_direction_summary_reports_coarse_robot_sides_without_raw_coordinates():
    w = World()
    b = w.body
    for i in range(8):
        b.directions.observe(w.now-600+6*i, (-51, 13), 0)
    b.directions.observe(w.now, (35, 5), 0)
    assert b.direction_summary() == dict(recent='left', frequent='right')
    w.now += 301
    assert b.direction_summary() == dict(recent=None, frequent='right')
    w.settings.memory = False
    assert b.direction_summary() is None


def test_invalid_face_packets_never_enter_tracking_or_memory():
    w = World().standing()
    b = w.body
    before = b.look, b.seen_at, b.directions.last, b.phone_at
    w.now += .1
    for bad in [dict(yaw=float('nan')), dict(age=-5), dict(pitch=float('inf')), dict(yaw=True), dict(pitch='bad')]:
        b.phone(dict(t='face', seen=True, yaw=0, pitch=0, age=1) | bad)
        assert (b.look, b.seen_at, b.directions.last, b.phone_at) == before


def test_socket_loss_holds_before_search_and_preserves_lowering_deadline():
    w = World().standing()
    w.person = -40
    w.run(7)
    w.phone = False
    w.body.phone_lost()
    target = w.motors.goal.copy()
    w.run(.3)
    assert w.motors.goal == target and not w.body.spots
    assert not w.body.snapshot()['face']
    w.run(9)
    assert w.body.state == 'standing'
    w.run(1)
    assert w.body.state == 'lowering'
    w.run(14)
    assert not w.motors.on
