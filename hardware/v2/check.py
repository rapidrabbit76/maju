# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "numpy", "scipy", "trimesh", "manifold3d", "rtree"]
# ///
import io
import json
import math
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import solidcraft as sc
import trimesh as tm

ROOT = Path(__file__).resolve().parent
CAD = ROOT/'CAD'
ASSETS = 'https://raw.githubusercontent.com/TheRobotStudio/SO-ARM100/141aea7bcac2744d92998e30268c413202a56f96/Simulation/SO101/assets/'


def reference(name):
    with urlopen(ASSETS+name+'.stl', timeout=30) as f:
        return tm.load(io.BytesIO(f.read()), file_type='stl').apply_scale(1000)


def section_check(part, expected):
    path = CAD/f'{part}.step'
    assert path.exists(), f'Missing manufactured part: {part}'
    with sc.headless(design=str(path),allow_paths=[str(ROOT)]) as d:
        b, = d.measure()['bodies']
        assert b['closed'] and b['volume_mm3']>0
        holes=d.cmd.inspect.holes()['holes']
        for x,y,diam in expected:
            assert any(abs(h['axis'][2])>.999 and np.allclose([*h['center'][:2], h['diameter']],
                       [x,y,diam],atol=.02) for h in holes), (part,x,y,diam,holes[:2])


def check_mount():
    section_check('Rotor',[(0,0,6.4)]+[(x,y,3.5) for x,y in product([-4.95,4.95],repeat=2)])
    section_check('Dock',[(x,-41,3.5) for x in (-13,13)])
    section_check('Neck',[(x,-41,3.5) for x in (-13,13)])
    print('Both 26 mm interfaces, four PCD 14 holes and center relief: OK')
    section_check('Coupon',[(0,0,6.4)]+[(x,y,3.5) for x,y in product([-4.95,4.95],repeat=2)])
    fixed={n:mesh(n) for n in ['Spacer','Neck','Dock','Bezel']}
    servo=reference('sts3215_03a_v1')
    servo.vertices=servo.vertices[:,[1,0,2]]*[1,-1,1]+[0,12.5,-18.7]
    fixed['M6']=servo
    wrist=reference('wrist_roll_pitch_so101_v2')
    wrist.vertices=wrist.vertices[:,[1,2,0]]*[1,-1,-1]+[0,-107.1,-59]
    fixed['Wrist']=wrist
    assert wrist.bounds[1,1] < -69.2
    m5=reference('sts3215_03a_no_horn_v1')
    m5.vertices=m5.vertices[:,[1,2,0]]*[1,1,1]+[0,-92.7,-71.5]
    fixed['M5']=m5
    for a,b in combinations(fixed,2):
        if {a,b}=={'M5','Wrist'}:continue
        clear(a,b,fixed[a],fixed[b])
    for x in (-13,13):
        check_tool(fixed,[x,-41,-90],[x,-41,-47],3)
        check_tool(fixed,[x,-41,-47],[x,-41,-36.5],1.5)
    for x,z in product([-4.95,4.95],repeat=2):
        check_tool({'Neck':fixed['Neck']},[x,-65,z-59],[x,20,z-59],2.9)
    for x,y in product([-19.8,19.8],[-4,29]):
        check_tool(fixed,[x,y,-16.5],[x,y,40],3)
        check_tool(fixed,[x,y,-23.5],[x,y,-16.5],1.5)
    port=block([18,20,22],[0,45.5,-22])
    for n in ['Dock','Bezel']:clear('cable',n,port,fixed[n])
    print('Official servo and wrist, exchange and cage tool paths: OK')
    return fixed


@lru_cache(None)
def mesh(part):
    f=CAD/(part+'.stl')
    assert f.exists(), 'Missing geometry: '+part
    m=tm.load(f);assert m.is_volume and m.body_count==1
    return m


def block(size,center):
    return tm.creation.box(extents=size).apply_translation(center)


