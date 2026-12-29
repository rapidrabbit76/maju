# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "numpy", "trimesh", "scipy", "pillow"]
# ///
"""SolidCraft construction. X right, Y up, Z toward viewer; origin at servo 6 horn face."""
import json
from pathlib import Path
from itertools import product
import sys

import numpy as np
import solidcraft as sc
import trimesh as tm

ROOT = Path(__file__).resolve().parent
CAD,STL = ROOT/'CAD', ROOT/'STL'
S = (-1,1)


def step(command, **params):
    return dict(command=command, params=params)


def box(name, lo, hi, op='join'):
    sizes=[b-a if isinstance(a,(int,float)) and isinstance(b,(int,float)) else f'({b})-({a})' for a,b in zip(lo,hi)]
    return step('solid.box',name=name,corner=list(lo),length=sizes[0],width=sizes[1],height=sizes[2],
                operation=op,**({'body_name':name} if op=='new' else {}))


def drill(name,x,y,z,diam,length,axis='Z'):
    return step('solid.cylinder',name=name,base=[x,y,z],diameter=diam,height=length,axis=axis,operation='cut')


def soften(name,r,*edges):
    return step('solid.fillet',name=name,radius=r,edges=list(edges))


def horn(axis='Z',start=-1,deep=7):
    yield step('parameters.add',name='PCD',expression='14 mm')
    for i,j in product(S,S):
        x,y=[f'{s}*PCD/2/sqrt(2)' for s in (i,j)]
        pt=[x,y,start] if axis=='Z' else [x,start,f'-59+({y})']
        yield drill(f'Horn {i} {j}',*pt,3.5,deep,axis)
    pt=[0,0,start] if axis=='Z' else [0,start,-59]
    yield drill('Central head',*pt,6.4,deep,axis)


def fixed():
    yield box('Neck',[-20,-68,-73],[20,-65,-39],'new')
    yield box('Exchange flange',[-20,-65,-47],[20,-29,-41])
    yield soften('Elbow radius',3.5,[0,-65,-47])
    yield soften('Ends',4,*[[20*i,-66,-73] for i in S],*[[20*i,-29,-44] for i in S])
    yield from horn('Y',-69,5)
    yield box('Neck lightening window',[-6,-57,-48],[6,-34,-40],'cut')
    yield soften('Window fillets',4,*[[x,y,-44] for x,y in product([-6,6],[-57,-34])])
    for i in S:
        yield drill(f'Module {i}',13*i,-41,-48,3.5,8)


def spacer():
    yield step('solid.cylinder',name='Spacer',body_name='Spacer',operation='new',axis='Y',
               base=[0,-74,-59],diameter=22,height=6)
    yield from horn('Y',-75,8)


def dock():
    yield box('Dock',[-19,-49,-41],[19,-16,-35],'new')
    yield soften('Dock feet',3,[-19,-49,-38],[19,-49,-38])
    yield box('Hang ledge',[-15,-29,-46],[15,-23,-41])
    for i in S:
        x=i*13
        yield drill(f'Module {i}',x,-41,-42,3.5,5.8)
        yield box(f'Nut trap {i}',[x-3.48,-43.95,-39.8],[x+3.48,-38.05,-36.8],'cut')
        a,b=sorted((x,i*20))
        yield box(f'Nut entry {i}',[a,-43.95,-39.8],[b,-38.05,-36.8],'cut')
    yield box('Servo back',[-15.7,-18,-42.6],[15.7,38.6,-38.6])
    yield box('Base seat',[-15.7,-16,-38.6],[15.7,-10.5,-20])
    yield box('Cable end',[-15.7,35.5,-38.6],[15.7,38.6,-20])
    yield box('Cable mouth',[-10.3,35,-38.6],[10.3,40,-19],'cut')
    yield box('Back vent',[-9.4,-5,-44],[9.4,33,-37],'cut')
    yield soften('Vent corners',2,*[[x,y,-40] for x,y in product([-9.4,9.4],[-5,33])])
    yield from walls(False)
    for i in S:
        a,b=sorted((10.6*i,12.7*i))
        yield box(f'Lower seat {i}',[a,-6,-38.6],[b,3,-33.4])
        yield box(f'Upper seat {i}',[a,18,-38.6],[b,30,-34.9])


