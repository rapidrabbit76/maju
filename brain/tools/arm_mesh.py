# /// script
# dependencies = ["numpy", "scipy", "trimesh", "fast-simplification"]
# ///
"""uv run brain/tools/arm_mesh.py path/to/Simulation/SO101/so101_new_calib.urdf

SO-101 visuals: TheRobotStudio/SO-ARM100 revision 141aea7bcac2744d92998e30268c413202a56f96,
Apache-2.0. Keep local axes aligned with maju.space.display_frames. V2 dimensions in mm.
"""
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np
import trimesh as tm


ROOT = Path(__file__).resolve().parents[2]
FRAME, SERVO, CAP = (106, 119, 132), (54, 64, 78), (238, 235, 215)
GLASS, EYE = (13, 18, 27), (255, 204, 65)


def arm(urdf):
    model = ET.parse(urdf)
    links = ['base_link', 'shoulder_link', 'upper_arm_link', 'lower_arm_link', 'wrist_link']
    bases = [np.eye(3), np.diag([-1, 1, -1]), [[0,-1,0],[0,0,1],[-1,0,0]],
             [[-1,0,0],[0,0,1],[0,1,0]], [[0,-1,0],[0,0,1],[-1,0,0]]]
    for group, name in enumerate(links):
        for visual in model.findall(f"link[@name='{name}']/visual"):
            path = urdf.parent/visual.find('geometry/mesh').get('filename')
            mesh = tm.load(path).apply_scale(1000)
            pose = visual.find('origin')
            matrix = tm.transformations.euler_matrix(*map(float, pose.get('rpy').split()))
            matrix[:3, 3] = np.fromstring(pose.get('xyz'), sep=' ')*1000
            matrix[:3] = bases[group] @ matrix[:3]
            yield group, SERVO if 'sts3215' in path.name else FRAME, mesh.apply_transform(matrix)


def slab(w, h, radius, x, z, depth):
    points = []
    for angle in np.linspace(0, 2*np.pi, 40, endpoint=False):
        a, b = np.cos(angle), np.sin(angle)
        for d in (0, depth):
            points.append((x+np.sign(a)*(w/2-radius)+radius*a, np.sign(b)*(h/2-radius)+radius*b, z+d))
    return tm.convex.convex_hull(np.array(points))


def head(urdf):
    def cad(name):
        return tm.load(ROOT/'hardware/v2/CAD'/f'{name}.stl')
    for name in ('Neck', 'Spacer', 'Dock', 'Bezel'):
        yield 5, FRAME, cad(name).apply_translation([0, 74, 59])
    motor = tm.load(urdf.parent/'assets/sts3215_03a_v1.stl').apply_scale(1000)
    motor.vertices = motor.vertices[:, [1,0,2]]*[1,-1,1]+[0, 86.5, 40.3]
    yield 5, SERVO, motor
    yield 6, FRAME, cad('Rotor').apply_translation([0, 0, -22])
    for i in (-1, 1):
        yield 6, FRAME, cad('Wing').apply_transform(np.diag([i,i,1,1])).apply_translation([80*i, 0, -22])
        for j in (-1, 1):
            for name, z, color in [('Jaw', 0, FRAME), ('Lift2', 24.5, CAP), ('Lift1', 26.5, CAP), ('Cap', 3, CAP)]:
                mesh = cad(name).apply_transform(np.diag([i,j,1,1]))
                yield 6, color, mesh.apply_translation([80*i, 39*j, z-22])
            for y in (-6.5, 2):
                yield 6, SERVO, tm.creation.cylinder(2.8, 1.6, sections=12).apply_translation([85*i,(39+y)*j,9.3])
        yield 6, EYE, slab(18, 30, 9, i*28, 4.3, .3)
    yield 6, SERVO, slab(159.21, 75.21, 9, 0, -4, 8.1)
    yield 6, GLASS, slab(156, 72, 8, 0, 4, .3)


def build(urdf):
    data = bytearray(b'MAJ1')
    for group, color, mesh in [*arm(urdf), *head(urdf)]:
        limit = 2400 if group < 5 else 1100 if group == 5 else 550
        if len(mesh.faces) > limit:
            mesh = mesh.simplify_quadric_decimation(face_count=limit)
        xyz = np.rint(mesh.vertices*100)
        assert np.max(np.abs(xyz)) < 32768
        data += struct.pack('<4BHH', group, *color, len(xyz), len(mesh.faces))
        data += xyz.astype('<i2').tobytes() + mesh.faces.astype('<u2').tobytes()
    (ROOT/'brain/maju/web/maju.mesh').write_bytes(data)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
