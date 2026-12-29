"""몸. 30 Hz로 목표를 따라가고 모든 안전 제한을 건다. 방향은 로봇이 볼 때 왼쪽과 위가 +다.

좌우는 고개(5번)가 먼저 돌고 몸통(1번)이 뒤따른다. 위아래는 고개(4번)가 먼저 들고 팔(2, 3번)이 키를 맞춘다.
"""
from collections import deque
import math
import random
import threading
import time

from .directions import Directions, RECENT
from .i18n import tr
from .settings import RANGES
from .space import AXES, MIN_CLEAR, Space, blocked, geometry, number, scene

RATE = 30
LOW, TALL, EXTENDED = (-90., 75.), (-60., -10.), (-30., -48.)
MAX_RISE = RANGES['rise'][1]/100
CHECK_SPEED, PROTECTIVE_DOWN, ALIGN_SPEED = 40, 30, 45
STAND = dict(shoulder_pan=0., shoulder_lift=-90., elbow_flex=75., wrist_flex=-75., wrist_roll=0.)
REST = dict(shoulder_pan=0., shoulder_lift=-107., elbow_flex=95.5, wrist_flex=-65., wrist_roll=0.)
HARD_PAN, HARD_YAW, HARD_UP, HARD_DOWN, HARD_TILT = 90, 80, 75, 20, 10
LAG, LAG_TICKS = 14, 6
PAUSE_AFTER, LIE_AFTER, FACE_FRESH = .5, 10, .4
NORMAL_FOLLOW_LIMIT = 110
# 폰이 촬영 시각을 모르면 80 ms를 보내므로 이때도 기존 상한을 쓴다.
FAST_FRAME_AGE = .075
# 서보 사용 온도는 60°C까지고 70°C에서 갑자기 힘이 끊긴다. 케이스인 PLA가 물러지기 전에 눕힌다.
WARM, HOT, COOL = 48, 55, 42
UPRIGHT_RISE = .2
# 얼굴을 놓치고 SEEK_AFTER초 뒤부터 살핀다. 한 바퀴마다 이만큼 쉬고, 다 쓰면 부르거나 얼굴이 보일 때까지 멈춘다.
SEEK_AFTER, SEEK_STEP, SEEK_STAY = 2, 35, .6
SEEK_RESTS = (3, 6, 12, 25, 45, 60, 60, 60, 60, 60)
# 이만큼 오래 못 봤으면 더 크게 반긴다. 잠깐 사이에 또 찾았을 때는 반기지 않는다.
MISSED, GREET_GAP = 25, 10
WAYS = dict(left=(1, 0), right=(-1, 0), up=(0, 1), down=(0, -1), center=(0, 0))
MOVING = ('rising', 'checking', 'standing', 'lowering')
# (초, 좌우, 위아래, 갸웃)
GESTURES = dict(
    nod=[(.25, 0, -9, 0), (.5, 0, 3, 0), (.75, 0, -7, 0), (1.05, 0, 0, 0)],
    shake=[(.3, 11, 0, 0), (.7, -11, 0, 0), (1.05, 8, 0, 0), (1.4, 0, 0, 0)],
    tilt=[(.4, 0, 2, 10), (1.6, 0, 2, 10), (2.0, 0, 0, 0)],
    look_around=[(1.6, 24, 4, 0), (2.4, 24, 4, 0), (5.2, -24, 4, 0), (6.0, -24, 4, 0), (7.6, 0, 14, 0), (8.4, 0, 14, 0), (9.6, 0, 0, 0)],
    peek=[(.35, 0, 6, 8), (.8, 0, 6, 8), (1.15, 0, 0, 0)],
    scan=[(.3, 6, -3, 0), (.75, -6, -3, 0), (1.1, 0, 0, 0)],
    found=[(.2, 0, 8, 0), (.4, 0, -3, 0), (.65, 0, 5, 8), (1.0, 0, 5, 8), (1.4, 0, 0, 0)],
    cheer=[(.2, 0, 9, 0), (.4, 0, -4, 0), (.6, 0, 8, 0), (.8, 0, -3, 0), (1.2, 7, 4, 8), (1.7, -7, 4, 0), (2.2, 6, 3, 8), (2.8, 0, 0, 0)],
    startle=[(.15, 0, 9, 0), (.5, 0, 7, 0), (1.0, 0, 0, 0)],
    pant=[(.5, 0, -10, 0), (.9, 0, -5, 0), (1.3, 0, -11, 0), (1.7, 0, -5, 0), (2.1, 0, -11, 0), (2.9, 0, 0, 0)],
    hop=[(.2, 0, -5, 0), (.4, 0, 6, 0), (.6, 0, -4, 0), (.8, 0, 5, 0), (1.1, 0, 0, 0)],
    sway=[(.6, 7, 0, 5), (1.4, -7, 0, 0), (2.2, 7, 0, 5), (3.0, -7, 0, 0), (3.6, 0, 0, 0)],
    droop=[(1.0, 0, -12, 0), (2.5, 0, -12, 0), (3.3, 0, 0, 0)])
LOOKING = ('look_around', 'peek', 'scan', 'tilt')


def clamp(value, limit, low=None):
    return min(max(value, -limit if low is None else -low), limit)


def pose(yaw, pitch, pan, height, yaw_sign, pitch_sign, sag=0.):
    height = min(max(height, 0), MAX_RISE)
    extra = max(height-1, 0)/(MAX_RISE-1)
    lift, elbow = (a+(b-a)*height + (c-a-(b-a)*MAX_RISE)*extra**2
                   for a, b, c in zip(LOW, TALL, EXTENDED))
    return dict(shoulder_pan=yaw_sign*clamp(pan, HARD_PAN), shoulder_lift=lift, elbow_flex=elbow,
                wrist_roll=yaw_sign*clamp(yaw-pan, HARD_YAW),
                wrist_flex=-90-lift-elbow-sag+pitch_sign*clamp(pitch, HARD_UP, HARD_DOWN))


class Axis:
    """속도와 가속도를 제한해 목표로 다가간다."""

    def __init__(self, accel=160, gain=3.2, dead=2.5):
        self.pos = self.vel = 0.
        self.accel, self.gain, self.dead, self.moving = accel, gain, dead, False

    def step(self, target, speed, dt, lead=0.):
        """lead는 목표가 움직이는 속도다. 함께 움직여야 뒤처지지 않는다."""
        error = target-self.pos
        self.moving = abs(error) > self.dead*(.16 if self.moving else 1) or abs(lead) > 0
        # 멈출 거리가 남도록 줄이면서 간다. 안 그러면 지나쳤다가 돌아온다.
        near = min(abs(error)*self.gain, math.sqrt(1.4*self.accel*abs(error)))
        want = clamp(math.copysign(near, error)+lead, speed) if self.moving else 0
        self.vel += clamp(want-self.vel, self.accel*dt)
        self.pos += self.vel*dt
        return self.pos

    def halt(self):
        self.vel, self.moving = 0., False