def walls(front):
    for i in S:
        a,b=sorted((12.7*i,15.7*i));l,r=sorted((15.7*i,24*i))
        z0,z1=(-20,-.8) if front else (-38.6,-20)
        yield box(f'Side {i}',[a,-10.5,z0],[b,35.5,z1])
        for y in [-4,29]:
            z=-20 if front else -23.5
            yield box(f'Clamp ear {i} {y}',[l,y-4.5,z],[r,y+4.5,z+3.5])
            yield drill(f'Clamp {i} {y}',19.8*i,y,z-1,3.5,5.5)
        if front:
            for label,t,u,v,w in [('Top',8.1,12,34,-2.6),('Lower',10.65,-10,4,-4.1)]:
                a,b=sorted((i*t,i*12.7))
                yield box(f'{label} lip {i}',[a,u,w],[b,v,-.8])


def bezel():
    yield box('Bezel',[-15.7,-14,-20],[15.7,-10.5,-.8],'new')
    yield from walls(True)
    yield box('Top bridge',[-15.7,35.5,-7],[15.7,39,-.8])


def rotor():
    yield box('Rotor',[-50,-11,0],[50,11,5],'new')
    yield from horn()
    for i in S:
        a,b=sorted((11*i,50*i))
        for j in S:
            c,d=sorted((9*j,11*j))
            yield box(f'Guide {i} {j}',[a,c,5],[b,d,8.5])
            e,f=sorted((3*j,8*j))
            yield box(f'Tooth {i} {j}',[43*i-.42,e,5],[43*i+.42,f,6])
        yield drill(f'Width lock {i}',43*i,0,-1,3.5,7)
        yield drill(f'Flush rear head {i}',43*i,0,-1,6.6,3.1)
    for i in S:
        a,b=sorted((9*i,15*i))
        yield box(f'Phone back rest {i}',[-10,a,0],[10,b,17.5])


def coupon():
    yield box('Coupon',[-12,-12,0],[12,12,3],'new')
    yield soften('Gauge corners',5,*[[i*12,j*12,1.5] for i,j in product(S,S)])
    yield from horn()


def carrier():
    yield box('Wing',[-54,-8.7,5],[8,8.7,9],'new')
    yield box('Cross rail',[-11,-29,5],[8,29,9])
    yield box('Glass rest',[-18,-3,9],[-12,3,17.5])
    yield box('Length slot',[-50.8,-1.8,4],[-21.2,1.8,10],'cut')
    for k in range(14):
        x=-49+2*k
        yield box(f'Length detent {k}',[x-.6,-10,4],[x+.6,10,6.2],'cut')
    for i in S:
        low,high=sorted((i*1,i*29))
        for x in [-11,6]:
            yield box(f'Jaw fence {i} {x}',[x,low,9],[x+2,high,12.6])
        for x in [-8.1,-1]:
            yield box(f'Height tooth {i} {x}',[x,20*i-.42,9],[x+1.8,20*i+.42,10])
        yield drill(f'Height lock {i}',-3.7,i*20,4,3.5,6)


def jaw():
    yield box('Jaw',[-8.7,-30.5,9],[5.7,6,13],'new')
    yield box('Height slot',[-5.5,-28.8,8],[-1.9,-9.2,14],'cut')
    for k in range(9):
        y=-27+2*k
        yield box(f'Height detent {k}',[-10,y-.6,8],[7,y+.6,10.2],'cut')
    yield box('Side post',[0,-11,13],[9.7,6,24.5])
    yield box('End stop',[-15,0,13],[0,6,24.5])
    yield soften('Bumper radius',2,[-15,6,18])
    for y in [-6.5,2]:
        yield drill(f'Cover bolt {y}',5,y,12,3.5,14)
        yield box(f'Cover nut {y}',[1.5,y-2.95,20.3],[11,y+2.95,23.1],'cut')


