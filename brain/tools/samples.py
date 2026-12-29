"""얼굴 견본, 플러그인 견본, 콘솔에서 여는 안내서를 만든다.

uv run python tools/samples.py
"""
import html
import io
import json
from pathlib import Path
import re
import zipfile

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent.parent
OUT = HERE/'maju/web/samples'
K = 2


def sheet(w, h, color=(0, 0, 0, 0)):
    im = Image.new('RGBA', (w*K, h*K), color)
    return im, ImageDraw.Draw(im)


def at(*xy):
    return tuple(round(v*K) for v in xy)


def small(im):
    return im.resize((im.width//K, im.height//K), Image.LANCZOS)


def pack(name, face, images):
    with zipfile.ZipFile(OUT/name, 'w', zipfile.ZIP_DEFLATED) as z:
        def put(path, data):
            z.writestr(zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        put('face.json', json.dumps(face, ensure_ascii=False, indent=2)+'\n')
        for file, im in images.items():
            raw = io.BytesIO()
            im.save(raw, 'PNG', optimize=True)
            put(file, raw.getvalue())


def heart(d, x, y, r, fill):
    d.ellipse(at(x-r, y-r*.8, x+r*.06, y+r*.26), fill)
    d.ellipse(at(x-r*.06, y-r*.8, x+r, y+r*.26), fill)
    d.ellipse(at(x-r*.3, y-r*.4, x+r*.3, y+r*.3), fill)
    d.polygon([at(x-r*.93, y+r*.02), at(x+r*.93, y+r*.02), at(x, y+r)], fill)


def eyes():
    amber, deep, ink = (255, 190, 74), (240, 128, 48), (44, 24, 22)
    eye, d = sheet(400, 460)
    d.ellipse(at(6, 6, 394, 454), deep)
    d.ellipse(at(22, 20, 378, 420), amber)
    glow, g = sheet(400, 460)
    g.ellipse(at(90, 230, 310, 430), (255, 236, 160, 190))
    eye.alpha_composite(Image.composite(glow.filter(ImageFilter.GaussianBlur(24*K)), Image.new('RGBA', eye.size), eye.getchannel('A')))
    pupil, d = sheet(200, 250)
    d.ellipse(at(4, 4, 196, 246), ink)
    d.ellipse(at(38, 36, 98, 104), 'white')
    d.ellipse(at(116, 150, 146, 184), (255, 255, 255, 220))
    closed, d = sheet(400, 180)
    d.arc(at(24, 30, 376, 300), 196, 344, amber, 34*K)
    mouth, d = sheet(180, 80)
    for x in (12, 88):
        d.arc(at(x, -24, x+80, 58), 12, 168, amber, 14*K)
    talk, d = sheet(180, 120)
    d.ellipse(at(48, 14, 132, 110), amber)
    d.ellipse(at(66, 56, 114, 104), (232, 92, 82))
    love, d = sheet(400, 400)
    heart(d, 200, 190, 180, (255, 96, 132))
    pack('eyes.zip', dict(maju=1, name='Cookie', author='Maju', background='#1a1210', tint='#ffbe4a',
                          eyes=dict(eye='eye.png', pupil='pupil.png', closed='closed.png', mouth='mouth.png', talk='talk.png', size=1, gap=1.15, gaze=.16),
                          moods=dict(love=dict(eye='love.png'))),
         {'eye.png': small(eye), 'pupil.png': small(pupil), 'closed.png': small(closed), 'mouth.png': small(mouth), 'talk.png': small(talk), 'love.png': small(love)})


def screen(draw, top=(18, 60, 74), low=(8, 22, 34)):
    w, h = 1560, 720
    im = Image.new('RGBA', (w*K, h*K))
    d = ImageDraw.Draw(im)
    for y in range(h*K):
        k = y/(h*K)
        d.line([(0, y), (w*K, y)], tuple(round(a+(b-a)*k) for a, b in zip(top, low)))
    lit, g = sheet(w, h)
    draw(g)
    halo = lit.filter(ImageFilter.GaussianBlur(26*K))
    im.alpha_composite(halo)
    im.alpha_composite(lit)
    d = ImageDraw.Draw(im, 'RGBA')
    for y in range(0, h*K, 8*K):
        d.rectangle((0, y, w*K, y+2*K), (0, 0, 0, 46))
    return small(im).convert('RGB')


def full():
    c, pink = (126, 255, 226), (255, 124, 168)
    left, right, y = 470, 1090, 290

    def both(f):
        for x in (left, right):
            f(x, 1 if x == right else -1)

    def mouth(d, kind):
        x, m = 780, 500
        if kind == 'flat':
            d.rounded_rectangle(at(x-70, m-9, x+70, m+9), 9*K, c)
        elif kind == 'smile':
            d.arc(at(x-100, m-120, x+100, m+50), 25, 155, c, 18*K)
        elif kind == 'frown':
            d.arc(at(x-90, m-10, x+90, m+150), 205, 335, c, 18*K)
        else:
            d.ellipse(at(x-58, m-kind, x+58, m+kind), c)

    def face(shape, lips, bob=0):
        def draw(d):
            both(lambda x, side: shape(d, x, y+bob, side))
            mouth(d, lips)
        return draw

    def open_(d, x, y, side):
        d.rounded_rectangle(at(x-105, y-140, x+105, y+140), 60*K, c)

    def shut(d, x, y, side):
        d.rounded_rectangle(at(x-110, y-10, x+110, y+12), 11*K, c)

    def glad(d, x, y, side):
        d.arc(at(x-120, y-70, x+120, y+170), 200, 340, c, 34*K)

    def sad(d, x, y, side):
        open_(d, x, y+20, side)
        d.polygon([at(x-130*side, y-160), at(x+130*side, y-160), at(x+130*side, y+40), at(x-130*side, y-90)], (0, 0, 0, 0))

    def wide(d, x, y, side):
        d.ellipse(at(x-130, y-150, x+130, y+150), c)
        d.ellipse(at(x-52, y-60, x+52, y+60), (10, 40, 50))

    def love(d, x, y, side):
        heart(d, x, y, 140, pink)

    def zzz(n):
        def draw(d):
            both(lambda x, side: d.arc(at(x-110, y-90, x+110, y+80), 20, 160, c, 22*K))
            for i in range(n):
                s, a, b = 34+16*i, 1240+70*i, 170-52*i
                d.line([at(a, b), at(a+s, b), at(a, b+s), at(a+s, b+s)], (*c, 210), 9*K, 'curve')
        return draw
    night = dict(top=(16, 24, 58), low=(6, 8, 22))
    images = {'idle-1.png': screen(face(open_, 'flat')), 'idle-2.png': screen(face(open_, 'flat', 7)), 'blink.png': screen(face(shut, 'flat')),
              'talk-1.png': screen(face(open_, 20)), 'talk-2.png': screen(face(open_, 46)), 'happy.png': screen(face(glad, 'smile')), 'sad.png': screen(face(sad, 'frown')),
              'surprised.png': screen(face(wide, 34)), 'love.png': screen(face(love, 'smile'), (74, 24, 58), (30, 8, 28)),
              'asleep-1.png': screen(zzz(1), **night), 'asleep-2.png': screen(zzz(2), **night), 'asleep-3.png': screen(zzz(3), **night)}
    talk = ['talk-1.png', 'talk-2.png']
    pack('full.zip', dict(maju=1, name='Retro TV', author='Maju', background='#081622', fit='cover',
                          full=dict(image=['idle-1.png', 'idle-2.png'], fps=1, blink='blink.png', talk=talk),
                          moods=dict(happy=dict(image='happy.png', talk=talk), sad='sad.png', surprised='surprised.png', love='love.png',
                                     asleep=dict(image=['asleep-1.png', 'asleep-2.png', 'asleep-3.png'], fps=1))), images)


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', text)
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1', text)


def guide(source, target, lang):
    """안내서에 쓰는 만큼의 마크다운만 바꾼다."""
    out, lines, i = [], source.read_text().splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            end = lines.index('```', i+1)
            out.append('<pre>'+html.escape('\n'.join(lines[i+1:end]))+'</pre>')
            i = end
        elif line.startswith('#'):
            n = len(line)-len(line.lstrip('#'))
            out.append(f'<h{n}>{inline(line[n:].strip())}</h{n}>')
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append([inline(c.strip()) for c in lines[i].strip('|').split('|')])
                i += 1
            head, body = rows[0], rows[2:]
            out.append('<table><tr>'+''.join(f'<th>{c}</th>' for c in head)+'</tr>'+''.join('<tr>'+''.join(f'<td>{c}</td>' for c in r)+'</tr>' for r in body)+'</table>')
            continue
        elif re.match(r'(-|\d+\.) ', line):
            tag, items = 'ul' if line[0] == '-' else 'ol', []
            while i < len(lines) and re.match(r'(-|\d+\.) ', lines[i]):
                items.append(f'<li>{inline(lines[i].split(" ", 1)[1])}</li>')
                i += 1
            out.append(f'<{tag}>'+''.join(items)+f'</{tag}>')
            continue
        elif line.strip():
            out.append(f'<p>{inline(line)}</p>')
        i += 1
    target.write_text(f'''<!doctype html>
<html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Maju</title>
<link rel="stylesheet" href="/web/boltty.css"><style>
body{{margin:0 auto;max-width:760px;padding:32px 20px 80px;background:var(--bt-side);line-height:1.65;font-size:15px}}h1{{font-size:28px}}h2{{margin-top:38px;font-size:20px}}h3{{margin-top:26px;font-size:16px}}
pre{{overflow:auto;padding:16px;border-radius:14px;background:var(--bt-surface);font:13px/1.55 ui-monospace,Menlo,monospace}}code{{font-family:ui-monospace,Menlo,monospace;font-size:.92em;background:var(--bt-surface);border-radius:6px;padding:1px 6px}}
table{{display:block;overflow-x:auto;border-collapse:collapse}}th,td{{text-align:start;padding:8px 14px 8px 0;border-bottom:1px solid var(--bt-line);vertical-align:top}}</style>
<body class="boltty">{"".join(out)}</body></html>
''')


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    eyes()
    full()
    sdk = (HERE/'maju/sdk/maju_plugin.py').read_bytes()
    for folder in sorted(p for p in (HERE.parent/'plugins').iterdir() if (p/'plugin.json').exists()):
        with zipfile.ZipFile(OUT/(folder.name+'.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
            for name, data in [(f.relative_to(folder).as_posix(), f.read_bytes()) for f in sorted(folder.rglob('*')) if f.suffix in ('.json', '.py', '.js') and '__pycache__' not in f.parts]+([] if folder.name == 'lab' else [('maju_plugin.py', sdk)]):
                z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    docs = HERE.parent/'docs'
    guide(docs/'faces.md', OUT/'guide.html', 'en')
    guide(docs/'faces.ko.md', OUT/'guide.ko.html', 'ko')
    guide(docs/'plugins.md', OUT/'plugins.html', 'en')
    guide(docs/'plugins.ko.md', OUT/'plugins.ko.html', 'ko')
    for path in sorted(OUT.iterdir()):
        print(path.name, path.stat().st_size//1000, 'KB')
