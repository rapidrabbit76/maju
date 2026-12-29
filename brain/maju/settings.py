"""사용자가 바꾸는 값. 범위를 벗어난 값은 가까운 허용값으로 맞춘다."""
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
import json
import os
import re
from pathlib import Path

from .faces import clean
from .packs import KEY
from .space import MAX_BOXES, box_valid
from .storage import read_private, write_private
from .i18n import LANGUAGES, NAMES, OLD_NAMES, current, tr, use

DATA = Path(os.environ.get('MAJU_DATA') or Path(__file__).resolve().parent.parent/'data')


PERSONA = ('너는 책상 위에 사는 작은 로봇이다. 다정하고 장난기가 있지만 말은 짧다. '
           '한국어 반말로 친구처럼 말한다.')
RANGES = dict(yaw_range=(10, 80), pan_range=(0, 90), rise=(0, 125), pitch_range=(5, 75), speed=(10, 120), stand_speed=(8, 45), lie_speed=(8, 35), talk_minutes=(0, 240),
              subtitle_size=(16, 48), subtitle_opacity=(0, 100), screen_seconds=(0, 300), beep=(0, 100), voice_volume=(0, 100), speech_speed=(70, 150), startle=(0, 100), dark_lux=(0, 50))
CHOICES = dict(screen=('auto', 'landscape', 'portrait'), face=('round', 'dot', 'line', 'cat', 'big'),
               voice=('beep', 'supertonic', 'qwen', 'yuna', 'elevenlabs'),
               super_voice=('F1', 'F2', 'F3', 'F4', 'F5', 'M1', 'M2', 'M3', 'M4', 'M5'),
               qwen_voice=('sohee', 'vivian', 'serena', 'ono_anna', 'ryan', 'aiden', 'eric', 'dylan'),
               eleven_model=('auto', 'eleven_v4_turbo', 'eleven_v4', 'eleven_flash_v2_5'),
               language=('auto', *LANGUAGES), brain=('builtin', 'claude', 'codex', 'opencode', 'acp'), agent_access=('ask', 'own'),
               stt=('local-0.6b', 'local-1.7b', 'elevenlabs'))