def clear(a,b,m,n):
    if (np.minimum(m.bounds[1],n.bounds[1])-np.maximum(m.bounds[0],n.bounds[0])<.00001).any():return
    q=tm.boolean.intersection([m,n],engine='manifold')
    assert abs(q.volume)<.01,(a,b,q.volume,q.bounds)


def check_tool(parts,a,b,r):
    tool=tm.creation.cylinder(radius=r,segment=[a,b])
    for name,m in parts.items():clear(('tool',a,b,r),name,tool,m)


def fit_cases():
    for length,width,t in [*product([130,180],[60,90],[6,15]),(159.21,75.21,8.1)]:
        a=66+2*math.ceil((length/2+.25-66)/2)
        b=31+2*math.ceil((width/2+.25-31)/2)
        assert 66<=a<=92 and 31<=b<=47
        assert min(50-(a-54),29-(b-30.5))>=10
        yield length,width,t,a,b,math.ceil(t)-6


def check_carrier():
    cap=mesh('Cap')
    mirror=mesh('JawMirror');right=mesh('Jaw')
    assert abs(mirror.volume-right.volume)<.05
    for name in ('Wing','Jaw','JawMirror','Cap','CapMirror','Lift1','Lift2','Lift4','Lift8','Spacer','Bezel'):
        section_check(name,[])
    for pose in ('Landscape','Portrait'):
        with sc.headless(design=str(CAD/f'{pose}.step'),allow_paths=[str(ROOT)]) as d:
            coords=[h['center'][:2] for h in d.cmd.inspect.holes()['holes'] if h['body'].startswith('Lift')]
            assert len(coords)==16
            for x,y in coords:
                if pose=='Portrait':x,y=-y,x
                np.testing.assert_allclose(abs(x),85,atol=.02)
                assert min(abs(abs(y)-v) for v in (32.5,41))<.02
    for l,w,t,a,b,n in fit_cases():
        overlap=l/2-(a+cap.bounds[0,0])
        assert 3<=overlap<=5,overlap
        assert .49<=(24.5+n)-(18+t)<=1.5


def assembly(a,b,n):
    raw={'Rotor':mesh('Rotor')}
    for i in (-1,1):
        raw[f'Wing{i}']=mesh('Wing').copy().apply_transform(np.diag([i,i,1,1])).apply_translation([i*a,0,0])
        for j in (-1,1):
            sign=np.diag([i,j,1,1]);pos=np.array([i*a,j*b,0]);tag=f'{i}_{j}'
            raw['Jaw'+tag]=mesh('Jaw').copy().apply_transform(sign).apply_translation(pos)
            raw['Cap'+tag]=mesh('Cap').copy().apply_transform(sign).apply_translation(pos+[0,0,n])
            z=24.5
            for size in (8,4,2,1):
                if size&n:
                    raw[f'Lift{size}_'+tag]=mesh(f'Lift{size}').copy().apply_transform(sign).apply_translation(pos+[0,0,z]);z+=size
    return raw


def screw(parts,x,y,seat,length,down=False,nut=None):
    d=-1 if down else 1
    check_tool(parts,[x,y,seat],[x,y,seat+d*length],1.5)
    check_tool(parts,[x,y,seat],[x,y,seat-d*1.65],2.85)
    if nut is not None:
        assert length-abs(nut-seat)>=2.4
        check_tool(parts,[x,y,nut],[x,y,nut+d*2.4],3.2)


