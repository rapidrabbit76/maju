"""웹 콘솔에서 하는 캘리브레이션. 힘을 뺀 채 1~4번을 끝까지 움직여 범위를 재고, 5번과 6번은 기준 자세로 정한다."""
import json
import shutil
import time

from .i18n import tr
from .motors import NAMES

# 손으로 끝까지 움직였을 때 나와야 하는 폭(도). 한쪽만 움직이고 끝내는 것을 막는다.
NEED = dict(shoulder_pan=190, shoulder_lift=185, elbow_flex=165, wrist_flex=170)
MOST = 300
HALF, QUARTER = 2047, 1024


class Calibrator:
    def __init__(self, open_raw, path):
        """open_raw는 값을 확인하지 않고 모터만 여는 함수다."""
        self.open_raw, self.path = open_raw, path
        self.motors, self.step, self.old, self.low, self.high, self.now = None, 'idle', None, {}, {}, {}
        self.touched = False

    def begin(self):
        self.motors = self.open_raw()
        try:
            self.motors.disable()
            self.old = self.motors.read_calibration()
            if self.path.exists():
                shutil.copy2(self.path, self.path.with_name(f'{self.path.stem}.{time.strftime("%Y%m%d-%H%M%S")}.bak'))
        except Exception:
            self._shut()
            raise
        self.step, self.touched, self.low, self.high = 'center', False, {}, {}

    def center(self):
        """정면을 보고 가로로 든 자세. 이 자리를 모든 모터의 가운데(2047)로 둔다."""
        self._need('center')
        self.touched = True
        self.offsets = self.motors.set_center()
        time.sleep(.1)
        self.now = self.motors.raw()
        if any(abs(v-HALF) > 60 for v in self.now.values()):
            raise ValueError(tr('가운데를 정하는 동안 팔이 움직였어요. 가만히 두고 다시 눌러 주세요'))
        self.low, self.high = dict(self.now), dict(self.now)
        self.step = 'range'

    def look(self):
        if self.step != 'range':
            return
        self.now = self.motors.raw()
        for n, v in self.now.items():
            self.low[n], self.high[n] = min(self.low[n], v), max(self.high[n], v)

    def spans(self):
        return {n: round((self.high.get(n, 0)-self.low.get(n, 0))*360/4096) for n in NEED}

    def finish(self):
        self._need('range')
        for n, span in self.spans().items():
            if span < NEED[n]:
                raise ValueError(tr('{0}번을 양쪽 끝까지 더 움직여 주세요 ({1}° / {2}°)', NAMES.index(n)+1, span, NEED[n]))
            if span > MOST or self.low[n] < 20 or self.high[n] > 4075:
                raise ValueError(tr('{0}번 값이 한 바퀴를 넘었어요. 취소하고 가운데 자세부터 다시 해 주세요', NAMES.index(n)+1))
        ranges = {n: (self.low[n], self.high[n]) for n in NEED} | dict(
            wrist_roll=(HALF-QUARTER, HALF+QUARTER), gripper=(HALF, HALF+QUARTER-1))
        found = {n: dict(id=i, drive_mode=0, homing_offset=int(self.offsets[n]), range_min=int(ranges[n][0]), range_max=int(ranges[n][1]))
                 for i, n in enumerate(NAMES, 1)}
        self.motors.write_calibration(found)
        if self.motors.read_calibration() != found:
            raise ValueError(tr('모터에 값이 제대로 적히지 않았어요. 다시 눌러 주세요'))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(found, indent=4))
        temp.replace(self.path)
        moved = {n: self._shift(n, found) for n in NAMES}
        self._shut()
        self.step = 'done'
        return moved

    def _shift(self, name, found):
        """예전 0도와 새 0도가 실제로 몇 도 차이 나는지."""
        zero = [(c[name]['range_min']+c[name]['range_max'])/2+c[name]['homing_offset'] for c in (self.old, found)]
        return round(((zero[1]-zero[0]+2048) % 4096-2048)*360/4096)

    def cancel(self):
        """모터에 적혀 있던 예전 값으로 되돌린다."""
        if self.motors:
            try:
                if self.old and self.touched:
                    self.motors.write_calibration(self.old)
            finally:
                self._shut()
        self.step = 'idle'

    def restore(self):
        """저장된 값을 모터에 다시 적는다. 도중에 꺼져서 모터와 파일이 달라졌을 때 쓴다."""
        values = json.loads(self.path.read_text())
        motors = self.open_raw()
        try:
            motors.disable()
            motors.write_calibration(values)
            if motors.read_calibration() != values:
                raise ValueError(tr('모터에 값이 제대로 적히지 않았어요'))
        finally:
            motors.close()

    def _need(self, step):
        if self.step != step:
            raise ValueError(tr('순서가 맞지 않아요. 취소하고 처음부터 해 주세요'))

    def _shut(self):
        if self.motors:
            self.motors.close()
            self.motors = None

    def state(self):
        return dict(step=self.step, saved=self.path.exists(), joints=[dict(name=n, span=s, need=NEED[n]) for n, s in self.spans().items()])
