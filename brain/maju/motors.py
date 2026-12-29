"""SO-101 모터 6개. 위치는 캘리브레이션 범위의 가운데를 0으로 둔 각도다."""
import json
import math
from pathlib import Path
import time

from .i18n import tr

CALIBRATION = Path.home()/'.cache/huggingface/lerobot/calibration/robots/so_follower/maju_head.json'
if not CALIBRATION.exists() and CALIBRATION.with_name('dumdum_head.json').is_file():
    CALIBRATION = CALIBRATION.with_name('dumdum_head.json')
NAMES = ('shoulder_pan', 'shoulder_lift', 'elbow_flex', 'wrist_flex', 'wrist_roll', 'gripper')
TORQUE = dict.fromkeys(NAMES, 600) | dict(wrist_roll=400, gripper=400)


class NeedsCalibration(ValueError):
    pass


class MotorCheckFailed(ConnectionError):
    def __init__(self, replies):
        self.replies = replies
        missing = [str(i) for i, ok in enumerate(replies, 1) if ok is False]
        if len(missing) == len(NAMES):
            note = tr('USB 보드는 보이지만 모터 6개가 모두 응답하지 않아요. 12V 전원과 보드에서 1번 모터로 가는 선을 확인하세요.')
        elif missing:
            note = tr('응답이 없는 모터 번호: {0}. 팔을 받치고 전원을 끈 뒤 연결선을 확인하세요.', ', '.join(missing))
        else:
            note = tr('모터 확인에 실패했어요. 기종과 펌웨어를 확인하세요.')
        super().__init__(note)


# 서보 보드가 쓰는 USB 칩(WCH CH340, CH343 등). 다른 직렬 장치에 모터 명령을 보내지 않으려고 이것만 본다.
MAKER = 0x1a86


def boards():
    """꽂혀 있는 서보 보드 후보. 열쇠는 다시 꽂아도 같은 USB 일련번호다."""
    from serial.tools import list_ports
    found = [p for p in list_ports.comports() if p.vid == MAKER]
    return [dict(key=p.serial_number or p.location or p.device, port=p.device) for p in found]


def port_of(wanted=''):
    found = boards()
    if wanted:
        found = [b for b in found if b['key'] == wanted]
    if not found:
        raise ConnectionError(tr('팔을 찾지 못했어요. USB와 12V를 확인하세요'))
    if len(found) > 1:
        raise ConnectionError(tr('팔로 보이는 장치가 여러 개예요. 콘솔의 기기와 연결에서 골라 주세요'))
    return found[0]['port']


class Motors:
    def __init__(self, check=True, board=''):
        from lerobot.motors import Motor, MotorNormMode, SerialMotorsBus
        port = port_of(board)
        if check and not CALIBRATION.exists():
            raise NeedsCalibration(tr('캘리브레이션 값이 없어요'))
        self.cal = json.loads(CALIBRATION.read_text()) if check else {}
        self.mid = {n: (c['range_min']+c['range_max'])/2 for n, c in self.cal.items()}
        # LeRobot closes the port on a failed handshake. Keep the original replies without reopening it.
        replies = [None]*len(NAMES)

        class ServoBus(SerialMotorsBus):
            def ping(self, motor, num_retry=0):
                model = super().ping(motor, num_retry)
                if isinstance(motor, int) and 1 <= motor <= len(replies):
                    replies[motor-1] = model is not None
                return model

        self.bus = ServoBus(port=port, motors={
            n: Motor(i, 'sts3215', MotorNormMode.DEGREES) for i, n in enumerate(NAMES, 1)})
        try:
            self.bus.connect()
        except (RuntimeError, OSError) as e:
            if any(value is not None for value in replies):
                raise MotorCheckFailed(replies) from e
            raise ConnectionError(tr('USB 보드와 통신할 수 없어요. 다른 앱에서 포트를 사용 중인지 확인하세요.')) from e
        if not check:
            return
        try:
            for name, c in self.bus.read_calibration().items():
                saved = self.cal[name]
                if (c.homing_offset, c.range_min, c.range_max) != (
                        saved['homing_offset'], saved['range_min'], saved['range_max']):
                    raise NeedsCalibration(tr('{0}의 값이 저장된 캘리브레이션과 달라요', name))
        except BaseException:
            self.bus.disconnect(disable_torque=False)
            raise

    def _get(self, register, name):
        return int(self.bus.read(register, name, normalize=False, num_retry=5))

    def _set(self, register, name, value):
        self.bus.write(register, name, value, normalize=False, num_retry=5)

    def _all(self, register):
        return {n: int(v) for n, v in self.bus.sync_read(register, normalize=False, num_retry=3).items()}

    def raw(self):
        return self._all('Present_Position')

    def set_center(self):
        return {n: int(v) for n, v in self.bus.set_half_turn_homings().items()}

    def read_calibration(self):
        return {n: dict(id=c.id, drive_mode=c.drive_mode, homing_offset=c.homing_offset, range_min=c.range_min, range_max=c.range_max)
                for n, c in self.bus.read_calibration().items()}

    def write_calibration(self, values):
        from lerobot.motors import MotorCalibration
        self.bus.write_calibration({n: MotorCalibration(**v) for n, v in values.items()})

    def _hidden_turn(self, name):
        """서보가 RAM에 따로 세는 바퀴 수. 0이 아니면 목표 반대로 달아난다(lerobot #5324)."""
        lock, phase = self._get('Lock', name), self._get('Phase', name) & ~16
        self._set('Lock', name, 1)
        try:
            self._set('Phase', name, phase | 16)
            time.sleep(.05)
            extended = self._get('Present_Position', name)
        finally:
            self._set('Phase', name, phase)
            self._set('Lock', name, lock)
        time.sleep(.05)
        return round((extended-self._get('Present_Position', name))/4096)

    def read(self):
        return {n: (v-self.mid[n])*360/4096 for n, v in self._all('Present_Position').items()}

    def limits(self, name):
        c = self.cal[name]
        return tuple((c[k]-self.mid[name])*360/4096 for k in ('range_min', 'range_max'))

    def write(self, goal):
        ticks = {}
        for name, value in goal.items():
            c = self.cal[name]
            ticks[name] = round(min(max(self.mid[name]+value*4096/360, c['range_min']+2), c['range_max']-2))
        self.bus.sync_write('Goal_Position', ticks, normalize=False, num_retry=3)

    def enable(self):
        """지금 자세를 목표로 넣은 뒤 힘을 켠다. 켜는 순간 튀지 않게 한다."""
        self._prepare(NAMES)
        return self.engage()

    def prepare_each(self):
        for name in NAMES:
            self._prepare([name])
            yield name

    def engage(self):
        here = self.read()
        self.write(here)
        time.sleep(.05)
        self.bus.enable_torque(num_retry=3)
        return here

    def rescue(self):
        """USB만 빠졌던 팔은 힘이 켜진 채 서 있다. 그 자세를 그대로 붙잡고 돌려준다. 힘이 다 꺼져 있으면 None."""
        on = {n for n, v in self._all('Torque_Enable').items() if v}
        if not on:
            return None
        # 힘이 켜진 모터의 설정을 건드리면 움찔할 수 있어 꺼진 것만 준비한다.
        self._prepare([n for n in NAMES if n not in on])
        return self.engage()

    def _prepare(self, names):
        for name in names:
            if self._hidden_turn(name):
                self.bus.disable_torque(name, num_retry=5)
                self._set('Lock', name, 1)
                for mode in (1, 0):
                    self._set('Operating_Mode', name, mode)
                    time.sleep(.1)
                if self._hidden_turn(name):
                    raise RuntimeError(tr('{0}의 바퀴 수가 지워지지 않아요. 12V를 뺐다가 꽂으세요', name))
            self._set('Torque_Limit', name, TORQUE[name])

    def disable(self):
        self.bus.disable_torque(num_retry=5)

    def relaxed(self):
        return self._all('Torque_Enable') == dict.fromkeys(NAMES, 0)

    def health(self):
        return dict(temperature=self._all('Present_Temperature'),
                    load={n: round(abs(v)/10) for n, v in self._all('Present_Load').items()},
                    voltage=self._all('Present_Voltage')['shoulder_pan']/10,
                    current=round(sum(abs(v) for v in self._all('Present_Current').values())*.0065, 2))

    def close(self, relax=True):
        self.bus.disconnect(disable_torque=relax)


