"""그림으로 만든 얼굴 꾸러미. zip 하나에 face.json과 그림을 담는다. 규격은 docs/faces.md에 있다.

받은 zip은 그대로 쓰지 않는다. 그림을 다시 그려서 크기를 맞추고 필요한 것만 새 zip에 담아 둔다.
"""
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import re
import zipfile

from PIL import Image, UnidentifiedImageError

from .i18n import tr

FORMAT = 1
MOODS = ('neutral', 'happy', 'love', 'surprised', 'sad', 'angry', 'thinking', 'sleepy', 'excited', 'shy', 'dizzy', 'wink', 'bored', 'suspicious', 'proud', 'cry', 'hot', 'asleep')
PARTS = ('eye', 'right', 'pupil', 'closed', 'closed_right', 'mouth', 'talk')
# 이름: (가장 작은 값, 가장 큰 값, 기본값)
RANGES = dict(size=(.5, 1.8, 1), gap=(.7, 2, 1.12), gaze=(0, .4, .16))
KEY = re.compile('pack-[0-9a-f]{10}')
MOST, ZIP_MAX, FILES_MAX, OPEN_MAX = 20, 20_000_000, 80, 80_000_000
# 폰 메모리에 한꺼번에 올라가는 점의 수
PIXELS = 24_000_000


def number(given, name, low, high, usual):
    v = given.get(name, usual)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(tr('face.json의 {0}에는 숫자를 적어 주세요', name))
    return round(min(max(float(v), low), high), 3)


def color(given, name, usual):
    v = given.get(name, usual)
    if v is not None and not re.fullmatch('#[0-9a-fA-F]{6}', str(v)):
        raise ValueError(tr('face.json의 {0}은 #ffd34f처럼 적어 주세요', name))
    return v and str(v).lower()


def table(value, where):
    if not isinstance(value, dict):
        raise ValueError(tr('face.json의 {0}은 중괄호로 묶어 주세요', where))
    return value


class Reader:
    """zip 하나를 읽어 그림을 다듬는다."""

    def __init__(self, raw):
        if len(raw) > ZIP_MAX:
            raise ValueError(tr('zip은 20MB까지예요'))
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile:
            raise ValueError(tr('zip 파일이 아니에요')) from None
        files = [i for i in self.zip.infolist() if not i.is_dir() and not i.filename.startswith('__MACOSX/') and not Path(i.filename).name.startswith('.')]
        if len(files) > FILES_MAX or sum(i.file_size for i in files) > OPEN_MAX:
            raise ValueError(tr('파일은 {0}개, 압축을 풀어서 80MB까지예요', FILES_MAX))
        faces = [i.filename for i in files if Path(i.filename).name == 'face.json']
        if not faces:
            raise ValueError(tr('zip 안에 face.json이 없어요'))
        # 폴더째 압축해도 되게 face.json이 있는 자리를 기준으로 삼는다.
        self.root = min(faces, key=len)[:-len('face.json')]
        self.files = {i.filename[len(self.root):]: i for i in files if i.filename.startswith(self.root)}
        self.made, self.images, self.left = {}, {}, PIXELS

    def _open(self, info):
        try:
            with self.zip.open(info) as f:
                return f.read(OPEN_MAX)
        except (RuntimeError, zipfile.BadZipFile, NotImplementedError, OSError):
            raise ValueError(tr('{0}을 풀지 못했어요. 암호 없이 압축해 주세요', info.filename)) from None

    def manifest(self):
        info = self.files['face.json']
        if info.file_size > 200_000:
            raise ValueError(tr('face.json이 너무 커요'))
        try:
            return table(json.loads(self._open(info).decode('utf-8-sig')), 'face.json')
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as e:
            line = getattr(e, 'lineno', None)
            raise ValueError(tr('face.json {0}번째 줄을 읽지 못했어요. 쉼표와 따옴표를 확인해 주세요', line) if line else tr('face.json을 읽지 못했어요')) from None

    def image(self, name, most):
        """그림을 다듬고 새 이름을 돌려준다."""
        if not isinstance(name, str) or not name:
            raise ValueError(tr('그림 이름은 따옴표로 묶은 글이어야 해요'))
        if (name, most) in self.made:
            return self.made[name, most]
        if name not in self.files:
            raise ValueError(tr('{0} 파일이 zip 안에 없어요', name[:60]))
        try:
            with Image.open(io.BytesIO(self._open(self.files[name]))) as im:
                if im.format not in ('PNG', 'WEBP', 'JPEG'):
                    raise ValueError(tr('{0}: 그림은 PNG, WebP, JPEG만 돼요', name))
                if im.width*im.height > 40_000_000:
                    raise ValueError(tr('{0}: 그림이 너무 커요', name))
                im = im.convert('RGBA')
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
            raise ValueError(tr('{0}: 그림을 읽지 못했어요', name)) from None
        im.thumbnail((most, most), Image.LANCZOS)
        self.left -= im.width*im.height
        if self.left < 0:
            raise ValueError(tr('그림이 너무 많아요. 장면 수나 크기를 줄여 주세요'))
        out, key = io.BytesIO(), f'i{len(self.images)}.webp'
        im.save(out, 'WEBP', lossless=most < 1000, quality=90 if most >= 1000 else 80)
        self.images[key] = out.getvalue(), im.size
        self.made[name, most] = key
        return key

    def frames(self, value, where):
        names = value if isinstance(value, list) else [value]
        if not 1 <= len(names) <= 24:
            raise ValueError(tr('{0}의 장면은 1장부터 24장까지예요', where))
        return [self.image(n, 1600) for n in names]

    def look(self, given, where):
        """화면 전체 그림 하나."""
        given = given if isinstance(given, dict) else dict(image=given)
        if 'image' not in given:
            raise ValueError(tr('{0}에 image가 없어요', where))
        return dict(image=self.frames(given['image'], where), fps=number(given, 'fps', 1, 24, 8)) | {
            k: self.frames(given[k], where) for k in ('blink', 'talk') if given.get(k)}