class Body:
    def __init__(self, motors, settings, clock=time.monotonic):
        self.motors, self.settings, self.clock = motors, settings, clock
        self.lock = threading.RLock()
        self.space = Space(settings)
        self.directions = Directions()
        self.search_side = random.choice((-1, 1))
        self.stood_at = None
        self.learning = self.found_spot = None
        self.state, self.note = 'resting' if motors else 'absent', ''
        self._center()
        self.goal, self.path, self.gesture = {}, None, None
        self.look, self.drift, self.look_at = (0., 0.), (0., 0.), -1e9
        self.temps = deque(maxlen=3)
        self.seen_at = self.phone_at = -1e9
        self.disconnected = True
        self.history = deque(maxlen=RATE*2)
        self.imu = deque(maxlen=200)
        self.actual, self.previous = {}, {}
        self.late = self.fails = 0
        self.lost = False
        self.away = {}
        self.health, self.health_at = None, -1e9
        self.check = None
        self.asleep = False
        self.hot = False
        self.over = 0
        self.portrait_until, self.down = 0., 12
        self.panted = -1e9
        self.alive = True
        # 얼굴 화면도 함께 움직이게 서버가 꺼내 간다.
        self.events, self.maybe, self.greeted = deque(maxlen=8), deque(maxlen=12), -1e9

    def _center(self):
        self.yaw, self.pitch = Axis(accel=520, gain=8), Axis(accel=320, gain=6)
        self.pan, self.pan_goal = Axis(accel=50, gain=1.6, dead=2), 0.
        self.rise = Axis(accel=.5, gain=2, dead=.02)
        self.turn = Axis(accel=140, gain=3, dead=.5)
        self.sag = 0.
        self.next = None
        self.aims, self.aim_at, self.aim_hold, self.aim_until = deque(), 0., 0., None
        self._calm()

    # 밖에서 부르는 것

    def detach(self):
        """모터를 놓는다. 누워 있거나 멈췄을 때만 된다."""
        with self.lock:
            if self.state in MOVING or self.state == 'arming' or self.motors and self.space.phase and not self.lost:
                raise ValueError(tr('먼저 팔을 눕혀 주세요'))
            if self.motors:
                try:
                    # 끊긴 사이에도 힘을 주고 서 있을 수 있다. 여기서 힘을 끄면 팔이 떨어진다.
                    self.motors.close(relax=not self.lost)
                except (ConnectionError, OSError, RuntimeError):
                    # 이미 선이 빠졌으면 힘을 끄라는 말도 닿지 않는다.
                    pass
            self.motors, self.health, self.state, self.lost = None, None, 'absent', False

    def attach(self, motors, held=None):
        """held는 힘이 켜진 채 다시 연결된 팔의 지금 자세. 그 자리에서 천천히 눕힌다."""
        with self.lock:
            self.motors, self.state, self.note, self.fails, self.lost = motors, 'resting', '', 0, False
            self.goal, self.actual, self.previous = {}, {}, {}
            self.temps.clear()
            self.health_at = -1e9
            if held:
                self.goal, self.late, self.away, self.state = dict(held), 0, {}, 'standing'
                self.lie(tr('다시 연결돼서 팔을 눕혔어요'))

    def stand(self):
        with self.lock:
            if self.space.phase:
                raise ValueError(tr('먼저 스캔을 끝내세요.'))
            if self.motors is None:
                raise ValueError(self.note or tr('팔이 연결되지 않았어요'))
            if self.state not in ('resting', 'lowering'):
                return
            if self.hot:
                raise ValueError(tr('모터가 뜨거워요. 식으면 다시 설 수 있어요'))
            if self.disconnected or self.clock()-self.phone_at > PAUSE_AFTER:
                raise ValueError(tr('폰 앱이 연결돼 있어야 설 수 있어요'))
            target = STAND | dict(gripper=self.motors.limits('gripper')[0])
            if self.space.guard:
                if self.space.held or not self.space.ready(self.clock()) or self.state == 'lowering':
                    raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
                start = self.motors.read()
                if self.space.blocked(start, target) or self.space.blocked(STAND, REST):
                    raise ValueError(tr('일어나는 경로에 금지 영역이 있어요.'))
                self.space.pending = ''
                self.state, self.arm_start, self.arm_at = 'arming', start, self.clock()
                self.preparing, self.prepared_at = self.motors.prepare_each(), None
                self._arm_tick(self.arm_at, start)
                return
            if self.state == 'resting':
                self.goal = dict(self.motors.enable())
            self._rise(target)

    def _rise(self, target):
        self.note, self.late, self.away = '', 0, {}
        self._center()
        self.look, self.gesture, self.asleep = (0., 0.), None, False
        self.drift, self.look_at = (0., 0.), -1e9
        self.maybe.clear()
        self.learning = self.found_spot = None
        speed = self.settings.stand_speed
        if not self.settings.signs_checked or self.state == 'lowering':
            speed = min(speed, CHECK_SPEED)
        self._travel(target, 'rising', speed)

    def _arm_tick(self, now, actual):
        s = self.space
        target = STAND | dict(gripper=self.motors.limits('gripper')[0])
        if (self.hot or s.pending or not s.ready(now) or self.disconnected or now-self.phone_at > PAUSE_AFTER or now-self.arm_at > 5
                or any(abs(v-self.arm_start[k]) > 3 for k,v in actual.items()) or s.blocked(actual, target)):
            self.state, self.note = 'resting', tr('공간과 안전에서 감지 상태를 확인하세요.')
            return
        try:
            if self._prepared(s.at):
                self.goal = self.motors.engage()
                self._rise(target)
        except (RuntimeError, OSError):
            self._motor_fault()

    def _prepared(self, sample_at):
        if self.prepared_at is not None and sample_at <= self.prepared_at:
            return False
        if next(self.preparing, None) is None:
            return True
        self.prepared_at = self.clock()
        return False

    def lie(self, note=''):
        with self.lock:
            self.space.finish_scan('cancel')
            if self.state == 'arming':
                self.state = 'resting'
                return
            if self.state in ('rising', 'checking', 'standing'):
                self.space.held = ''
                self.note, self.gesture = note, None
                # 스스로 눕는 것은 문제가 생겼을 때라 너무 느리지 않게 한다.
                self.down = max(self.settings.lie_speed, 12) if note else self.settings.lie_speed
                if note or self.hot:
                    self.down = min(self.down, PROTECTIVE_DOWN)
                align = min(self.down*1.5, ALIGN_SPEED)
                self._travel(STAND | dict(gripper=self.motors.limits('gripper')[0]), 'lowering', align)
                self.next = REST

    def play(self, name):
        with self.lock:
            if self.state == 'standing' and name in GESTURES and not self.asleep and not self.space.held and not self.space.scanning:
                self.gesture = (name, self.clock())

    def aim(self, moves, hold):
        """시킨 쪽을 차례로 보고 hold초 동안 그대로 있는다. 그동안 얼굴을 따라가지 않는다. 한계에 걸렸으면 True."""
        with self.lock:
            if self.state != 'standing':
                raise ValueError(tr('누워 있어서 고개를 돌릴 수 없어요. 먼저 일어나야 해요'))
            if self.space.held or self.space.scanning:
                raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
            s, cut = self.settings, False
            yaw, pitch = self.aims[-1] if self.aims else (self.yaw.pos, self.pitch.pos)
            aims = deque()
            for way, degrees in moves:
                x, y = WAYS[way]
                want = (yaw+x*degrees, pitch+y*degrees) if way != 'center' else (0., 0.)
                yaw, pitch = clamp(want[0], s.yaw_range+s.pan_range), clamp(want[1], s.pitch_range, self._down())
                cut = cut or abs(want[0]-yaw) > 1 or abs(want[1]-pitch) > 1
                aims.append((yaw, pitch))
            self.aims, self.aim_at, self.aim_hold, self.aim_until = aims or deque([(yaw, pitch)]), self.clock(), hold, None
            self.gesture, self.asleep = None, False
            return cut

    def settled(self):
        """시킨 방향에 다 돌아가 멈췄는지."""
        with self.lock:
            return not self.aims or len(self.aims) == 1 and abs(self.aims[0][0]-self.yaw.pos) < 3 and abs(self.aims[0][1]-self.pitch.pos) < 3 and abs(self.yaw.vel) < 3

    def release(self):
        """다시 얼굴을 따라간다."""
        with self.lock:
            self.aims.clear()
            self.seek()

    def seek(self):
        """얼굴이 안 보이면 쉬지 않고 바로 다시 살핀다."""
        with self.lock:
            if not self.spots:
                self._calm()

    def _calm(self):
        self.spots, self.spot_until = deque(), None
        self.recalling = False
        self.rounds, self.rest_until = 0, 0.

    def direction_summary(self):
        with self.lock:
            if self.settings.remembers_directions:
                return self.directions.summary(self.clock())

    def pause_learning(self):
        with self.lock:
            self.learning = self.found_spot = None
            if self.recalling:
                self.spots.clear()
                self.recalling = False

    def forget_directions(self):
        with self.lock:
            self.directions = Directions()
            self.pause_learning()

    def _plan(self, now):
        """첫 바퀴는 마지막으로 본 쪽의 양옆을, 다음부터는 돌 수 있는 끝까지 높이를 바꿔 가며 본다."""
        s, first = self.settings, self.rounds == 0
        edge = s.yaw_range+s.pan_range
        recent = self.stood_at is not None and self.look_at > self.stood_at and now-self.seen_at <= RECENT
        remembered = self.directions.preferred(now) if first and not recent and s.remembers_directions else None
        self.recalling = remembered is not None
        if remembered:
            middle, height, drift = remembered
        elif first and recent:
            middle, height = self.look
            drift = self.drift[0] if abs(self.drift[0]) > 3 else 0
        else:
            middle, height, drift = 0., 0., 0.
        middle = clamp(middle, edge)
        height = clamp(height, s.pitch_range, self._down())
        if first:
            self.search_side = math.copysign(1, drift) if drift else -self.search_side
        side = self.search_side * (-1 if self.rounds % 2 else 1)
        reach = 2 if first else math.ceil(edge/SEEK_STEP)
        if not first:
            height = min(max(self.look[1], 5), 30)+(0, 15, -8)[self.rounds % 3]
        spots = [(middle, height)] if remembered else []
        if remembered:
            habitual = self.directions.preferred(now, frequent_only=True)
            if habitual:
                other = clamp(habitual[0], edge), clamp(habitual[1], s.pitch_range, self._down())
                if math.dist(other, spots[0]) > 12:
                    spots.append(other)
                    middle, height = other
        for n in [*range(1, reach+1), *range(0, -reach-1, -1)]:
            yaw = clamp(middle+side*n*SEEK_STEP, edge)
            if not spots or abs(yaw-spots[-1][0]) > 8:
                spots.append((yaw, height))
        return deque(spots)

    def _start_spot(self, now):
        yaw, pitch = self.spots[0]
        distance = max(abs(yaw-self.yaw.pos), abs(pitch-self.pitch.pos))
        self.spot_deadline = now+max(6, distance/min(self.settings.speed, 25)+2)
        self.spot_until = None

    def _seeking(self, now, unseen):
        """얼굴을 찾느라 지금 볼 방향. 찾지 않거나 쉬는 중이면 None."""
        if unseen < SEEK_AFTER:
            self._calm()
            return None
        # 사람이 읽을 것을 띄운 동안에는 화면을 돌리지 않는다.
        if not self.settings.follow or self.asleep or self.hot or self.aims or now < self.portrait_until:
            self.spots.clear()
            return None
        if self.stood_at is not None and now-self.stood_at < 1:
            return None
        if self.recalling and not self.settings.remembers_directions:
            self.pause_learning()
        # 얼굴 후보를 확인하는 동안은 다음 탐색을 시작하지 않는다.
        if self.maybe and now-self.maybe[0][0] < .5:
            return self.yaw.pos, self.pitch.pos
        if not self.spots:
            if now < self.rest_until or self.rounds > len(SEEK_RESTS):
                return None
            self.spots = self._plan(now)
            self._start_spot(now)
            self.events.append('seek')
        reached = math.dist(self.spots[0], (self.yaw.pos, self.pitch.pos)) < 5
        if self.spot_until is None and (reached or now > self.spot_deadline):
            stay = SEEK_STAY
            if not self.gesture and not self.recalling and len(self.spots) % 2:
                name = 'peek' if len(self.spots) % 4 == 1 else 'scan'
                self.gesture, stay = (name, now), GESTURES[name][-1][0]
                self.events.append(name)
            self.spot_until = now+stay
        if self.spot_until and now > self.spot_until:
            if reached and self.settings.remembers_directions:
                self.directions.result(self.spots[0], False)
            self.spots.popleft()
            if not self.spots:
                self.recalling = False
                self.rest_until = now+(SEEK_RESTS[self.rounds] if self.rounds < len(SEEK_RESTS) else 0)
                self.rounds += 1
                tired = self.rounds > len(SEEK_RESTS)
                if not self.gesture:
                    self.gesture = ('droop' if tired else 'tilt', now)
                self.events.append('tired' if tired else 'puzzled')
                return None
            self._start_spot(now)
        return self.spots[0]

    def _down(self):
        return 8 if self._wants_portrait(self.clock()) or self.turn.pos > 5 else HARD_DOWN

    def _aimed(self, now):
        """지금 봐야 할 방향. 다 봤으면 None."""
        if not self.aims:
            return None
        near = abs(self.aims[0][0]-self.yaw.pos) < 3 and abs(self.aims[0][1]-self.pitch.pos) < 3
        if len(self.aims) > 1:
            if not near:
                self.aim_until = None
            elif self.aim_until is None:
                self.aim_until = now+.7
            if self.aim_until and now > self.aim_until or now-self.aim_at > 8:
                self.aims.popleft()
                self.aim_at, self.aim_until = now, None
        elif self.aim_until is None:
            if near or now-self.aim_at > 8:
                self.aim_until = now+self.aim_hold
        elif now > self.aim_until:
            self.aims.clear()
            return None
        return self.aims[0]

    def upright(self, seconds):
        """내용을 보여주는 동안만 화면을 세로로 돌린다. 0이면 바로 돌아온다."""
        with self.lock:
            self.portrait_until = self.clock()+seconds

    def sleep(self, on):
        with self.lock:
            self.asleep, self.gesture = on, None
            if on:
                self.aims.clear()

    def phone_lost(self):
        with self.lock:
            self.space.phone_lost()
            self.disconnected = True
            self.maybe.clear()
            self.learning = self.found_spot = None
            self.seen_at = self.look_at = -1e9
            self.drift = (0., 0.)

    def phone(self, message):
        """폰이 보낸 얼굴 각도와 움직임. 찍힌 순간의 고개 각도를 기준으로 삼아 떨림을 막는다."""
        with self.lock:
            now = self.clock()
            if message['t'] == 'imu':
                if not all(number(message.get(k), -10000, 10000) for k in ('turn', 'pitch')):
                    return False
                self.phone_at, self.disconnected = now, False
                self.imu.append((now, message['turn'], message['pitch']))
                return True
            if message['t'] != 'face' or type(message.get('seen')) is not bool:
                return False
            if message['seen'] and not (number(message.get('age'), 0, 1000)
                    and number(message.get('yaw'), -360, 360) and number(message.get('pitch'), -180, 180)
                    and number(message.get('dist', 1), 0, 100) and type(message.get('count', 1)) is int
                    and all(number(message.get(k, 0), -1, 1) for k in ('eyes', 'smile'))):
                self.learning = self.found_spot = None
                return False
            self.phone_at, self.disconnected = now, False
            if not message['seen'] or abs(self.turn.vel) > 25:
                self.learning = self.found_spot = None
                return True
            taken = now-message['age']/1000
            yaw, pitch = min(self.history, key=lambda h: abs(h[0]-taken))[1:] if self.history else (0., 0.)
            yaw, pitch = yaw+message['yaw'], pitch+message['pitch']
            if not self._sure(now, yaw, pitch, message.get('dist') or 1.):
                self.learning = self.found_spot = None
                return True
            if self.gesture and self.gesture[0] in LOOKING:
                dy, dp, _ = self._offsets(now)
                self.yaw.pos, self.pitch.pos, self.gesture = self.yaw.pos+dy, self.pitch.pos+dp, None
            self._see(now, taken, yaw, pitch)
            self._learn_direction(message, taken, now)
            missed, self.seen_at = now-self.seen_at, now
            if self.spots or self.rounds:
                self._calm()
                self._greet(now, missed)
            return True

    def _learn_direction(self, message, taken, now):
        if (self.state != 'standing' or not self.settings.remembers_directions
                or not self.settings.signs_checked or self.asleep or self.hot or self.aims or self.space.phase
                or self.space.held or now < self.portrait_until or message.get('count', 1) != 1
                or self.stood_at is None or taken <= self.stood_at or not 0 <= now-taken < FACE_FRESH
                or not self.history or taken < self.history[0][0]):
            self.learning = self.found_spot = None
            return
        if self.spots:
            self.found_spot = self.spots[0] if math.dist(self.look, self.spots[0]) < 15 else None
        if self.gesture or abs(self.rise.vel) > .02 or any(abs(a.vel) > 2 for a in (self.yaw, self.pan, self.pitch, self.turn)):
            self.learning = None
            return
        if self.learning is None:
            self.learning = taken, taken, self.look
            return
        since, previous, anchor = self.learning
        if taken <= previous:
            return
        if taken-previous > FACE_FRESH or math.dist(anchor, self.look) > 8:
            since, anchor = taken, self.look
        self.learning = since, taken, anchor
        if taken-since >= .6:
            self.directions.observe(taken, self.look, self.drift[0])
            if self.found_spot:
                if math.dist(self.look, self.found_spot) < 15:
                    self.directions.result(self.found_spot, True)
                self.found_spot = None

    def _sure(self, now, yaw, pitch, dist):
        """새 얼굴은 같은 자리에서 세 번 보여야 믿는다. 벽이나 물건을 한순간 얼굴로 잘못 볼 때가 있다."""
        if now-self.seen_at < .6 and math.hypot(yaw-self.look[0], pitch-self.look[1]) < 25:
            self.maybe.clear()
            return True
        while self.maybe and now-self.maybe[0][0] > 1:
            self.maybe.popleft()
        self.maybe.append((now, yaw, pitch, dist))
        same = [m for m in self.maybe if abs(m[1]-yaw) < 10 and abs(m[2]-pitch) < 10 and max(m[3], dist) < 1.6*min(m[3], dist)]
        if len(same) < 3 or now-same[0][0] < .06:
            return False
        self.maybe.clear()
        return True

    def _greet(self, now, missed):
        if now-self.greeted < GREET_GAP or self.gesture or self.aims:
            return
        self.greeted = now
        name = 'cheer' if missed > MISSED else 'found'
        self.gesture = (name, now)
        self.events.append(name)

    def _see(self, now, taken, yaw, pitch):
        """찍힌 때의 자리와 움직이는 속도를 함께 짐작한다. 사진은 늘 조금 늦게 오니 지금 자리는 _ahead가 앞질러 셈한다."""
        gap = taken-self.look_at
        if now-self.seen_at > .6 or gap > .6:
            self.look, self.drift, self.look_at = (yaw, pitch), (0., 0.), taken
            return
        if gap < .005:
            return
        look, drift = [], []
        for old, speed, new in zip(self.look, self.drift, (yaw, pitch)):
            off = new-(old+speed*gap)
            if abs(off) > 14:
                # 걸어서는 이렇게 못 움직인다. 다른 자리를 본 것이니 속도로 치지 않는다.
                look.append(new)
                drift.append(0.)
                continue
            look.append(old+speed*gap+off*.6)
            drift.append(clamp(speed+off*.22/max(gap, .05), 90))
        self.look, self.drift, self.look_at = tuple(look), tuple(drift), taken

    def _ahead(self, now):
        """(지금 있을 자리, 움직이는 속도). 놓친 뒤에는 0.5초까지만 짐작한다."""
        lead = tuple(d if abs(d) > 7 else 0. for d in self.drift) if now-self.seen_at < .4 else (0., 0.)
        ahead = min(max(now-self.look_at, 0), .5)+(.05 if any(lead) else 0)
        return tuple(p+(d if abs(d) > 7 else 0.)*ahead for p, d in zip(self.look, self.drift)), lead

    def heartbeat(self):
        with self.lock:
            self.phone_at, self.disconnected = self.clock(), False

    def snapshot(self):
        with self.lock:
            now = self.clock()
            connected = self.motors is not None and not self.lost
            return dict(state='rising' if self.state == 'arming' else self.state, note=self.note, yaw=round(self.yaw.pos, 1), rise=round(self.rise.pos*100), pitch=round(self.pitch.pos, 1),
                        aimed=bool(self.aims), face=now-self.seen_at < FACE_FRESH, asleep=self.asleep, hot=self.hot, turn=round(self.turn.pos),
                        directions=bool(self.directions.last),
                        joints={n: round(v, 1) for n, v in self.actual.items()} if connected else {},
                        health=self.health if connected else None)

    # 제어

    def _travel(self, target, state, speed):
        start = {n: self.goal[n] for n in self.goal}
        end = start | target
        span = max(abs(end[n]-start[n]) for n in end)
        self.path = (start, end, self.clock(), max(.5, span/speed*1.5))
        self.state = state
        self.late = 0

    def _follow_path(self, now):
        start, end, began, duration = self.path
        k = min((now-began)/duration, 1)
        ease = (1-math.cos(math.pi*k))/2
        self.goal = {n: start[n]+(end[n]-start[n])*ease for n in end}
        return k >= 1

    def _offsets(self, now):
        if not self.gesture:
            return 0., 0., 0.
        name, began = self.gesture
        points = [(0., 0., 0., 0.), *GESTURES[name]]
        t = now-began
        for a, b in zip(points, points[1:]):
            if t < b[0]:
                k = (1-math.cos(math.pi*(t-a[0])/(b[0]-a[0])))/2
                return tuple(a[i]+(b[i]-a[i])*k for i in (1, 2, 3))
        self.gesture = None
        return 0., 0., 0.

    def _pose(self, yaw, pitch, tilt=0.):
        if self.actual and 'shoulder_lift' in self.goal:
            off = sum(self.actual[n]-self.goal[n] for n in ('shoulder_lift', 'elbow_flex'))
            self.sag += (clamp(off, 8)-self.sag)*.05
        self.goal = pose(yaw, pitch, self.pan.pos, self.rise.pos, self.settings.yaw_sign, self.settings.pitch_sign, self.sag)
        self.goal['gripper'] = self._screen(tilt)

    def survey(self):
        with self.lock:
            s, cfg = self.space, self.settings
            points = tuple(s.landmarks.values())
            origins = tuple(s.origins.get(k) for k in s.landmarks)
            limits = tuple(self.motors.limits(k) for k in AXES) if self.motors and not self.lost else ()
            return (points, origins, frozenset(s.poses), tuple(s.boxes), limits, cfg.yaw_sign, cfg.pitch_sign,
                    cfg.yaw_range, cfg.pan_range, cfg.pitch_range, cfg.rise, cfg.signs_checked)

    def reach(self, survey=None):
        points, origins, observed, zones, limits, ys, ps, yaw_max, pan_max, pitch_max, rise_max, checked = survey or self.survey()
        obstacles = scene(points, origins)['obstacles']
        boxes = [*zones, *(b for b in obstacles if abs(b['x']) < 700 and abs(b['y']) < 700 and -200 < b['z'] < 900)]
        can_compare = bool(checked and limits and observed and points and any(origins))
        return_blocked = blocked(STAND, REST, ys, boxes)
        heights = sorted({0, min(50, rise_max), min(100, rise_max), rise_max})
        angles = sorted({0, *(sign*min(yaw_max+pan_max,n) for sign in (-1,1) for n in (15,30,45,60,90,yaw_max+pan_max))})
        pitches = sorted({-HARD_DOWN, -7, 0, min(7,pitch_max), min(30,pitch_max), pitch_max}, reverse=True)
        results = []
        for height in heights:
            for pitch in pitches:
                for yaw in angles:
                    pan = clamp(yaw-clamp(yaw,min(15,yaw_max)),pan_max)
                    target = pose(yaw, pitch, pan, height/100, ys, ps)
                    known = can_compare
                    def visit(joints):
                        nonlocal known
                        if known:
                            known = any(all(abs(joints[k]-v) <= 4 for k,v in zip(AXES,row)) for row in observed)
                    outside = any(not lo <= target[k] <= hi for k,(lo,hi) in zip(AXES,limits))
                    hit = outside or return_blocked or blocked(STAND, target, ys, boxes, visit)
                    state = 'blocked' if hit else 'candidate' if known else 'unknown'
                    results.append(dict(rise=height, yaw=yaw, pitch=pitch, state=state,
                                        arm=[[round(x) for x in p] for p in geometry(target,ys)]))
        return results

    def _screen(self, tilt):
        """가로가 0도, 세로가 90도다. 갸웃은 범위 안쪽으로만 기운다."""
        low, high = self.motors.limits('gripper')
        tilt = min(max(tilt, 0), HARD_TILT)
        return min(max(low+self.turn.pos+(tilt if self.turn.pos < 45 else -tilt), low), high)

    def _wants_portrait(self, now):
        s = self.settings.screen
        return not self.asleep and (s == 'portrait' or s == 'auto' and now < self.portrait_until)

    def _stand_tick(self, now, dt):
        s = self.settings
        if self.disconnected or now-self.phone_at > PAUSE_AFTER:
            for axis in (self.yaw, self.pitch, self.pan, self.rise, self.turn):
                axis.halt()
            if now-self.phone_at > LIE_AFTER:
                self.lie(tr('폰과 연결이 끊겨 누웠어요'))
            return
        unseen = now-self.seen_at if self.stood_at is not None and self.look_at > self.stood_at else math.inf
        if self.space.scanning:
            self._scan_tick(now, dt)
            return
        portrait = self._wants_portrait(now)
        # 낮은 자세에서 세로로 돌리면 폰 아래가 팔에 가까워져서 먼저 키를 조금 올린다.
        ready = not portrait or self.rise.pos > UPRIGHT_RISE-.03 and self.pitch.pos > -10
        self.turn.step(90. if portrait and ready else self.turn.pos if portrait else 0., 60, dt)
        if self.hot and not self.gesture and now-self.panted > 9:
            self.gesture, self.panted = ('pant', now), now
        aimed, lead = self._aimed(now), (0., 0.)
        spot = self._seeking(now, unseen)
        if self.asleep:
            target, speed = (0., -14.), 12
        elif aimed:
            target, speed = aimed, min(s.speed, 40)*(.5 if self.hot else 1)
        elif spot:
            target, speed = spot, min(s.speed, 40)
        elif not s.follow or unseen > 13:
            target, speed = (0., 0.), 15
        else:
            target, lead = self._ahead(now)
            speed = s.speed
            if self.hot:
                speed = min(speed, NORMAL_FOLLOW_LIMIT)*.5
            elif not 0 <= now-self.look_at < FAST_FRAME_AGE:
                speed = min(speed, NORMAL_FOLLOW_LIMIT)
        if self.space.guard and self.space.reason(now) == 'limited':
            speed = min(speed, 25)
        self.yaw.step(clamp(target[0], s.yaw_range+s.pan_range), speed, dt, lead[0])
        turn = self.yaw.pos-self.pan.pos
        if abs(turn) > 18:
            self.pan_goal = self.yaw.pos-math.copysign(6, turn)
        elif unseen > 13 and not aimed and not spot:
            self.pan_goal = 0.
        self.pan.step(clamp(self.pan_goal, s.pan_range), 40 if speed > 60 else 25, dt)
        self._stretch(0. if aimed else target[1], 0. if aimed else unseen, dt)
        self.pitch.step(clamp(target[1], s.pitch_range, self._down()), min(speed, 60), dt, lead[1])
        dy, dp, tilt = self._offsets(now)
        self._pose(self.yaw.pos+dy, self.pitch.pos+dp, tilt)

    def _stretch(self, wanted, unseen, dt):
        """고개를 들어야 보이면 키를 키우고, 숙여야 보이면 낮춘다."""
        top = min(self.settings.rise/100, MAX_RISE)
        if self.hot or not self.settings.signs_checked:
            top = min(top, 1.)
        bottom = UPRIGHT_RISE if self._wants_portrait(self.clock()) or self.turn.pos > 5 else 0.
        if self.asleep:
            goal = 0.
        elif not self.settings.follow or unseen > 13:
            goal = .4*min(top, 1.)
        elif unseen > .5:
            goal = self.rise.pos
        elif wanted > 7 or wanted < -2:
            goal = self.rise.pos+clamp((wanted-2.5)/25, 1)*.5
        else:
            goal = self.rise.pos
        goal = max(min(goal, top), bottom)
        # 100% 위에서는 같은 높이 변화에 팔꿈치가 더 많이 돌아서 경계 전에 감속한다.
        speed = .08 if self.rise.pos > .92 and max(self.rise.pos, goal) > 1 else .22
        self.rise.step(goal, speed, dt)

    def _check_tick(self, now):
        """조금 움직여 보고 폰의 센서가 같은 방향으로 느꼈는지 확인한다."""
        t = now-self.check['began']
        axis = 'turn' if t < 2.4 else 'pitch'
        t -= 0 if axis == 'turn' else 2.4
        move = 6*(1-math.cos(2*math.pi*min(t/2, 1)))/2
        self._pose(move if axis == 'turn' else 0, 0 if axis == 'turn' else move)
        if now-self.phone_at > PAUSE_AFTER:
            self.lie(tr('방향을 확인하다 폰이 끊겼어요'))
        elif axis == 'pitch' and t > 2.2:
            felt = self._felt(self.check['began'])
            for name, value in zip(('yaw_sign', 'pitch_sign'), felt):
                if abs(value) < 2:
                    self.lie(tr('폰 센서가 움직임을 느끼지 못했어요'))
                    return
                if value < 0:
                    setattr(self.settings, name, -getattr(self.settings, name))
            self.settings.signs_checked = True
            self.state = 'standing'
            self.stood_at = now

    def _felt(self, began):
        first = [m for m in self.imu if began <= m[0] < began+1]
        turned = sum(m[1]*(m[0]-before[0]) for before, m in zip(first, first[1:]))
        base = [m[2] for m in self.imu if began+2 <= m[0] < began+2.4]
        top = [m[2] for m in self.imu if began+3.2 <= m[0] < began+3.7]
        return turned, (sum(top)/len(top)-sum(base)/len(base)) if top and base else 0

    def resume_state(self, now):
        s = self.space
        if not s.held:
            return ''
        if self.state != 'standing' or s.held == 'zone' or s.blocked(self.actual, self.goal):
            return 'lower'
        if not s.ready(now) or s.clear_since is None or now-s.clear_since < MIN_CLEAR:
            return 'wait'
        return 'ready'

    def space_action(self, action, *, box=None, index=None):
        with self.lock:
            s, now = self.space, self.clock()
            if s.manual:
                if action == 'cancel':
                    s.finish_scan('cancel')
                    return
                if action != 'finish':
                    raise ValueError(tr('먼저 스캔을 끝내세요.'))
                if self.state != 'resting' or self.lost or not self._parked(self.motors.read()):
                    raise ValueError(tr('팔과 폰을 받치고 처음처럼 접어 내려놓으세요.'))
                s.finish_scan()
                s.phase = self.note = ''
                return
            if action == 'manual':
                if self.state != 'resting' or s.scanning or self.lost or self.hot or not self.motors.relaxed():
                    raise ValueError(tr('팔을 눕히고 모터 6개의 힘이 모두 꺼졌는지 확인하세요.'))
                if not self._parked(self.motors.read()):
                    raise ValueError(tr('팔과 폰을 받치고 처음처럼 접어 내려놓으세요.'))
                s.screen_zero = self.motors.limits('gripper')[0]
                s.start_scan(now, 'manual')
                return
            if action in ('guard', 'auto') and self.state == 'standing' and not s.phase and not s.held:
                self.actual = self.motors.read()
                if s.blocked(self.actual, STAND) or s.blocked(self.goal, STAND) or s.blocked(STAND, REST):
                    raise ValueError(tr('복귀 경로에 금지 구역이 있어요. 장애물을 치우고 경로를 확인하세요.'))
            if action == 'auto':
                if (self.state not in ('resting', 'standing') or s.phase or s.held or self.hot or self.asleep
                        or self.lost or not self.actual or not self.settings.signs_checked or self._wants_portrait(now)
                        or abs(self.actual['gripper']-s.screen_zero) > 5):
                    raise ValueError(tr('팔 연결과 방향 확인을 마치고 폰을 가로로 두세요.'))
                if self.state == 'resting' and (not self._parked(self.actual) or not self.motors.relaxed()):
                    raise ValueError(tr('팔과 폰을 받치고 처음처럼 접어 내려놓으세요.'))
                if self.state == 'standing':
                    self._freeze_pose()
                    self.motors.write(self.goal)
                elif s.reason(now) in ('clear', 'stale'):
                    s.at = None
                s.start_scan(now, 'prepare')
                s.guard = self.settings.space_guard = self.settings.space_enabled = True
                s.pending, s.clear_since = '', None
                self.scan_start = self.actual.copy()
                self.preparing = self.motors.prepare_each() if self.state == 'resting' else None
                self.prepared_at = None
                return
            if action in ('cancel', 'clear'):
                if s.scanning:
                    self._interrupt_scan('cancel')
                if action == 'clear':
                    s.clear_map()
            elif action == 'reset':
                resume = self.resume_state(now)
                if resume == 'lower':
                    raise ValueError(tr('내려갈 길을 비우고 먼저 팔을 눕혀 주세요.'))
                if resume != 'ready':
                    raise ValueError(tr('감지 신호가 안정될 때까지 기다려 주세요.'))
                s.held = ''
                s.pending = ''
                self.note = ''
                self._calm()
            elif action == 'scan':
                if (self.state != 'standing' or not s.guard or s.scanning or s.held or self.hot or self.asleep
                        or s.reason(now) != 'clear' or self.settings.yaw_range < 15 or self._wants_portrait(now)
                        or max(abs(self.yaw.pos), abs(self.pan.pos), abs(self.turn.pos)) > 3
                        or abs(self.pitch.pos) > 12 or self.gesture or self.aims or abs(self.yaw.vel) > 3):
                    raise ValueError(tr('보호를 켜고 팔을 세운 뒤 가로 화면에서 정면을 보게 하세요. 주변 30cm를 비우세요.'))
                poses = [self.actual] + [self.goal | dict(wrist_roll=self.settings.yaw_sign*(yaw-self.pan.pos)) for yaw in (-15, 15, 0)]
                if any(s.blocked(a, b) for a, b in zip(poses, poses[1:])):
                    raise ValueError(tr('스캔 경로에 금지 영역이 있어요.'))
                self._calm()
                s.start_scan(now)
            else:
                if s.scanning or s.held and self.state == 'standing':
                    raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
                if self.state == 'standing' and ((action == 'enable' and not s.enabled) or (action == 'guard' and not s.guard)):
                    s.configure(action, now, box, index)
                    return
                if action == 'confirm' and self.state != 'resting':
                    raise ValueError(tr('먼저 팔을 눕혀 주세요'))
                if self.state not in ('resting', 'absent', 'fault'):
                    raise ValueError(tr('먼저 팔을 눕혀 주세요'))
                s.configure(action, now, box, index)

    @staticmethod
    def _parked(joints):
        return all(abs(joints[name]-REST[name]) <= 15 for name in ('shoulder_lift', 'elbow_flex', 'wrist_flex'))

    def _interrupt_scan(self, reason):
        if self.state in ('rising', 'standing'):
            self._hold(reason)
        else:
            self.space.finish_scan(reason)

    def _prepare_scan(self, now):
        s = self.space
        if self.state == 'resting' and any(abs(v-self.scan_start[k]) > 3 for k,v in self.actual.items()):
            self._interrupt_scan('cancel')
            return
        reason = s.reason(now)
        if s.pending or reason not in ('waiting', 'clear'):
            self._interrupt_scan(s.pending or reason)
            return
        if now-s.began > 5:
            self._interrupt_scan('frames' if reason == 'clear' and s.scan_at is None else 'timeout')
            return
        if (s.scan_at is None or now-s.scan_at > PAUSE_AFTER or s.clear_since is None
                or now-s.clear_since < MIN_CLEAR or now-self.phone_at > PAUSE_AFTER):
            return
        if self.preparing is not None:
            try:
                if not self._prepared(s.scan_at):
                    return
            except (RuntimeError, OSError):
                self._motor_fault()
                return
        yaw, pitch = min(15, self.settings.yaw_range), min(7, self.settings.pitch_range)
        s.targets = deque([(-yaw, -pitch), (yaw, -pitch), (yaw, pitch), (-yaw, pitch), (0, 0)])
        target = STAND | dict(gripper=s.screen_zero)
        poses = [self.actual, target] + [target | dict(wrist_roll=self.settings.yaw_sign*y,
                 wrist_flex=STAND['wrist_flex']+self.settings.pitch_sign*p) for y,p in s.targets]
        if (any(s.blocked(a,b) for a,b in zip(poses,poses[1:])) or s.blocked(STAND, REST)
                or any(s.blocked(a, STAND) for a in poses[2:])):
            self._interrupt_scan('zone')
            return
        if self.state == 'resting':
            try:
                self.goal = self.motors.engage()
            except (RuntimeError, OSError):
                self._motor_fault()
                return
        else:
            self.goal = self.actual.copy()
        self.note, self.away = '', {}
        self._center()
        self._travel(target, 'rising', min(12, self.settings.stand_speed))
        s.phase = 'center'

    def _motor_fault(self):
        self.space.finish_scan('motor')
        self.state, self.note = 'fault', tr('모터 연결을 확인한 뒤 다시 연결하세요.')

    def _scan_tick(self, now, dt):
        s = self.space
        if s.phase == 'center':
            s.phase = 'sweep'
            s.sweep_at = now
        if now-s.sweep_at > 24:
            self._hold('timeout')
            return
        if s.scan_at is None:
            if now-s.began > 1:
                self._hold('frames')
            return
        if now-s.scan_at > PAUSE_AFTER:
            self._hold('frames')
            return
        yaw, pitch = s.targets[0]
        self.yaw.step(yaw, 10, dt)
        self.pitch.step(pitch, 8, dt)
        self._pose(self.yaw.pos, self.pitch.pos)
        if all(abs(axis.pos-goal) < .6 and abs(axis.vel) < 1 for axis,goal in ((self.yaw,yaw),(self.pitch,pitch))):
            s.targets.popleft()
            if not s.targets:
                s.finish_scan()
                self._hold('review')

    def _hold(self, reason):
        s = self.space
        if s.held:
            return
        s.held = reason
        now = self.clock()
        if s.rejected and reason == s.rejected['cause']:
            s.stop = s.rejected | dict(phase=s.phase)
        else:
            s.stop = dict(cause=reason, phase=s.phase, **s.timing,
                          elapsed_ms=round((now-s.at)*1000) if s.at is not None else None,
                          scan_ms=round((now-s.scan_at)*1000) if s.scanning and s.scan_at is not None else None)
        s.finish_scan(reason)
        self._freeze_pose()
        self.note = tr('스캔을 마치고 정면에서 멈췄어요.') if reason == 'review' else tr('움직임을 멈췄어요. 공간과 안전에서 확인하세요.')

    def _freeze_pose(self):
        self.gesture = None
        self.aims.clear()
        self._calm()
        self.goal = self.actual.copy()
        self.pan.pos = self.settings.yaw_sign*self.actual['shoulder_pan']
        self.yaw.pos = self.pan.pos+self.settings.yaw_sign*self.actual['wrist_roll']
        self.pan_goal = self.pan.pos
        self.pitch.pos = self.settings.pitch_sign*(90+sum(self.actual[k] for k in ('shoulder_lift', 'elbow_flex', 'wrist_flex')))
        self.turn.pos = self.actual['gripper']-self.motors.limits('gripper')[0]
        for axis in (self.yaw, self.pitch, self.pan, self.rise, self.turn):
            axis.halt()

    def _space_tick(self, now):
        s = self.space
        if s.enabled:
            s.history.append((now, self.actual.copy()))
        if s.phase == 'manual':
            received = s.manual_at if s.version >= 20 else s.at
            if self.hot or now-s.began > 180 or now-max(received or s.began, s.began) > 3:
                s.finish_scan('stale')
            return True
        if s.scanning:
            if self.hot or self.asleep or self._wants_portrait(now) or not self.settings.signs_checked:
                self._interrupt_scan('limited')
                return True
            if s.phase == 'prepare':
                self._prepare_scan(now)
                return True
        if not s.guard or self.state not in ('standing', 'rising', 'checking'):
            return False
        if now-self.phone_at > LIE_AFTER:
            self.lie(tr('폰과 연결이 끊겨 누웠어요'))
            return False
        if s.pending or not s.ready(now):
            self._hold(s.pending or s.reason(now))
        elif s.phase == 'center' and (now-s.began > 35 or now-s.scan_at > PAUSE_AFTER):
            self._hold('timeout' if now-s.began > 35 else 'frames')
        elif s.scanning and s.reason(now) == 'limited':
            self._hold('limited')
        return bool(s.held)

    def _guard(self, now):
        """따라가지 못하면 눕히고, 반대로 달아나면 바로 힘을 끊는다."""
        for name, goal in self.goal.items():
            error = goal-self.actual[name]
            moved = self.actual[name]-self.previous.get(name, self.actual[name])
            running = abs(error) > 8 and moved*error < 0 and abs(moved) > .5
            self.away[name] = self.away.get(name, 0)+1 if running else 0
            if self.away[name] >= 3:
                self.motors.disable()
                self.state, self.note = 'fault', tr('{0}가 반대로 움직여 힘을 껐어요', name)
                return
        worst = max(self.goal, key=lambda n: abs(self.goal[n]-self.actual[n]))
        # 빨리 돌 때는 모터가 그만큼 뒤에 있는 것이 보통이다.
        slack = LAG+min(abs(self.yaw.vel), NORMAL_FOLLOW_LIMIT)*.08
        self.late = self.late+1 if abs(self.goal[worst]-self.actual[worst]) > slack else 0
        if self.late >= LAG_TICKS:
            self.goal = dict(self.actual)
            if self.state == 'lowering':
                self.motors.disable()
                self.state, self.note = 'fault', tr('눕다가 {0}가 걸려 힘을 껐어요', worst)
            else:
                self.lie(tr('{0}가 걸려서 누웠어요', worst))

    def _check_heat(self, now):
        if now-self.health_at < 1:
            return
        self.health, self.health_at = self.motors.health(), now
        self.temps.append(self.health['temperature'])
        middle = {n: sorted(t[n] for t in self.temps)[len(self.temps)//2] for n in self.temps[0]}
        self.health['temperature'] = middle
        hottest = max(middle.values())
        self.over = self.over+1 if hottest >= HOT else 0
        if len(self.temps) == 3 and hottest >= WARM:
            self.hot = True
        elif hottest <= COOL:
            self.hot = False
            if self.note.startswith(tr('모터가')):
                self.note = ''
        if self.over >= 3 and self.state in ('rising', 'checking', 'standing'):
            self.lie(tr('모터가 {0}°C까지 뜨거워져서 누웠어요', hottest))
        elif self.hot and self.state == 'standing':
            self.note = tr('모터가 뜨거워지고 있어요({0}°C)', hottest)

    def tick(self, dt=1/RATE):
        with self.lock:
            now = self.clock()
            if self.motors is None or self.lost:
                return
            try:
                self.actual = self.motors.read()
                self.space.screen_zero = self.motors.limits('gripper')[0]
                self._check_heat(now)
                if self.state == 'arming':
                    self._arm_tick(self.clock(), self.actual)
                    return
                if self.state in MOVING:
                    self._guard(now)
                if self.state == 'fault' and self.space.scanning:
                    self.space.finish_scan('motor')
                held = self._space_tick(now)
                if not held and self.state in ('rising', 'lowering'):
                    if self._follow_path(now) and now > self.path[2]+self.path[3]+.4:
                        if self.next:
                            speed = min(self.down, PROTECTIVE_DOWN) if self.hot else self.down
                            self._travel(self.next | dict(gripper=self.motors.limits('gripper')[0]), 'lowering', speed)
                            self.next = None
                        elif self.state == 'lowering':
                            self.motors.disable()
                            self.state = 'resting'
                        elif self.settings.signs_checked:
                            self.state = 'standing'
                            self.stood_at = now
                        else:
                            self.state, self.check = 'checking', dict(began=now)
                elif not held and self.state == 'checking':
                    self._check_tick(now)
                elif not held and self.state == 'standing':
                    self._stand_tick(now, dt)
                if self.state in MOVING:
                    if (self.space.guard and not self.space.held and self.state != 'lowering'
                            and (self.space.blocked(self.actual, self.goal) or self.space.blocked(self.goal, STAND))):
                        self._hold('zone')
                    self.motors.write(self.goal)
                a = self.actual
                head = (self.settings.yaw_sign*(a['wrist_roll']+a['shoulder_pan']),
                        self.settings.pitch_sign*(90+a['shoulder_lift']+a['elbow_flex']+a['wrist_flex']))
                self.history.append((now, *head))
                self.previous, self.fails = self.actual, 0
            except RuntimeError:
                self._motor_fault()
                self.lost = True
            except (ConnectionError, OSError):
                if self.state == 'arming':
                    self._motor_fault()
                if self.space.scanning:
                    self._interrupt_scan('motor')
                self.fails += 1
                if self.fails >= 10:
                    # 대답 없는 모터를 계속 읽으면 서버 전체가 느려진다. 다시 붙이는 일은 서버가 맡는다.
                    self.lost, self.state, self.note = True, 'fault', tr('모터와 연결이 끊겼어요. 선을 다시 꽂으면 알아서 연결돼요')

    def run(self):
        due = time.monotonic()
        while self.alive:
            self.tick()
            due = max(due+1/RATE, time.monotonic()-.1)
            time.sleep(max(0, due-time.monotonic()))

    def shutdown(self, wait=20):
        """눕힌 다음 힘을 푼다."""
        self.lie(tr('서버를 껐어요'))
        end = time.monotonic()+wait
        while self.state in MOVING and time.monotonic() < end:
            time.sleep(.05)
        self.alive = False
        time.sleep(.1)
        with self.lock:
            if self.motors and not self.lost:
                self.motors.close()