def sweep(fixed):
    # A separating plane perpendicular to the rotation axis certifies the entire turn.
    stationary=max(m.bounds[1,2] for k,m in fixed.items() if k!='M6')
    assert stationary<=-.79
    servo=fixed['M6'];nose=servo.vertices[servo.vertices[:,2]>.001]
    assert np.linalg.norm(nose[:,:2],axis=1).max()<2.71
    wrist_r=np.linalg.norm(fixed['Wrist'].vertices[:,[0,2]]+[0,59],axis=1).max()
    assert wrist_r<38.1
    reports=[]
    for l,w,t,a,b,n in fit_cases():
        parts=assembly(a,b,n)
        jaws=[m for name,m in parts.items() if name.startswith('Jaw')]
        assert len(jaws)==4
        stops=[]
        for i,j in product((-1,1),repeat=2):
            v=parts[f'Jaw{i}_{j}'].vertices*[i,j,1]
            sx=v[(v[:,2]>17)&(v[:,1]<b-2),0].min()
            sy=v[(v[:,2]>17)&(v[:,0]<a-3),1].min()
            np.testing.assert_allclose([sx,sy],[a,b],atol=.01)
            stops.append([sx*i,sy*j])
        assert np.linalg.norm(np.mean(stops,axis=0))<=1
        open_parts={k:v for k,v in parts.items() if not k.startswith(('Cap','Lift'))}
        for i in (-1,1):
            screw(parts,43*i,0,2.1,10,nut=9)
            check_tool(open_parts,[43*i,0,9],[43*i,0,65],3.6)
            for j in (-1,1):
                screw(parts,(a-3.7)*i,20*j,13,12,down=True,nut=5)
                check_tool(open_parts,[(a-3.7)*i,20*j,13],[(a-3.7)*i,20*j,65],2.9)
                check_tool(open_parts,[4.95*i,4.95*j,5],[4.95*i,4.95*j,65],2.9)
                for y in [-6.5,2]:
                    length=next(k for k in [8,10,12,16,18,20] if k>=n+8)
                    screw(parts,i*(a+5),j*(b+y),27.5+n,length,down=True)
                    check_tool(parts,[i*(a+5),j*(b+y),27.5+n],[i*(a+5),j*(b+y),65],2.9)
                    nut=tm.creation.cylinder(radius=3.175,sections=6,height=2.4).apply_translation([i*(a+5),j*(b+y),21.9])
                    clear('nut','jaw',nut,parts[f'Jaw{i}_{j}'])
                    assert 27.5+n-length<=20.7
                screw(parts,4.95*i,4.95*j,5,8,down=True)
        parts.update(Phone=block([l,w,t],[0,0,18+t/2]),
                     Lens=block([40,26,3],[-l/2+20,w/2-13,16.5]),
                     USB=block([24,20,9],[l/2+12,0,18+t/2]),
                     Buttons=block([l-36,2,4],[0,w/2+1,18+t/2]))
        for i,j in product((-1,1),repeat=2):
            check_tool({'Lens':parts['Lens'],'Phone':parts['Phone']},[(a-3.7)*i,20*j,13],[(a-3.7)*i,20*j,14.65],2.85)
        for u,v in combinations(parts,2):clear(u,v,parts[u],parts[v])
        for name,m in parts.items():clear(name,'M6',m,servo)
        pts=np.vstack([m.vertices for m in parts.values()]);assert pts[:,2].min()>=-.0001
        angles=np.deg2rad(np.arange(91))
        lowest=np.min(pts[:,:2]@np.array([-np.sin(angles),np.cos(angles)]),axis=0)
        radius=np.linalg.norm(pts[:,:2],axis=1).max()
        print(l,w,t,'rail',a,b,'lift',n,'sweep radius',round(radius,2),'lowest Y',round(lowest.min(),2))
        reports.append(dict(phone_mm=[l,w,t],stops_mm=[a,b],lift_mm=n,guide_mm=[50-a+54,29-b+30.5],
            rotation_samples=len(angles),radius_mm=round(radius,3),lowest_y_mm=round(lowest.min(),3),
            minimum_axis_height_for_10mm_table_gap=math.ceil(radius+10)))
    return reports


if __name__=='__main__':
    fixed=check_mount()
    check_carrier()
    cases=sweep(fixed)
    (ROOT/'checks.json').write_text(json.dumps(cases,indent=2,default=int))
