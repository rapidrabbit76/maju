# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "trimesh", "manifold3d", "numpy", "scipy", "pillow"]
# ///
from itertools import combinations, product
from pathlib import Path
import json
import io
import math
import urllib.request
import numpy as np
import solidcraft as sc
import trimesh as tm

ROOT = Path(__file__).resolve().parent
CAD, STL = ROOT / 'CAD', ROOT / 'STL'
NAMES = ['Neck', 'Spacer', 'Cradle', 'Left', 'Right']
P = 'Pocket/2'


def command(kind, **params):
    return {'command': kind, 'params': params}


def box(part, name, corner, size, mode='new'):
    return command('solid.box', name=name, corner=corner, length=size[0], width=size[1],
                   height=size[2], operation=mode,
                   **({'body_name': part} if mode == 'new' else {'targets': [part]}))


def round_edges(part, name, radius, edges):
    return command('solid.fillet', name=name, body=part, radius=radius, edges=edges)


def bore(part, name, x, z, diameter=3.5, start=-7, depth=22):
    return command('solid.cylinder', name=name, operation='cut', targets=[part],
                   base=[x, start, z], axis='Y', diameter=diameter, height=depth)


def spacer():
    yield command('solid.cylinder', name='Stand clear of wrist housing', body_name='Spacer',
                  operation='new', diameter=22, height=6, base=[0, 0, -6])
    for i, j in [*product([-1, 1], repeat=2), (0, 0)]:
        yield command('solid.cylinder', name=f'Spacer bore {i},{j}', targets=['Spacer'],
                      operation='cut', diameter=3.5 if i else 6.4, height=8,
                      base=[f'{i}*PCD/2/sqrt(2)', f'{j}*PCD/2/sqrt(2)', -7])


def cradle():
    part = 'Cradle'
    yield command('parameters.add', name='Pocket', expression='160.2 mm')
    yield command('parameters.add', name='Gap', expression='9.4 mm')
    yield box(part, 'Backbone', ['-Pocket/2-9', 7, 15], ['Pocket+18', 6, 85])
    yield round_edges(part, 'Outer corners', 6, [[x, 10, z] for x, z in product([-89.1, 89.1], [15, 100])])
    for side, x in [('Left', '-Pocket/2-9'), ('Right', P)]:
        for pos, z in [('lower', 22), ('upper', 77)]:
            yield box(part, f'{side} {pos} side stop', [x, '7-Gap', z], [9, 'Gap', 16], 'join')
        for pos, z in [('foot', 15), ('cap', 95.6)]:
            x0 = '-Pocket/2+6' if side == 'Left' else 'Pocket/2-18'
            yield box(part, f'{side} {pos}', [x0, '7-Gap', z], [12, 'Gap', 4.4], 'join')
        center = '-Pocket/2-4.5' if side == 'Left' else 'Pocket/2+4.5'
        for z in (30, 85):
            yield bore(part, f'{side} retainer {z}', center, z, start='6-Gap', depth='Gap+8')
    yield box(part, 'Camera bump opening', ['-Pocket/2', 6, 70], ['Pocket/2-37', 8, 25.6], 'cut')
    yield round_edges(part, 'Lens opening corners', 3, [[x, 10, 70] for x in (-80.1, -37)])
    for name, x, z, w, h in [('Left vent', -68, 33, 44, 30), ('Middle vent', -15, 43, 30, 45),
                            ('Right vent', 24, 33, 44, 55)]:
        yield box(part, name, [x, 6, z], [w, 8, h], 'cut')
        yield round_edges(part, name+' corners', 7, [[a, 10, b] for a, b in product([x, x+w], [z, z+h])])
    for x in (-13, 13):
        yield bore(part, f'Flange through {x}', x, 27)
        yield bore(part, f'Recess M3 cap {x}', x, 27, 6.6, 6, 4.4)


def retainer(side):
    x = '-Pocket/2-9' if side == 'Left' else 'Pocket/2-6'
    center = '-Pocket/2-4.5' if side == 'Left' else 'Pocket/2+4.5'
    yield box(side, side+' captured rail', [x, '4-Gap', 21], [15, 3, 73])
    edges = (-89.1, -74.1) if side == 'Left' else (74.1, 89.1)
    yield round_edges(side, side+' ends', 5, [[a, -4, z] for a, z in product(edges, [21, 94])])
    inner = '-Pocket/2-1' if side == 'Left' else 'Pocket/2-7'
    yield box(side, side+' port notch', [inner, '3-Gap', 41], [8, 5, 33], 'cut')
    edge = -81.1 if side == 'Left' else 81.1
    yield round_edges(side, side+' port blend', 5, [[edge, -4, z] for z in [41, 74]])
    yield round_edges(side, side+' finger pads', 2, [[np.sign(edge)*74.1, -4, z] for z in [41, 74]])
    for z in [30, 85]:
        yield bore(side, f'{side} tie {z}', center, z, start='3-Gap', depth=5)