@dataclass
class Settings:
    model: str = ''
    language: str = 'auto'
    persona: str = PERSONA
    names: list = field(default_factory=lambda: [NAMES[current()]])
    talk_minutes: float = 10
    quiet_hours: bool = False
    quiet_start: str = '22:00'
    quiet_end: str = '07:00'
    brain: str = 'builtin'
    agent_command: str = ''
    agent_model: str = ''
    agent_folder: str = ''
    agent_access: str = 'ask'
    agent_resume: bool = False
    stt: str = 'local-0.6b'
    auto_listen: bool = True
    screen: str = 'auto'
    face: str = 'round'
    faces: list = field(default_factory=list)
    subtitles: bool = True
    subtitle_size: float = 28
    subtitle_background: str = '#000000'
    subtitle_opacity: float = 80
    screen_seconds: float = 30
    beep: float = 50
    voice: str = 'beep'
    super_voice: str = 'F1'
    qwen_voice: str = 'sohee'
    voice_id: str = 'EXAVITQu4vr4xnSDxMaL'
    eleven_model: str = 'auto'
    speech_speed: float = 100
    barge: bool = True
    gaze: bool = True
    memory: bool = True
    learn_directions: bool = True
    nudge: bool = False
    voice_volume: float = 80
    follow: bool = True
    speed: float = 75
    stand_speed: float = 20
    lie_speed: float = 12
    yaw_range: float = 60
    pan_range: float = 45
    rise: float = 100
    pitch_range: float = 70
    sharp: bool = False
    touch: bool = True
    proximity: bool = True
    light: bool = True
    dark_lux: float = 3
    motion: bool = True
    startle: float = 0
    allow_move: bool = True
    allow_web: bool = True
    allow_change: bool = True
    allow_tasks: bool = True
    allow_look: bool = True
    board: bool = True
    board_say: bool = False
    board_opencode: bool = False
    air: bool = False
    space_enabled: bool = False
    space_guard: bool = False
    space_observer: bool = False
    space_boxes: list = field(default_factory=list)
    city: str = ''
    projects: list = field(default_factory=list)
    agent: str = ''
    yaw_sign: int = -1
    pitch_sign: int = 1
    signs_checked: bool = False
    phone_serial: str = ''
    arm_board: str = ''
    onboarded: bool = False

    @property
    def remembers_directions(self):
        return self.memory and self.follow and self.learn_directions

    def is_quiet(self, now=None):
        if not self.quiet_hours:
            return False
        minute = (now or datetime.now()).strftime('%H:%M')
        if self.quiet_start > self.quiet_end:
            return minute >= self.quiet_start or minute < self.quiet_end
        return self.quiet_start <= minute < self.quiet_end

    def update(self, values):
        for key in ('quiet_start', 'quiet_end'):
            if key in values and not (isinstance(values[key], str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', values[key])):
                raise ValueError(tr('시간은 23:00처럼 입력하세요.'))
        types = {f.name: f.type for f in fields(self)}
        for name, value in values.items():
            if name not in types:
                raise ValueError(tr('모르는 설정: {0}', name))
            kind = types[name]
            if kind is float:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(tr('{0}에는 숫자가 필요해요', name))
                low, high = RANGES[name]
                value = min(max(float(value), low), high)
            elif not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
                raise ValueError(tr('{0} 값의 종류가 달라요', name))
            if name == 'subtitle_background' and not re.fullmatch('#[0-9a-fA-F]{6}', value):
                raise ValueError(tr('색은 #ffd34f처럼 적어 주세요'))
            if name == 'city':
                value = value.strip()
            if name == 'names':
                value = clean_names(value)
            if name == 'space_boxes' and (len(value) > MAX_BOXES or not all(map(box_valid, value))):
                raise ValueError(tr('금지 영역의 좌표와 크기를 확인하세요. 최대 12개까지 등록할 수 있어요.'))
            if name == 'faces':
                value = [clean(f) | dict(id=str(f['id'])) for f in value]
            if name == 'face' and value in {f['id'] for f in values.get('faces', self.faces)}:
                self.face = value
                continue
            if name == 'face' and isinstance(value, str) and KEY.fullmatch(value):
                self.face = value
                continue
            if name in CHOICES and value not in CHOICES[name]:
                raise ValueError(tr('{0}에 쓸 수 없는 값: {1}', name, value))
            if name.endswith('_sign') and value not in (-1, 1):
                raise ValueError(tr('{0}은 1이나 -1이에요', name))
            setattr(self, name, value)

    def dump(self):
        return asdict(self)

    def location(self):
        return tr('. 사는 곳: {0}', self.city) if self.city else ''


def clean_names(names):
    """첫 이름이 스스로 부르는 이름이다."""
    names = list(dict.fromkeys(re.sub(r'\s+', ' ', str(n)).strip() for n in names))
    names = [n for n in names if n]
    if not 1 <= len(names) <= 5:
        raise ValueError(tr('이름은 1개에서 5개까지 쓸 수 있어요'))
    for n in names:
        if not re.fullmatch(tr(r'[가-힣ぁ-ゖァ-ヺー一-鿿A-Za-z0-9 ]{2,12}'), n):
            raise ValueError(tr('이름은 글자와 숫자 2~12자로 적어 주세요: {0}', n[:20]))
    return names


def load(path=DATA/'settings.json'):
    saved = json.loads(read_private(path)) if path.exists() else {}
    use(saved.get('language', 'auto'))
    settings = Settings()
    if saved:
        match saved.get('names'):
            case [str(name)] if name in OLD_NAMES:
                saved['names'] = [NAMES[OLD_NAMES[name]]]
        known = {f.name for f in fields(Settings)}
        # 만든 얼굴을 먼저 알아야 그 얼굴을 고를 수 있다.
        for k, v in sorted(saved.items(), key=lambda kv: kv[0] != 'faces'):
            try:
                if k in known:
                    settings.update({k: v})
            except ValueError:
                if k.startswith('space_'):
                    raise
                # 없어진 얼굴이나 목소리면 기본값으로 켠다.
                pass
    return settings


def save(settings, path=DATA/'settings.json'):
    write_private(path, json.dumps(settings.dump(), ensure_ascii=False, indent=2))