def cap():
    yield box('Cap',[-5.25,-16.8,24.5],[9.7,6,27.5],'new')
    yield soften('Soft ends',2.5,*[[x,y,26] for x,y in product([-5.25,9.7],[-16.8,6])])
    for y in [-6.5,2]:yield drill(f'Cover {y}',5,y,24,3.5,5)


def shim(n):
    yield box(f'Lift{n}',[.9,-10.5,0],[9.1,5.6,n],'new')
    for y in [-6.5,2]:yield drill(f'Lift clearance {y}',5,y,-1,3.6,n+2)


def opposite(source):
    for cmd in source():
        p=cmd['params']
        if 'body_name' in p:
            name=p['body_name']+'Mirror'
            p.update(name=name,body_name=name)
        if 'corner' in p:p['corner'][0]=-p['corner'][0]-p['length']
        if 'base' in p:p['base'][0]*=-1
        for pt in p.get('edges',[]):pt[0]*=-1
        yield cmd


def run(d,steps):
    steps=list(steps)
    try:
        r=d.batch(commands=steps,report=True,verbose=False)
    except sc.SolidCraftError as e:
        raise RuntimeError(str(e)[:480]) from None
    assert r['ok'],r.get('failed')
    assert not r['report']['features']['newly_in_error']
    for s,out in zip(steps,r['results']):
        if s['command'].startswith('solid.'):
            assert out.get('changed_bodies') or out.get('created_bodies'),(s,out)
    return r['results']


def make(name,steps,orient,params=None):
    print(name,flush=True)
    with sc.headless(allow_paths=[str(ROOT)]) as d:
        run(d,steps)
        body,=d.measure()['bodies']
        assert body['closed'] and body['name']==name
        for key,val in (params or {}).items():
            original=body['bbox']
            def change(value):
                result=run(d,[step('set_parameter',name=key,value=value),step('measure')])[-1]['bodies'][0]
                if key=='PCD':
                    assert sum(abs(abs(h['center'][0])-value/2**1.5)<.001 for h in d.cmd.inspect.holes()['holes'])==4
                return result
            changed,restored=map(change,val)
            assert changed['closed'] and restored['closed'] and restored['bbox']==original
            if key!='PCD':assert abs(changed['volume_mm3']-body['volume_mm3'])>.01
        thickness=d.cmd.inspect.thickness(min=1)['thinnest']['thickness']
        d.cmd.inspect.thickness(clear=True)
        print('  mm',body['bbox'],'min sampled',round(thickness,2),'vol',round(body['volume_mm3']))
        paths=[CAD/f'{name}.sc',CAD/f'{name}.step',CAD/f'{name}.stl']
        run(d,[step('file.save' if p.suffix=='.sc' else 'file.export',path=str(p),overwrite=True,
                    **({} if p.suffix=='.sc' else {'chord':.016})) for p in paths])
    mesh=tm.load(paths[2]);assert mesh.is_volume and mesh.body_count==1
    mesh.apply_transform(tm.transformations.rotation_matrix(np.radians(orient[1]),orient[0]))
    mesh.apply_translation(-mesh.bounds[0]);mesh.export(STL/f'{name}.stl')


X,Y,Z=np.eye(3).tolist()
def main():
    for p in [CAD,STL]:p.mkdir(exist_ok=True)
    builds={'Neck':(fixed,(Y,90)), 'Spacer':(spacer,(X,90)), 'Dock':(dock,(Z,0)),
            'Bezel':(bezel,(X,180)), 'Rotor':(rotor,(Z,0)), 'Coupon':(coupon,(Z,0)),
            'Wing':(carrier,(Z,0)),'Jaw':(jaw,(X,-90)), 'JawMirror':(lambda:opposite(jaw),(X,-90)), 'Cap':(cap,(Z,0)),
            'CapMirror':(lambda:opposite(cap),(Z,0)),
            **{f'Lift{n}':(lambda n=n:shim(n),(Z,0)) for n in [1,2,4,8]}}
    for name,(make_steps,orient) in builds.items():
        if len(sys.argv)==1 or name in sys.argv:
            make(name,make_steps(),orient,{'PCD':(14.4,14)} if name in ['Rotor','Neck','Spacer'] else {})


if __name__=='__main__':main()