class FakeMotors:
    """목표를 조금 늦게 따라가는 시험용 모터. stuck에 넣은 모터는 움직이지 않는다."""

    def __init__(self):
        self.pos = dict(shoulder_pan=-2.5, shoulder_lift=-107.6, elbow_flex=96.2, wrist_flex=-57.2,
                        wrist_roll=-1.3, gripper=-44.7)
        self.goal = dict(self.pos)
        self.on = False
        self.stuck, self.away = set(), set()
        self.temperature = 30
        self.broken = False

    def read(self):
        if self.broken:
            raise ConnectionError(tr('끊김'))
        if self.on:
            for name, goal in self.goal.items():
                if name in self.away:
                    self.pos[name] -= 2 if goal >= self.pos[name] else -2
                elif name not in self.stuck:
                    self.pos[name] += (goal-self.pos[name])*.6
        return dict(self.pos)

    def limits(self, name):
        return dict(wrist_roll=(-90, 90), gripper=(-45, 45)).get(name, (-103, 103))

    def write(self, goal):
        if self.broken:
            raise ConnectionError(tr('끊김'))
        self.goal.update(goal)

    def enable(self):
        self.goal = dict(self.pos)
        self.on = True
        return dict(self.pos)

    def prepare_each(self):
        return iter(())

    def engage(self):
        return self.enable()

    def disable(self):
        self.on = False

    def relaxed(self):
        return not self.on and not self.broken

    def health(self):
        return dict(temperature=dict.fromkeys(NAMES, self.temperature), load=dict.fromkeys(NAMES, 5), voltage=12.0, current=.5)

    def rescue(self):
        if not self.on:
            return None
        self.goal = dict(self.pos)
        return dict(self.pos)

    def close(self, relax=True):
        self.on = self.on and not relax


class FakeRaw:
    """캘리브레이션 화면을 팔 없이 시험하는 모터. 가운데를 정하면 스스로 양쪽 끝까지 움직인다."""
    REACH = dict(shoulder_pan=116, shoulder_lift=110, elbow_flex=96, wrist_flex=103, wrist_roll=2, gripper=1)

    def __init__(self):
        self.cal = {n: dict(id=i, drive_mode=0, homing_offset=0, range_min=700, range_max=3400) for i, n in enumerate(NAMES, 1)}
        self.on, self.began, self.closed = True, None, False

    def raw(self):
        t = 0 if self.began is None else time.monotonic()-self.began
        return {n: round(2047+(math.sin(t*.9) if t > .3 else 0)*r*4096/360) for n, r in self.REACH.items()}

    def set_center(self):
        self.began = time.monotonic()
        for c in self.cal.values():
            c['homing_offset'] = 100
        return dict.fromkeys(NAMES, 100)

    def read_calibration(self):
        return {n: dict(c) for n, c in self.cal.items()}

    def write_calibration(self, values):
        self.cal = {n: dict(c) for n, c in values.items()}

    def disable(self):
        self.on = False

    def close(self):
        self.closed = True
