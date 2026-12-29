"""직접 만든 얼굴. 값 몇 개로 이루어져서 글로 복사해 나눌 수 있다."""
import json
import math
import re
import secrets

from .i18n import tr

# 이름: (가장 작은 값, 가장 큰 값, 기본값). 길이는 눈 너비에 대한 비율이다.
RANGES = dict(wide=(.5, 1.6, .96), tall=(.4, 1.7, 1.22), corner=(0, .5, .36), gap=(.8, 1.7, 1.12), tilt=(-.35, .35, 0), pupil=(0, .7, 0))
COLORS = dict(color='#f0eefb', dark='#17161d')
CHOICES = dict(brow=('none', 'soft', 'bold'), mouth=('none', 'smile', 'flat', 'cat', 'open'))
FLAGS = dict(shine=False, cheeks=False)
MOST = 20


def clean(face):
    """모르는 값은 버리고 범위를 벗어난 값은 가까운 값으로 맞춘다."""
    if not isinstance(face, dict):
        raise ValueError(tr('얼굴 코드가 아니에요'))
    name = ' '.join(str(face.get('name') or '').split())[:20]
    if not name:
        raise ValueError(tr('얼굴 이름을 적어 주세요'))
    made = dict(name=name)
    for k, (low, high, usual) in RANGES.items():
        v = face.get(k, usual)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(tr('얼굴 코드가 아니에요'))
        made[k] = round(min(max(float(v), low), high), 3)
    for k, usual in COLORS.items():
        v = str(face.get(k, usual)).lower()
        if not re.fullmatch('#[0-9a-f]{6}', v):
            raise ValueError(tr('색은 #ffd34f처럼 적어 주세요'))
        made[k] = v
    for k, options in CHOICES.items():
        made[k] = face.get(k) if face.get(k) in options else 'none'
    for k, usual in FLAGS.items():
        made[k] = bool(face.get(k, usual))
    return made


def read(code):
    """나눠 받은 얼굴 코드."""
    try:
        return clean(json.loads(str(code)[:4000]))
    except (ValueError, RecursionError) as e:
        raise ValueError(str(e) if not isinstance(e, json.JSONDecodeError) else tr('얼굴 코드가 아니에요')) from None


def put(faces, face, key=''):
    """새로 넣거나 고친 목록과 그 얼굴의 열쇠."""
    made = clean(face)
    if key and any(f['id'] == key for f in faces):
        return [made | dict(id=key) if f['id'] == key else f for f in faces], key
    if len(faces) >= MOST:
        raise ValueError(tr('얼굴은 {0}개까지 만들 수 있어요', MOST))
    key = 'my-'+secrets.token_hex(3)
    return [*faces, made | dict(id=key)], key
