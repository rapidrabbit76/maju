# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "trimesh", "scipy", "numpy", "pillow", "networkx"]
# ///
from itertools import product
import sys
import numpy as np
import solidcraft as sc
import trimesh as tm
from PIL import Image
from build import CAD,ROOT,STL,step,run,box,soften,drill

PRINT=ROOT/'Print'


def layout():
    black=[('Dock',0,0),('Bezel',58,0),('Neck',115,0),('Spacer',158,0),('Rotor',58,62),
           ('Wing',0,100),('Wing',74,100)]
    black.extend((name,148+32*i,100+24*j) for i,name in enumerate(['Jaw','JawMirror']) for j in range(2))
    white=[(name,23*i,30*j) for i,name in enumerate(['Cap','CapMirror']) for j in range(2)]
    white.extend((f'Lift{n}',48+16*i,24*j) for i,n in enumerate([1,2,4,8]) for j in range(4))
    return {'01_Black':black,'02_White':white}


def plates():
    PRINT.mkdir(exist_ok=True)
    for name,positions in layout().items():
        solids=[tm.load(STL/f'{p}.stl').apply_translation([x,y,0]) for p,x,y in positions]
        for i,m in enumerate(solids):
            for other in solids[:i]:
                assert max(np.maximum(m.bounds[0]-other.bounds[1],other.bounds[0]-m.bounds[1])[:2])>=5
        plate=tm.util.concatenate(solids);file=PRINT/f'{name}.stl';plate.export(file)
        actual=tm.load(file);assert actual.is_volume and actual.body_count==len(positions)
        print(name,actual.body_count,actual.extents,round(actual.volume/1000,3))


def items(a,b,lift):
    for n in ['Neck','Spacer','Bezel','Dock','Rotor']:yield n,n,1,0,0,0
    for i in (-1,1):
        yield 'Wing',f'Wing {i}',i,i*a,0,0
        for j in (-1,1):
            suf='Mirror' if i!=j else ''
            label=('L' if i<0 else 'R')+('T' if j>0 else 'B')
            yield 'Jaw'+suf,label+' Jaw',j,i*a,j*b,0
            yield 'Cap'+suf,label+' Cap',j,i*a,j*b,lift
            z=24.5
            for h in [8,4,2,1]:
                if h&lift:
                    yield f'Lift{h}',label+f' Lift{h}',j,i*a-(10*j if i!=j else 0),j*b,z
                    z+=h


def place(angle,exploded=False):
    turn=tm.transformations.rotation_matrix(np.radians(-angle),[0,0,1])
    for part,name,s,x,y,z in items(80,39,3):
        m=np.diag([s,s,1,1]).astype(float);m[:3,3]=x,y,z
        if exploded:
            m[:3,3]+=dict(Neck=[0,-24,-44],Spacer=[0,-40,-44],Dock=[0,0,-35],Bezel=[0,0,-2],
                           Rotor=[0,0,26]).get(part,[np.sign(x)*11,np.sign(y)*20,36+(30 if 'Cap' in name else 13 if 'Lift' in name else 0)])
        if part not in ['Neck','Spacer','Bezel','Dock']:m=turn@m
        yield step('file.insert_step',name=name,path=str(CAD/(part+'.step')),matrix=m.tolist(),link=False)


def appearance(names,color):
    return step('appearance.assign',bodies=names,color=color)


def phone(angle):
    yield box('STS3215 proxy',[-12.4,-10.2,-33.1],[12.4,35.2,-4.3],'new')
    yield step('solid.cylinder',name='Horn',body_name='Horn',operation='new',base=[0,0,-4.3],diameter=20,height=4.3)
    yield appearance(['STS3215 proxy'],'#252a36')
    yield appearance(['Horn'],'#bcc6cc')
    yield box('Redmi',[-79.605,-37.605,18],[79.605,37.605,26.1],'new')
    yield soften('Glass corners',8,*[[x,y,22] for x,y in product([-79.605,79.605],[-37.605,37.605])])
    yield appearance(['Redmi'],'#10141d')
    yield box('Plug',[79.605,-6,18.5],[96,6,25.6],'new')
    yield appearance(['Plug'],'#536479')
    if angle:
        yield step('solid.move',name='Portrait',bodies=['Redmi','Plug'],axis=[0,0,1],angle=-90,origin=[0,0,0])
        for name,r,z,color in [('Lens',25,26.1,'#293548'),('Iris',18,26.3,'#eb902f'),('Pupil',7,26.5,'#fff0a9')]:
            yield step('solid.cylinder',name=name,body_name=name,operation='new',base=[0,0,z],radius=r,height=.2)
            yield appearance([name],color)
    else:
        for i in [-1,1]:
            name='Eye'+str(i)
            yield box(name,[i*34-12,-16,26.1],[i*34+12,16,26.4],'new')
            yield soften(name+' blend',9,*[[i*34+x,y,26.25] for x,y in product([-12,12],[-16,16])])
            yield appearance([name],'#caf5f9')


def render(angle,exploded=False):
    label='Exploded' if exploded else 'Portrait' if angle else 'Landscape'
    with sc.headless(allow_paths=[str(ROOT)]) as d:
        imps=run(d,place(angle,exploded))
        assert len(imps)==23
        names=[x['created_bodies'][0] for x in imps]
        if not exploded:
            r=d.cmd.inspect.interference();print(label,len(imps),r['count'],r['pairs_not_checked'],str(r['interferences'])[:200]);assert not r['count'] and not r['pairs_not_checked']
            run(d,[step('file.export',path=str(CAD/f'{label}.step'),overwrite=True),
                   step('file.save',path=str(CAD/f'{label}.sc'),overwrite=True)])
            if not angle:
                d.screenshot(camera=dict(target=[0,-18,-13],frame={'front':[0,0,-1],'top':[0,1,0]},yaw=.50,pitch=.25,distance=238),
                             width=1350,height=900,grid=False,axes=False,path=str(ROOT/'Rear.png'),labels='bodies')
        light=[n for n in names if 'Cap' in n or 'Lift' in n]
        run(d,[appearance(light,'#fff8e7'),appearance([n for n in names if n not in light],'#455568')])
        if not exploded:run(d,phone(angle))
        view=dict(target=[0,-13 if not angle else -6,-5],frame={'front':[0,0,1],'top':[0,1,0]},yaw=-.4,pitch=.23,distance=255 if angle else 220)
        if exploded:view.update(target=[0,-12,16],yaw=-.74,pitch=.43,distance=346)
        d.screenshot(camera=view,width=1450,height=1160,axes=False,grid=False,path=str(ROOT/f'{label}.png'))


if __name__=='__main__':
    if 'plates' in sys.argv:plates()
    else:
        render(0);render(90);render(0,True)
        frame=Image.new('RGB',(2360,1160))
        for i,label in enumerate(['Landscape','Portrait']):
            img=Image.open(ROOT/f'{label}.png');frame.paste(img.crop((0 if not i else 270,0,1450 if not i else 1180,1160)),(0 if not i else 1450,0))
        frame.resize((1416,696),Image.Resampling.LANCZOS).save(ROOT/'Preview.png')