def batch(d, label, commands, **kw):
    steps = list(commands)
    print(label, len(steps), 'steps', flush=True)
    r = d.batch(commands=steps, report=True, verbose=False, **kw)
    assert r['ok'], r.get('failed', r.get('expectation'))
    assert not r['report']['features']['newly_in_error']
    for step, result in zip(steps, r['results']):
        if step['command'].startswith('solid.'):
            assert result.get('changed_bodies') or result.get('created_bodies'), (step, result)
    print('Bodies:', r['report']['bodies']['after'], 'changed:', [b['name'] for b in r['report']['bodies']['changed']])
    return r['results']


def checks(d):
    for width, gap in [(162.2, 10.4), (160.2, 9.4)]:
        result = batch(d, 'Check pocket and depth', [command('set_parameter', name='Pocket', value=width),
                       command('set_parameter', name='Gap', value=gap), command('measure')], coalesce_parameters=True)
        dims = {b['name']: b['bbox'] for b in result[-1]['bodies']}
        np.testing.assert_allclose(dims['Right']['max'][0], width/2+9, atol=.01)
        np.testing.assert_allclose(dims['Left']['min'][1], 4-gap, atol=.01)
        np.testing.assert_allclose(dims['Cradle']['min'], [-width/2-9, 7-gap, 15], atol=.01)
    interference = d.cmd.inspect.interference()
    print('Interference', interference['count'], 'unchecked', interference['pairs_not_checked'])
    assert not (interference['count'] or interference['truncated'] or interference['pairs_not_checked'])
    walls = d.cmd.inspect.thickness(min=2)['bodies']
    print('Minimum walls', [(w['body'], round(w['thinnest']['thickness'], 3)) for w in walls])
    d.cmd.inspect.thickness(clear=True)
    holes = d.cmd.inspect.holes()['holes']
    print('Holes', [(h['body'], h['diameter'], h['depth']) for h in holes])
    expected = []
    for part, depth in [('Neck', 3), ('Spacer', 6)]:
        for x, y in product([-1, 1], repeat=2):
            expected.append((part, 2, x*7/math.sqrt(2), y*7/math.sqrt(2), 3.5, depth))
        expected.append((part, 2, 0, 0, 6.4, depth))
    for x in [-13, 13]:
        expected.extend((part, 1, x, 27, 3.5, 6) for part in ['Cradle', 'Neck'])
    for x, z in product([-84.6, 84.6], [30, 85]):
        expected.extend([('Cradle', 1, x, z, 3.5, 15.4), ('Left' if x < 0 else 'Right', 1, x, z, 3.5, 3)])
    assert len(holes) == len(expected)
    for part, axis, a, b, diameter, depth in expected:
        assert any(h['body']==part and abs(h['axis'][axis])>.999 and h['through'] and
                   np.allclose([*np.delete(h['center'], axis), h['diameter'], h['depth']],
                               [a,b,diameter,depth], atol=.01) for h in holes), (part, a, b)
    assert [h['counterbore'] for h in holes if 'counterbore' in h] == [{'depth':3.4,'diameter':6.6}]*2
    return {w['body']: w['thinnest']['thickness'] for w in walls}


def export(d):
    yield command('file.save', path=str(CAD/'Redmi7_SO101.sc'), overwrite=True)
    for name in [None, *NAMES]:
        for ext in (['step'] if name is None else ['step', 'stl']):
            path = CAD / f'{name or "Assembly"}.{ext}'
            yield command('file.export', path=str(path), overwrite=True, chord=.012,
                          **({'bodies': [name]} if name else {}))


def block(size, center):
    return tm.creation.box(extents=size).apply_translation(center)


def overlap(a, b):
    if (np.minimum(a.bounds[1], b.bounds[1])-np.maximum(a.bounds[0], b.bounds[0]) <= 1e-5).any():
        return 0
    return abs(tm.boolean.intersection([a, b], engine='manifold').volume)