def build(raw):
    """(다듬은 설명, 그림들). 잘못된 곳이 있으면 어디인지 알려준다."""
    r = Reader(raw)
    m = r.manifest()
    if m.get('maju', m.get('dumdum')) != FORMAT:
        raise ValueError(tr('face.json에 "maju": 1이 있어야 해요'))
    name = ' '.join(str(m.get('name') or '').split())[:20]
    if not name:
        raise ValueError(tr('face.json에 name을 적어 주세요'))
    if ('eyes' in m) == ('full' in m):
        raise ValueError(tr('face.json에는 eyes와 full 가운데 하나만 적어 주세요'))
    moods = table(m.get('moods', {}), 'moods')
    if unknown := [k for k in moods if k not in MOODS]:
        raise ValueError(tr('모르는 표정이에요: {0}', str(unknown[0])[:30]))
    made = dict(name=name, author=str(m.get('author') or '')[:60], back=color(m, 'background', '#000000'), tint=color(m, 'tint', '#f0eefb'))
    if m.get('backdrop'):
        made['backdrop'] = r.image(m['backdrop'], 1600)
    if 'full' in m:
        fit = m.get('fit', 'cover')
        if fit not in ('cover', 'contain'):
            raise ValueError(tr('fit은 cover나 contain이에요'))
        made |= dict(kind='full', fit=fit, moods=dict(neutral=r.look(m['full'], 'full')) | {k: r.look(v, k) for k, v in moods.items()})
    else:
        eyes = table(m['eyes'], 'eyes')
        if not eyes.get('eye'):
            raise ValueError(tr('eyes에 eye 그림이 있어야 해요'))
        parts = {k: r.image(eyes[k], 640) for k in PARTS if eyes.get(k)}
        w, h = r.images[parts['eye']][1]
        made |= dict(kind='eyes', parts=parts, ratio=round(min(max(w/h, .3), 3), 3), lids=eyes.get('lids') is not False,
                     moods={k: {p: r.image(v[p], 640) for p in PARTS if v.get(p)} for k, v in ((k, table(v, k)) for k, v in moods.items())},
                     sizes={k: list(size) for k, (_, size) in r.images.items()})
        made |= {k: number(eyes, k, *v) for k, v in RANGES.items()}
    return made, {k: data for k, (data, _) in r.images.items()}


class Packs:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.items = {}
        for path in sorted(self.folder.glob('pack-*.zip')) if self.folder.exists() else ():
            try:
                with zipfile.ZipFile(path) as z:
                    self.items[path.stem] = json.loads(z.read('face.json'))
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                continue

    def add(self, raw):
        made, images = build(raw)
        key = 'pack-'+hashlib.sha256(json.dumps(made, sort_keys=True).encode()+b''.join(images.values())).hexdigest()[:10]
        if key not in self.items and len(self.items) >= MOST:
            raise ValueError(tr('얼굴은 {0}개까지 만들 수 있어요', MOST))
        self.folder.mkdir(parents=True, exist_ok=True)
        temp = self.folder/(key+'.tmp')
        with zipfile.ZipFile(temp, 'w', zipfile.ZIP_STORED) as z:
            z.writestr('face.json', json.dumps(made, ensure_ascii=False))
            for name, data in images.items():
                z.writestr(name, data)
        temp.replace(self.folder/(key+'.zip'))
        self.items[key] = made
        return key

    def drop(self, key):
        if key in self.items:
            del self.items[key]
            (self.folder/(key+'.zip')).unlink(missing_ok=True)

    def path(self, key):
        return self.folder/(key+'.zip') if key in self.items else None

    def public(self):
        return [dict(id=k, name=v['name'], author=v['author'], kind=v['kind']) for k, v in self.items.items()]

    def whole(self, key):
        """콘솔에 그려 보일 설명과 그림."""
        with zipfile.ZipFile(self.folder/(key+'.zip')) as z:
            return dict(id=key, face=self.items[key], images={n: 'data:image/webp;base64,'+base64.b64encode(z.read(n)).decode() for n in z.namelist() if n != 'face.json'})
