# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "numpy", "trimesh", "scipy", "pillow"]
# ///
"""SO-101 베이스를 180° 돌려 얹는 받침대와 인서트 시편.

좌표는 베이스와 같다. X는 팔 앞쪽(사용자 쪽), Z 0은 책상 윗면. `uv run V2/riser.py 4.4 50`처럼 인서트 구멍과 높이를 바꾼다.
"""
import sys

from build import S, box, drill, make, soften, step, Z

HEIGHT = 50
WING = 10
DECK = 5
INSERT = 4.4
HOLES = [(-13.33, 31.75), (56.45, 27.78)]
GAUGE = [4.0, 4.2, 4.4, 4.6, 4.8, 5.0]


def riser(insert, height):
    """하판의 발 밑에만 속 빈 다리 두 개를 두고, 앞뒤를 낮은 보로 잇는다."""
    for s in S:
        a, b = sorted((s*17, s*45))
        yield box('Riser' if s < 0 else 'Right leg', [-22, a, 0], [67, b, height], 'new' if s < 0 else 'join')
        if s < 0:
            for x in (-22, 57):
                yield box(f'Tie {x}', [x, -20, 0], [x+10, 20, 14])
    for s in S:
        a, b = sorted((s*42, s*98))
        yield box(f'Wing {s}', [2, a, 0], [62, b, WING])
        yield soften(f'Wing corners {s}', 6, *[[x, s*98, WING/2] for x in (2, 62)])
        yield soften(f'Wing root {s}', 8, [30, s*45, WING])
        for i in range(3):
            a, b = sorted((s*20.2, s*41.8))
            x = -18.8+28.6*i
            yield box(f'Cell {s} {i}', [x, a, -1], [x+25.4, b, height-DECK], 'cut')
        for x, y in HOLES:
            yield step('solid.cylinder', name=f'Post {x} {s}', base=[x, s*y, 0], diameter=10, height=height-DECK/2,
                       axis='Z', operation='join')
            yield drill(f'Bolt tip {x} {s}', x, s*y, height-14, 3.6, 15)
            yield drill(f'Insert {x} {s}', x, s*y, height-6.5, insert, 7.5)


def gauge():
    yield box('InsertGauge', [0, 0, 0], [12*len(GAUGE), 14, 9], 'new')
    yield step('solid.chamfer', name='Smallest hole end', distance=5, edges=[[0, 0, 4.5]])
    for k, d in enumerate(GAUGE):
        yield drill(f'Hole {d}', 6+12*k, 8, -1, 3.6, 11)
        yield drill(f'Insert {d}', 6+12*k, 8, 2.5, d, 7.5)


if __name__ == '__main__':
    insert = float(sys.argv[1]) if len(sys.argv) > 1 else INSERT
    height = float(sys.argv[2]) if len(sys.argv) > 2 else HEIGHT
    make('Riser', riser(insert, height), (Z, 0))
    make('InsertGauge', gauge(), (Z, 0))
