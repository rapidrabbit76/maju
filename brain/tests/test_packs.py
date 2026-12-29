import base64
import io
import json
from pathlib import Path
import zipfile

from PIL import Image
import pytest

from maju import packs
from maju.packs import Packs, build
from test_agents import phone_on
from test_server import ORIGIN, read, robot, until  # noqa: F401

SAMPLES = Path(__file__).parent.parent/'maju/web/samples'


def image(w=40, h=50, kind='PNG'):
    out = io.BytesIO()
    Image.new('RGB', (w, h), (200, 90, 40)).save(out, kind)
    return out.getvalue()


def zipped(face, root='', **files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(root+'face.json', face if isinstance(face, str) else json.dumps(face))
        for name, data in files.items():
            z.writestr(root+name.replace('__', '.'), data)
    return out.getvalue()


EYES = dict(maju=1, name='내 얼굴', eyes=dict(eye='a.png'))


def test_saved_faces_from_before_the_rename_still_load():
    face = dict(dumdum=1, name='Original', eyes=dict(eye='a.png'))
    assert build(zipped(face, a__png=image()))[0]['name'] == 'Original'


def test_samples_follow_the_rules_and_are_made_again():
    eyes, art = build((SAMPLES/'eyes.zip').read_bytes())
    assert eyes['kind'] == 'eyes' and eyes['moods']['love']['eye'] in art and len(art) == 6
    full, art = build((SAMPLES/'full.zip').read_bytes())
    assert full['kind'] == 'full' and len(full['moods']['neutral']['image']) == 2 and full['moods']['sad']['image'][0] in art
    assert all(data[8:12] == b'WEBP' for data in art.values())


def test_a_zipped_folder_and_big_pictures_are_fine():
    made, art = build(zipped(EYES, 'My Face/', a__png=image(3000, 1500)))
    assert Image.open(io.BytesIO(art[made['parts']['eye']])).size == (640, 320) and made['ratio'] == 2


@pytest.mark.parametrize('face, files, says', [
    ('{"maju": 1,\n "name" "x"}', {}, '2번째 줄'),
    (dict(name='x', eyes=dict(eye='a.png')), {}, '"maju": 1'),
    (dict(maju=1, eyes=dict(eye='a.png')), {}, 'name'),
    (EYES, {}, 'a.png 파일이 zip 안에 없어요'),
    (EYES, dict(a__png=b'hello'), 'a.png: 그림을 읽지 못했어요'),
    (EYES, dict(a__png=image(kind='BMP')), 'PNG, WebP, JPEG'),
    (EYES | dict(full='a.png'), {}, '하나만'),
    (EYES | dict(moods=dict(hungry={})), dict(a__png=image()), 'hungry'),
    (EYES | dict(background='red'), {}, 'background'),
    (dict(maju=1, name='x', eyes=dict(eye='a.png', size='big')), dict(a__png=image()), 'size'),
    (dict(maju=1, name='x', full=dict(image=['a.png']*25)), dict(a__png=image()), '24장'),
    (dict(maju=1, name='x', eyes=dict(eye='../../secret.png')), {}, '없어요')])
def test_says_what_is_wrong_and_where(face, files, says):
    with pytest.raises(ValueError, match=says):
        build(zipped(face, **files))


def test_bombs_and_junk_are_refused(monkeypatch):
    for raw in (b'', b'not a zip', zipped(EYES)[:40]):
        with pytest.raises(ValueError, match='zip 파일이 아니에요'):
            build(raw)
    monkeypatch.setattr(packs, 'OPEN_MAX', 1000)
    with pytest.raises(ValueError, match='압축을 풀어서'):
        build(zipped(EYES, a__png=bytes(5000)))
    monkeypatch.undo()
    monkeypatch.setattr(packs, 'PIXELS', 100)
    with pytest.raises(ValueError, match='너무 많아요'):
        build(zipped(EYES, a__png=image()))


def test_only_pictures_that_are_used_are_kept(tmp_path):
    p = Packs(tmp_path)
    key = p.add(zipped(EYES, a__png=image(), run__sh=b'rm', other__png=image()))
    assert packs.KEY.fullmatch(key) and p.add(zipped(EYES, a__png=image())) == key
    with zipfile.ZipFile(p.path(key)) as z:
        assert sorted(z.namelist()) == ['face.json', 'i0.webp']
    again = Packs(tmp_path)
    assert again.public() == [dict(id=key, name='내 얼굴', author='', kind='eyes')] and list(again.whole(key)['images']) == ['i0.webp']
    again.drop(key)
    assert again.path(key) is None and not list(tmp_path.glob('*.zip')) and Packs(tmp_path/'none').public() == []


async def test_a_pack_reaches_the_phone(robot, tmp_path):  # noqa: F811
    brain, client = robot
    brain.packs.folder = tmp_path
    ws = await client.ws_connect('/console', headers=ORIGIN | {'X-Maju': 'secret'})
    phone = await phone_on(client, 15)
    await ws.send_json(dict(t='pack_add', data=base64.b64encode(zipped(EYES, a__png=image())).decode()))
    key = (await read(ws, 'packs'))['items'][0]['id']
    while (m := await read(phone, 'config'))['face'] != key:
        pass
    r = await client.get(f'/face/{key}', headers={'X-Maju': 'secret'})
    assert r.status == 200 and zipfile.is_zipfile(io.BytesIO(await r.read()))
    assert (await client.get(f'/face/{key}')).status == 403 and (await client.get('/face/pack-0000000000', headers={'X-Maju': 'secret'})).status == 404
    assert key in next(t for t in brain.mind.tools(dict(kind='openai')) if t['name'] == 'set_face')['input_schema']['properties']['face']['enum']
    await ws.send_json(dict(t='pack_add', data=base64.b64encode(b'no').decode()))
    assert 'zip' in (await read(ws, 'error'))['text']
    await ws.send_json(dict(t='pack_drop', id=key))
    await until(lambda: brain.settings.face == 'round' and not brain.packs.items)