def fit(parts):
    phone = block([159.21, 8.1, 75.21], [0, 2.35, 19.4+75.21/2])
    camera = block([40, 3, 23], [-58, 7.9, 82.5])
    buttons = block([124, 4, 2], [0, 2.35, 95.61])
    plug = block([32, 9, 20], [95.605, 2.35, 57.005])
    gauges = {'phone':phone, 'camera':camera, 'buttons':buttons, 'plug':plug}
    for a, b in combinations(parts, 2):
        assert overlap(parts[a], parts[b]) < .01, (a, b)
    for label, gauge in gauges.items():
        for name, m in parts.items():
            assert overlap(m, gauge)<.01, (label, name, overlap(m, gauge))
    tray = parts['Cradle']
    for height, direction, target in [(30, [1,0,0], 80.1), (85, [-1,0,0], 80.1)]:
        cut = tm.intersections.mesh_plane(tray, [0,0,1], [0,0,height]).reshape(-1,3)
        assert abs((cut@direction)[(cut@direction>79)&(cut[:,1]<6.9)].min()-target)<.01
    section = tm.intersections.mesh_plane(tray,[0,1,0],[0,0,2])
    stops = section[np.abs(section[:,0,0]-section[:,1,0])>.001,0]
    zs = np.unique(stops[np.abs(stops[:,0])<78,2].round(2))
    np.testing.assert_allclose(zs,[15,19.4,95.6,100],atol=.01)
    for name in ('Left','Right'):
        assert abs(parts[name].bounds[1,1]+2.4)<.01
        assert 159.21/2-abs(parts[name].vertices[:,0]).min() > 4
    print('Phone, camera, buttons, USB-C: clear. Pocket 160.2 x 76.2 x 9.4')


def check_wrist():
    rev = '141aea7bcac2744d92998e30268c413202a56f96'
    url = f'https://raw.githubusercontent.com/TheRobotStudio/SO-ARM100/{rev}/Simulation/SO101/assets/'
    with urllib.request.urlopen(url+'wrist_roll_pitch_so101_v2.stl', timeout=25) as f:
        wrist = tm.load(io.BytesIO(f.read()), file_type='stl')
    wrist.vertices = wrist.vertices[:,[1,0,2]] * [1000,1000,-1000] - [0,0,33.1]
    dz = 6 - wrist.bounds[1,2]
    envelope = tm.creation.cylinder(radius=13.05, height=8, sections=128).apply_translation([0,0,3.95])
    assert dz > 1.2 and overlap(wrist, envelope)<.001
    print(f'Wrist shell to bracket: {dz:.3f} mm vertical; spacer radial clearance >2 mm')


def plate(parts):
    placed = []
    for name, axis, angle, corner in [('Cradle', [1,0,0],-90,[0,0,0]),
                                      ('Left',[1,0,0],90,[0,93,0]),
                                      ('Right',[1,0,0],90,[23,93,0]),
                                      ('Neck',[0,1,0],90,[55,100,0]),
                                      ('Spacer',[0,0,1],0,[112,105,0])]:
        m = parts[name].copy().apply_transform(tm.transformations.rotation_matrix(math.radians(angle), axis))
        m.apply_translation(-m.bounds[0])
        path = STL / f'{name}.stl'
        m.export(path)
        check = tm.load(path)
        assert check.is_volume and check.body_count==1 and abs(check.bounds[0,2])<.001
        print(path.name, check.extents.round(2), 'bed area', round(check.area_faces[check.face_normals[:,2]<-.999][(check.triangles_center[check.face_normals[:,2]<-.999,2]<.01)].sum()))
        placed.append(check.apply_translation(corner))
    full = tm.util.concatenate(placed)
    full.export(ROOT/'Redmi7_plate.stl')
    check = tm.load(ROOT/'Redmi7_plate.stl')
    assert check.body_count==5 and check.is_volume
    print('Plate:',check.extents.round(2))


def build():
    for folder in [CAD, STL]:
        folder.mkdir(exist_ok=True)
    with sc.headless(allow_paths=[str(ROOT)]) as d:
        assert not d.inspect_design(measure=False, sketches=False)['bodies']
        batch(d, 'Build neck from MCP', json.loads((ROOT/'neck.json').read_text())['commands'],
              expect={'bodies':1, 'bbox':{'min':[-20,-15,0], 'max':[20,19,39]}})
        batch(d, 'Isolate wrist', spacer(), expect={'bodies':2})
        batch(d, 'Build carrier', cradle(), expect={'bodies':3})
        for n, side in enumerate(NAMES[3:], 4):
            batch(d, 'Close '+side, retainer(side), expect={'bodies':n})
        walls = checks(d)
        assert min(walls.values())>1.5
        batch(d, 'Save design and export', export(d))
        d.screenshot(view='iso', path=str(ROOT/'Assembly.png'), grid=False, axes=False, width=1200, height=850)
    parts = {name:tm.load(CAD/f'{name}.stl') for name in NAMES}
    assert all(m.is_volume and m.body_count==1 for m in parts.values())
    fit(parts)
    check_wrist()
    plate(parts)
    for name in parts:
        (CAD/f'{name}.stl').unlink()


if __name__ == '__main__':
    build()
