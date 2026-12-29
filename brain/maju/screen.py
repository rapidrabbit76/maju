"""에이전트가 폰에 띄우는 화면. 블록을 확인하고, 띄운 화면을 기억하고, 누른 단추를 전한다."""
import asyncio
import base64
import binascii
from collections import deque
import io
import math
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .i18n import tr
from .tasks import hide

KINDS = ('text', 'number', 'list', 'table', 'progress', 'chart', 'image', 'buttons')
MANY, KEEP = 12, 5
BACK = (24, 23, 30)


def words(value, limit, what):
    """넘치면 자르지 않고 알려준다. 에이전트가 줄여서 다시 보낼 수 있다."""
    if isinstance(value, (dict, list)) or value is None:
        raise ValueError(tr('{0}에는 글이 필요하다', what))
    text = hide(str(value)).strip()
    if len(text) > limit:
        raise ValueError(tr('{0}은(는) {1}자까지다. 지금 {2}자', what, limit, len(text)))
    return text


def some(value, limit, what):
    if not isinstance(value, list) or not 1 <= len(value) <= limit:
        raise ValueError(tr('{0}은(는) 1개에서 {1}개까지다', what, limit))
    return value


def number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(tr('{0}에는 숫자가 필요하다', what))
    return value


def picture(source):
    """이 Mac의 그림 파일이나 data 주소를 폰에 맞게 줄인다."""
    source = str(source or '')
    try:
        if source.startswith('data:image/') and ';base64,' in source:
            raw = base64.b64decode(source.split(',', 1)[1], validate=True)
        elif '://' in source or source.startswith('data:'):
            raise ValueError(tr('그림은 이 Mac의 파일 경로나 data:image 주소로만 받는다. 먼저 내려받아라'))
        else:
            path = Path(source).expanduser()
            if not path.is_absolute() or not path.is_file():
                raise ValueError(tr('그림 파일이 없다(전체 경로로 적어라): {0}', source[:120]))
            if path.stat().st_size > 30_000_000:
                raise ValueError(tr('그림은 30MB까지다'))
            raw = path.read_bytes()
        with Image.open(io.BytesIO(raw)) as image:
            if image.width*image.height > 60_000_000:
                raise ValueError(tr('그림이 너무 크다'))
            image.draft('RGB', (1080, 1080))
            image = image.convert('RGBA')
            image.thumbnail((1080, 1080))
            flat = Image.new('RGB', image.size, BACK)
            flat.paste(image, mask=image.getchannel('A'))
    except (UnidentifiedImageError, Image.DecompressionBombError, binascii.Error, OSError) as e:
        raise ValueError(tr('그림을 읽지 못했다: {0}', type(e).__name__)) from e
    out = io.BytesIO()
    flat.save(out, 'JPEG', quality=82)
    return dict(data=base64.b64encode(out.getvalue()).decode(), width=flat.width, height=flat.height)


def block(b):
    kind = b.get('type') if isinstance(b, dict) else None
    if kind == 'text':
        return dict(type=kind, text=words(b.get('text'), 600, 'text'))
    if kind == 'number':
        return dict(type=kind, value=words(b.get('value'), 12, tr('number의 value')), label=words(b.get('label', ''), 40, 'label'))
    if kind == 'list':
        return dict(type=kind, items=[words(x, 120, tr('list 한 줄')) for x in some(b.get('items'), 14, tr('list의 items'))])
    if kind == 'table':
        rows = [[words(c, 40, tr('table 한 칸')) for c in some(r, 4, tr('table 한 줄의 칸'))] for r in some(b.get('rows'), 12, tr('table의 rows'))]
        wide = max(map(len, rows))
        return dict(type=kind, rows=[r+['']*(wide-len(r)) for r in rows])
    if kind == 'progress':
        return dict(type=kind, value=min(max(float(number(b.get('value'), tr('progress의 value'))), 0), 100), label=words(b.get('label', ''), 60, 'label'))
    if kind == 'chart':
        values = [float(number(v, tr('chart의 values'))) for v in some(b.get('values'), 60, tr('chart의 values'))]
        labels = [words(x, 12, tr('chart의 labels')) for x in b.get('labels') or []]
        if labels and len(labels) != len(values):
            raise ValueError(tr('chart의 labels는 values와 개수가 같아야 한다'))
        shape = b.get('style', 'line')
        if shape not in ('line', 'bar'):
            raise ValueError(tr('chart의 style은 line이나 bar다'))
        return dict(type=kind, style=shape, values=values, labels=labels, label=words(b.get('label', ''), 40, 'label'))
    if kind == 'image':
        return dict(type=kind, **picture(b.get('source')))
    if kind == 'buttons':
        items = [words(x, 16, tr('단추')) for x in some(b.get('items'), 4, tr('buttons의 items'))]
        if len(set(items)) != len(items) or not all(items):
            raise ValueError(tr('단추 글은 비어 있거나 서로 같으면 안 된다'))
        return dict(type=kind, items=items)
    raise ValueError(tr('없는 블록: {0}. 쓸 수 있는 것: {1}', kind, ", ".join(KINDS)))


