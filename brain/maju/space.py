"""Phone observations, estimated SO-101 geometry and motion exclusions. All distances are mm."""
from collections import deque
import json
from math import ceil, cos, dist, floor, isfinite, radians, sin
import os
import secrets
from tempfile import NamedTemporaryFile

from .i18n import tr

FRESH = .5
MIN_CLEAR = .8
MAX_BOXES = 12
BOX_KEYS = ('x', 'y', 'z', 'w', 'd', 'h')
CELL = 50
AXES = ('shoulder_pan', 'shoulder_lift', 'elbow_flex', 'wrist_flex', 'wrist_roll')


def voxel(point):
    return tuple(CELL*floor(v/CELL)+CELL//2 for v in point)


def scene(points, origins):
    hits = {voxel(point) for point in points}
    free = set()
    for point, origin in zip(points, origins):
        if origin is None:
            continue
        length = dist(origin, point)
        if length < 2*CELL:
            continue
        ray = tuple((b-a)/length for a,b in zip(origin,point))
        for step in range(CELL, int(length-CELL), CELL//3):
            cell = voxel(offset(origin, ray, step))
            if cell in hits:
                break
            free.add(cell)
    obstacles = [dict(x=x,y=y,z=z,w=CELL,d=CELL,h=CELL) for x,y,z in sorted(hits)]
    return dict(obstacles=obstacles, free=sorted(free))


def number(v, low, high):
    return type(v) in (int, float) and low <= v <= high


def box_valid(box):
    return (isinstance(box, dict) and set(box) == set(BOX_KEYS)
            and all(number(box[k], -1500, 1500) for k in 'xyz')
            and all(number(box[k], 1, 2000) for k in 'wdh'))


def offset(point, vector, scale):
    return tuple(p+v*scale for p, v in zip(point, vector))


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def frame(joints, yaw_sign=-1):
    """SO-101 new-calibration URDF, plus the V2 mount. X forward, Y left, Z up."""
    pan = radians(joints['shoulder_pan']*yaw_sign)
    lift = radians(joints['shoulder_lift'])
    elbow = lift+radians(joints['elbow_flex'])
    wrist_angle = elbow+radians(joints['wrist_flex']+90)
    pitch = -wrist_angle
    roll = radians(joints['wrist_roll']*yaw_sign)
    c, s = cos(pan), sin(pan)

    def rotate(x, y, z):
        return (x*c-y*s, x*s+y*c, z)

    base = (38.8353, 0., 62.4)
    shoulder = offset(base, rotate(30.3992, -18.2778, 54.2), 1)
    joint = offset(shoulder, rotate(112.57*sin(lift)+28*cos(lift), 0, 112.57*cos(lift)-28*sin(lift)), 1)
    wrist = offset(joint, rotate(134.9*cos(elbow)+5.2*sin(elbow), 0, 5.2*cos(elbow)-134.9*sin(elbow)), 1)
    up = rotate(-sin(pitch), 0, cos(pitch))
    neck = offset(wrist, rotate(61.1*sin(wrist_angle), 18.1, 61.1*cos(wrist_angle)), 1)
    front = rotate(cos(roll)*cos(pitch), sin(roll), cos(roll)*sin(pitch))
    left = rotate(-sin(roll)*cos(pitch), cos(roll), -sin(roll)*sin(pitch))
    phone = offset(offset(neck, up, 74), front, 81)
    return [(0., 0., 0.), base, shoulder, joint, wrist, neck, phone], front, left, up


def geometry(joints, yaw_sign=-1):
    return frame(joints, yaw_sign)[0]


def display_frames(joints, yaw_sign, screen_zero, arm, front, left, up):
    """Origin and local X/Y/Z unit vectors for each mesh. The V2 rotor turns around the screen normal."""
    pan = radians(joints['shoulder_pan']*yaw_sign)
    forward, side, vertical = (cos(pan), sin(pan), 0), (-sin(pan), cos(pan), 0), (0, 0, 1)
    def tilt(angle):
        return offset(tuple(x*cos(angle) for x in forward), vertical, -sin(angle))
    lift = radians(joints['shoulder_lift'])
    elbow = lift+radians(joints['elbow_flex'])
    wrist = elbow+radians(joints['wrist_flex'])
    turn = radians(joints['gripper']-screen_zero)
    right = offset(tuple(x*cos(turn) for x in left), up, -sin(turn))
    top = offset(tuple(x*sin(turn) for x in left), up, cos(turn))
    return [(arm[0], (1,0,0), (0,1,0), vertical), (arm[1], forward, side, vertical),
            *((p, tilt(a), side, tilt(a-radians(90))) for p,a in zip(arm[2:5], (lift, elbow, wrist))),
            (arm[5], left, up, front), (arm[6], right, top, front)]


def intersects(a, b, low, high):
    """Clip a segment to an axis-aligned box, including contact at a boundary."""
    start, end = 0., 1.
    for x, y, lo, hi in zip(a, b, low, high):
        if x == y:
            if x < lo or x > hi:
                return False
        else:
            u, v = (lo-x)/(y-x), (hi-x)/(y-x)
            start, end = max(start, min(u, v)), min(end, max(u, v))
            if start > end:
                return False
    return True


def triangulate(first, second):
    """Midpoint of closest points on two rays. Reject short baselines and poor matches."""
    p, u = first
    q, v = second
    if dist(p, q) < 20:
        return None
    delta = tuple(b-a for a, b in zip(p, q))
    a, b, c = dot(u, u), dot(u, v), dot(v, v)
    det = a*c-b*b
    if det < .0012*a*c:
        return None
    d, e = dot(u, delta), dot(v, delta)
    t, r = (c*d-b*e)/det, (b*d-a*e)/det
    if not (100 <= t <= 1800 and 100 <= r <= 1800):
        return None
    x, y = offset(p, u, t), offset(q, v, r)
    if dist(x, y) > 12:
        return None
    return tuple(round((i+j)/2) for i, j in zip(x, y))


class FrameClock:
    """Bound transport delay using a recent server challenge echoed by the phone."""

    def __init__(self):
        self.epoch = secrets.randbelow(2**30)+1
        self.stamps = deque(maxlen=12)

    def challenge(self, now):
        stamp = int(now*1000)
        self.stamps.append(stamp)
        return dict(t='space_clock', epoch=self.epoch, stamp=stamp)

    def delay(self, m, now):
        if not isinstance(m, dict) or m.get('epoch') != self.epoch or type(m.get('stamp')) is not int or m['stamp'] not in self.stamps:
            return None
        delay = now-m['stamp']/1000
        return delay if 0 <= delay < .35 else None


class Space:
    """Mutated under Body.lock. Raw camera frames are never accepted."""

    def __init__(self, settings):
        self.settings = settings
        self.enabled = settings.space_enabled
        self.guard = settings.space_guard
        self.observer = 'lost' if settings.space_observer else 'off'
        self.boxes = list(settings.space_boxes)
        self.held = ''
        self.stop = None
        self.received = None
        self.timing = {}
        self.last_gap = self.rejected = None
        self.gaps = self.rejects = 0
        self.pending = ''
        self.saved = False
        self.version = 0
        self.seq = self.aux_seq = -1
        self.at = self.aux_at = self.clear_since = None
        self.cm = 0
        self.near = self.approach = False
        self.cells = []
        self.history = deque(maxlen=25)
        self.points = deque(maxlen=30)
        self.scan_id = 0
        self.phase = ''
        self.screen_zero = -45.
        self.clear_map()

    @property
    def scanning(self):
        return self.phase not in ('', 'park')

    @property
    def manual(self):
        return self.phase in ('manual', 'park')

    def clear_map(self):
        self.outcome = ''
        self.samples = self.tracks = self.peak = 0
        self.scan_at = self.manual_at = None
        self.scan_frame = None
        self.portrait = False
        self.loaded = False
        self.coverage = [0]*9
        self.points.clear()
        self.landmarks = {}
        self.origins = {}
        self.poses = set()
        self.track_poses = {}
        self.rays = {}

    def scene(self):
        return scene(self.landmarks.values(), (self.origins.get(k) for k in self.landmarks))

    def save_map(self, path):
        if self.scanning or not self.landmarks:
            raise ValueError(tr('스캔이 끝나고 추정점이 생기면 저장할 수 있어요.'))
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
            json.dump(dict(version=2, coverage=self.coverage, landmarks=list(self.landmarks.values()),
                           origins=[self.origins.get(k) for k in self.landmarks], poses=sorted(self.poses)), f)
        os.replace(f.name, path)
        self.saved = True

    def load_map(self, path):
        data = json.loads(path.read_text())
        if self.scanning or not isinstance(data, dict) or data.get('version') not in (1, 2):
            raise ValueError(tr('저장된 지도를 읽을 수 없어요.'))
        points, sectors = data.get('landmarks'), data.get('coverage')
        if not (isinstance(points, list) and 0 < len(points) <= 200 and isinstance(sectors, list)
                and len(sectors) == 9 and all(type(x) is int and x in (0, 1) for x in sectors)
                and all(isinstance(p, list) and len(p) == 3 and all(number(x, -6000, 6000) for x in p) for p in points)):
            raise ValueError(tr('저장된 지도를 읽을 수 없어요.'))
        origins, poses = [None]*len(points), []
        if data['version'] == 2:
            origins, poses = data.get('origins'), data.get('poses')
            if not (isinstance(origins, list) and len(origins) == len(points)
                    and all(o is None or isinstance(o,list) and len(o)==3 and all(number(x,-1000,1000) for x in o) for o in origins)
                    and isinstance(poses,list) and len(poses) <= 1024
                    and all(isinstance(p,list) and len(p)==5 and all(number(x,-180,180) for x in p) for p in poses)):
                raise ValueError(tr('저장된 지도를 읽을 수 없어요.'))
        self.clear_map()
        self.landmarks = {i: tuple(p) for i, p in enumerate(points)}
        self.origins = dict(enumerate(origins))
        self.poses = set(map(tuple, poses))
        self.coverage, self.loaded = sectors, True

    def start_scan(self, now, phase='sweep'):
        self.clear_map()
        self.scan_id += 1
        self.phase, self.began = phase, now
        self.sweep_at = now
        if phase == 'manual' and self.version >= 20:
            self.at = self.clear_since = None
        self.enabled = True
        self.targets = deque([(-15, 0), (15, 0), (0, 0)])

    def finish_scan(self, outcome='done'):
        if not self.scanning:
            return
        if self.manual and outcome == 'done' and not self.landmarks:
            outcome = 'no_depth' if self.peak else 'no_features' if self.samples else 'no_frames'
        self.outcome = outcome
        if self.manual:
            self.enabled = self.settings.space_enabled
            if not self.enabled:
                self.history.clear()
                self.points.clear()
                self.at = self.clear_since = None
                self.seq = -1
        self.phase = 'park' if self.manual else ''
        self.scan_frame = None
        self.rays.clear()
        self.track_poses.clear()

    def configure(self, action, now, box, index):
        if action == 'enable':
            self.enabled = True
        elif action == 'disable':
            self.enabled = self.guard = False
            self.clear_map()
            self.set_observer('off')
            self.at = self.clear_since = None
            self.history.clear()
            self.seq = -1
            self.cm, self.near, self.approach = 0, False, False
        elif action == 'guard' and self.ready(now):
            self.guard = True
        elif action == 'monitor':
            self.guard = False
        elif action in ('add', 'remove', 'confirm'):
            self.edit_box(action, box, index)
        elif action == 'disconnect' or (action == 'observer' and self.enabled):
            self.set_observer('waiting' if action == 'observer' else 'off')
        else:
            raise ValueError(tr('공간과 안전에서 감지 상태를 확인하세요.'))
        self.held = ''
        self.pending = ''
        self.settings.space_enabled, self.settings.space_guard = self.enabled, self.guard
        self.settings.space_boxes = self.boxes.copy()
        self.settings.space_observer = self.observer != 'off'

    def phone_lost(self):
        if self.manual:
            self.finish_scan('stale')
        elif self.scanning or self.guard:
            self.pending = 'disconnect'
        self.received = None
        self.timing = {}
        self.last_gap = self.rejected = None
        self.gaps = self.rejects = 0
        self.at = self.clear_since = None
        self.scan_frame = None
        self.seq = -1
        self.version = self.cm = 0
        self.near = self.approach = False
        self.points.clear()
        self.history.clear()

    def set_observer(self, state):
        self.observer, self.aux_seq = state, -1
        self.cells = []
        self.aux_at = self.clear_since = None

    def expire(self, now):
        if self.aux_at is not None and now-self.aux_at > FRESH:
            self.observer = 'lost'
            self.clear_since = None
        while self.points and now-self.points[0][0] > 2:
            self.points.popleft()

    def reason(self, now):
        if not self.enabled:
            return 'off'
        if self.at is None:
            return 'waiting'
        if now-self.at > FRESH:
            return 'stale'
        if self.near:
            return 'near'
        if 0 < self.cm <= 35:
            return 'face'
        if self.approach:
            return 'approach'
        if self.observer != 'off' and (self.observer != 'clear' or self.aux_at is None or now-self.aux_at > FRESH):
            return 'observer'
        return 'limited' if 0 < self.cm <= 60 else 'clear'

    def ready(self, now):
        return self.reason(now) in ('clear', 'limited')

    def update_clear(self, now):
        if not self.ready(now):
            self.pending = self.reason(now)
            self.clear_since = None
        elif self.clear_since is None:
            self.clear_since = now

    def report(self, m, now, delay=0.):
        if self.phase == 'manual' and self.version >= 20:
            return False
        if not self.enabled or type(m.get('seq')) is not int or m['seq'] <= self.seq:
            return False
        self.scan_frame = None
        gap = round(1000*(now-self.received)) if self.received is not None else None
        if self.at is not None and now-self.at > FRESH:
            self.gaps += 1
            self.last_gap = self.timing | dict(gap_ms=gap, elapsed_ms=round(1000*(now-self.at)))
        self.received = now
        valid_age = number(m.get('age'), 0, 350)
        self.timing = dict(gap_ms=gap, age_ms=m['age'] if valid_age else None,
                           echo_ms=round(1000*delay) if delay is not None else None)
        if delay is None:
            error = 'clock'
        elif not (valid_age and number(m.get('cm'), 0, 500) and all(type(m.get(k)) is bool for k in ('near', 'approach'))
                  and all(number(m.get(k), -90, 90) for k in ('yaw', 'pitch'))):
            error = 'invalid'
        elif delay+m['age']/1000 >= FRESH:
            error = 'late'
        else:
            error = ''
        if error:
            self.rejects += 1
            self.rejected = self.timing | dict(cause=error)
            self.at = self.clear_since = None
            self.pending = error
            return False
        if self.phase == 'prepare' and self.at is None and m.get('scan') != self.scan_id:
            if not (m['near'] or m['approach'] or 0 < m['cm'] <= 60):
                return False
        if not self.ready(now):
            self.clear_since = None
        taken = now-m['age']/1000
        self.seq, self.at = m['seq'], taken-delay
        self.cm, self.near, self.approach = m['cm'], m['near'], m['approach']
        self.update_clear(now)
        if self.history:
            stamp, joints = min(self.history, key=lambda row: abs(row[0]-taken))
            if abs(stamp-taken) <= .08:
                self.observe(m, joints, taken)
                if (self.scanning and not self.manual and self.version >= 21 and m.get('scan') == self.scan_id
                        and 'tracks' not in m and taken >= self.began):
                    self.scan_frame = taken, joints
        return True

    def scan_report(self, m, now, delay):
        """Geometry packets never refresh the motion guard. Pair automatic samples with their preceding guard frame."""
        if (not self.scanning or self.version < 20 or type(m.get('scan')) is not int or m['scan'] != self.scan_id
                or type(m.get('seq')) is not int or m['seq'] <= self.seq or type(m.get('portrait')) is not bool
                or delay is None or not number(m.get('age'), 0, 350) or delay+m['age']/1000 >= FRESH):
            return False
        tracks = m.get('tracks')
        if not m['portrait'] and (not isinstance(tracks, list) or len(tracks) > 48):
            return False
        if not self.manual:
            if (not self.scan_frame or m['seq'] != self.seq+1 or m['portrait'] or not self.ready(now)
                    or self.at is None or now-self.at >= FRESH):
                return False
            taken, joints = self.scan_frame
            self.seq, self.scan_frame = m['seq'], None
            self.observe(m, joints, taken)
            return True
        taken = now-m['age']/1000
        if taken < self.began or not self.history:
            return False
        stamp, joints = min(self.history, key=lambda row: abs(row[0]-taken))
        if abs(stamp-taken) > .08:
            return False
        self.seq, self.manual_at = m['seq'], taken-delay
        self.portrait = m['portrait']
        if self.portrait:
            self.rays.clear()
            self.track_poses.clear()
            self.scan_at = None
            self.tracks = 0
        else:
            self.observe(m, joints, taken)
        return True

    def zone(self, m, now, delay=0.):
        if not isinstance(m, dict) or m.get('t') != 'zone' or type(m.get('seq')) is not int or m['seq'] <= self.aux_seq:
            return False
        cells = m.get('cells')
        if not (delay is not None and number(m.get('age'), 0, 350) and delay+m['age']/1000 < FRESH and m.get('state') in ('learning', 'clear', 'blocked', 'invalid')
                and isinstance(cells, list) and len(cells) == 48 and all(type(x) is int and x in (0, 1) for x in cells)):
            return False
        if not self.ready(now):
            self.clear_since = None
        self.aux_seq, self.aux_at = m['seq'], now-m['age']/1000-delay
        self.observer, self.cells = m['state'], cells
        self.update_clear(now)
        return True

    def observe(self, m, joints, now):
        s = self.settings
        arm, front, left, up = frame(joints, s.yaw_sign)
        if self.cm and m.get('t') == 'space':
            yaw, pitch = radians(m['yaw']), radians(m['pitch'])
            ray = offset(offset((0, 0, 0), front, cos(yaw)*cos(pitch)), left, sin(yaw)*cos(pitch))
            point = offset(arm[-1], offset(ray, up, sin(pitch)), self.cm*10)
            self.points.append((now, tuple(round(x) for x in point)))
        if not self.scanning or m.get('scan') != self.scan_id or now < self.began:
            if self.phase == 'manual':
                self.rays.clear()
                self.track_poses.clear()
            return
        tracks = m.get('tracks')
        if not isinstance(tracks, list) or len(tracks) > 48:
            return
        if abs(joints.get('gripper', self.screen_zero)-self.screen_zero) > 5:
            self.rays.clear()
            self.track_poses.clear()
            return
        self.scan_at = self.manual_at if self.manual and m.get('t') == 'scan' else self.at
        self.samples += 1
        self.tracks = len(tracks)
        self.peak = max(self.peak, self.tracks)
        yaw = s.yaw_sign*(joints['shoulder_pan']+joints['wrist_roll'])
        sector = round(yaw/10)+4
        if 0 <= sector < 9:
            self.coverage[sector] = 1
        camera = offset(offset(arm[-1], left, -72), front, 4)
        measured = tuple(round(joints[k]) for k in AXES)
        for track in tracks:
            if not isinstance(track, list) or len(track) != 3:
                continue
            key, x, y = track
            if not (type(key) is int and 0 < key < 2**31 and number(x, -2, 2) and number(y, -2, 2)):
                continue
            ray = (camera, offset(offset(front, left, x), up, y))
            if key not in self.rays:
                if len(self.rays) >= 512:
                    oldest = next(iter(self.rays))
                    del self.rays[oldest], self.track_poses[oldest]
                self.rays[key] = ray
                self.track_poses[key] = deque([measured], maxlen=64)
            elif key in self.landmarks or len(self.landmarks) < 200:
                self.track_poses[key].append(measured)
                point = triangulate(self.rays[key], ray)
                if point:
                    self.landmarks[key] = point
                    self.origins[key] = tuple(round(x) for x in self.rays[key][0])
                    for sample in self.track_poses[key]:
                        if len(self.poses) >= 1024:
                            break
                        self.poses.add(sample)
                    self.track_poses[key].clear()

    def blocked(self, start, end):
        return blocked(start, end, self.settings.yaw_sign, self.boxes)

    def edit_box(self, action, box, index):
        if action == 'confirm':
            if not box_valid(box) or box not in self.scene()['obstacles'] or box in self.boxes:
                raise ValueError(tr('현재 지도에서 장애물을 다시 선택하세요.'))
            action = 'add'
        if action == 'add' and box_valid(box) and len(self.boxes) < MAX_BOXES:
            self.boxes.append(box.copy())
        elif action == 'remove' and type(index) is int and 0 <= index < len(self.boxes):
            self.boxes.pop(index)
        else:
            raise ValueError(tr('금지 영역의 좌표와 크기를 확인하세요. 최대 12개까지 등록할 수 있어요.'))

    def public(self, now, joints):
        self.expire(now)
        reason = self.reason(now)
        arm, frames = [], []
        if joints:
            arm, front, left, up = frame(joints, self.settings.yaw_sign)
            frames = display_frames(joints, self.settings.yaw_sign, self.screen_zero, arm, front, left, up)
        fresh = reason not in ('off', 'waiting', 'stale')
        return dict(enabled=self.enabled, guard=self.guard, held=bool(self.held), reason=reason, saved=self.saved, loaded=self.loaded,
                    stop=self.stop if self.held else None, timing=self.timing,
                    gaps=self.gaps, last_gap=self.last_gap, rejects=self.rejects, rejected=self.rejected,
                    elapsed_ms=round((now-self.at)*1000) if self.at is not None else None,
                    ready=self.ready(now), version=self.version, cm=self.cm if fresh else 0,
                    near=fresh and self.near, approach=fresh and self.approach, observer=self.observer,
                    cells=self.cells, boxes=self.boxes.copy(), points=[p for _, p in self.points],
                    arm=[[round(x) for x in point] for point in arm], frames=frames, scanning=self.scanning,
                    phase=self.phase, outcome=self.outcome, features=self.tracks if self.scanning else self.peak, samples=self.samples,
                    receiving=self.scanning and self.scan_at is not None and now-self.scan_at < FRESH,
                    level=not (self.phase == 'manual' and self.portrait) and (not joints or abs(joints['gripper']-self.screen_zero) <= 5),
                    landmarks=list(self.landmarks.values()), coverage=self.coverage.copy())


def blocked(start, end, yaw_sign, boxes, visit=None):
    if not start or any(not isfinite(v) for v in (*start.values(), *end.values())):
        return True
    span = max(abs(end[k]-start[k]) for k in end if k != 'gripper')
    if span > 360:
        return True
    steps = max(1, ceil(span/2))
    exclusions = [(r, [b[k]-b[d]/2-r for k, d in zip('xyz', 'wdh')], [b[k]+b[d]/2+r for k, d in zip('xyz', 'wdh')])
                  for b in boxes for r in (48, 135)]
    for i in range(steps+1):
        joints = {k: start[k]+(v-start[k])*i/steps for k, v in end.items()}
        arm = geometry(joints, yaw_sign)
        if visit is not None:
            visit(joints)
        # The phone envelope includes portrait rotation. The base plate is z=0.
        if arm[-1][2] < 135 or any(p[2] < 42 for p in arm[2:]):
            return True
        if arm[-1][2] < 200 and dist(arm[-1], arm[1]) < 160:
            return True
        for radius, lo, hi in exclusions:
            if radius == 135:
                if intersects(arm[-2], arm[-1], lo, hi):
                    return True
            elif any(intersects(a, b, lo, hi) for a, b in zip(arm, arm[1:-1])):
                return True
    return False