def clean(blocks):
    done = [block(b) for b in some(blocks, MANY, 'blocks')]
    if sum(b['type'] == 'buttons' for b in done) > 1 or sum(b['type'] == 'image' for b in done) > 3:
        raise ValueError(tr('buttons는 하나, image는 셋까지다'))
    return done


def tall(blocks):
    """가로 화면에서 스크롤해야 할 만큼 길면 세로가 낫다."""
    rows = 0
    for b in blocks:
        rows += dict(number=2.5, progress=1.5, chart=3.5, buttons=1.5).get(b['type'], 0)
        if b['type'] == 'text':
            rows += sum(math.ceil(max(len(line), 1)/24) for line in b['text'].splitlines())
        elif b['type'] in ('list', 'table'):
            rows += len(b.get('items') or b['rows'])
        elif b['type'] == 'image':
            rows += 3 if b['width'] > b['height']*1.3 else 8
    return rows > 7


def stay(blocks, asked, usual):
    """몇 초 뒤에 닫을지. 0이면 닫을 때까지 둔다. 사람이 정한 시간(usual)이 먼저다."""
    if not usual:
        return asked
    if any(b['type'] == 'progress' and b['value'] < 100 for b in blocks):
        # 하는 중인 일은 다음 소식이 올 때까지 둔다. 소식이 끊기면 닫는다.
        return asked or max(usual, 600)
    return min(asked or usual, usual)


class Screens:
    """맨 나중에 새로 띄운 화면이 보인다. 고쳐 보낸 화면은 제자리에서 바뀐다."""

    def __init__(self, changed, loose):
        # changed()는 보이는 화면이 바뀌었을 때, loose(화면, 단추)는 아무도 기다리지 않는 단추를 눌렀을 때 부른다.
        self.changed, self.loose, self.items = changed, loose, {}

    @property
    def top(self):
        return next(reversed(self.items.values()), None)

    def find(self, key):
        return next((s for s in self.items.values() if s['key'] == key), None)

    async def put(self, who, by, name, title, blocks, seconds, layout):
        """그사이 눌린 단추를 돌려준다."""
        old = self.items.get((who, name))
        s = old or dict(key=f'{who}/{name}', who=who, name=name, pressed=deque(maxlen=8), news=asyncio.Condition(), waiting=0, timer=None, open=True)
        s.update(by=by, title=title, blocks=blocks, upright=layout == 'portrait' or layout == 'auto' and tall(blocks))
        if s['timer']:
            s['timer'].cancel()
        s['timer'] = asyncio.get_running_loop().call_later(seconds, self._expire, who, name) if seconds else None
        self.items[who, name] = s
        while len(self.items) > KEEP:
            await self._drop(next(iter(self.items)))
        pressed = [] if s['waiting'] else list(s['pressed'])
        if pressed:
            s['pressed'].clear()
        await self.changed()
        return pressed

    def _expire(self, who, name):
        s = self.items.get((who, name))
        if s and s['waiting']:
            # 답을 기다리는 동안에는 닫지 않는다.
            s['timer'] = asyncio.get_running_loop().call_later(5, self._expire, who, name)
            return
        self.last = asyncio.ensure_future(self.close(who, name))

    async def _drop(self, key):
        s = self.items.pop(key, None)
        if s:
            if s['timer']:
                s['timer'].cancel()
            s['open'] = False
            async with s['news']:
                s['news'].notify_all()
        return s

    async def close(self, who, name=None):
        """이름이 없으면 그 에이전트가 띄운 것을 모두 닫는다."""
        gone = [await self._drop(k) for k in list(self.items) if k[0] == who and name in (None, k[1])]
        if gone:
            await self.changed()
        return len(gone)

    async def shut(self, key):
        """사람이 폰에서 닫았다."""
        s = self.find(key)
        if s:
            await self.close(s['who'], s['name'])

    async def press(self, key, label):
        s = self.find(key)
        if not s or not any(label in b['items'] for b in s['blocks'] if b['type'] == 'buttons'):
            return
        if not s['waiting'] and await self.loose(s, label):
            return
        s['pressed'].append(label)
        async with s['news']:
            s['news'].notify_all()

    async def wait(self, who, name, seconds):
        """누른 단추를, 닫혔으면 False를, 아직이면 None을 준다."""
        s = self.items.get((who, name))
        if not s:
            raise ValueError(tr('"{0}" 화면이 없다. 닫혔거나 띄운 적이 없다', name))
        s['waiting'] += 1
        try:
            async with s['news']:
                await asyncio.wait_for(s['news'].wait_for(lambda: s['pressed'] or not s['open']), seconds)
            return s['pressed'].popleft() if s['pressed'] else False
        except asyncio.TimeoutError:
            return None
        finally:
            s['waiting'] -= 1
