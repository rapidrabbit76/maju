# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "trimesh", "numpy", "pillow"]
# ///
import solidcraft as sc
from build import CAD, ROOT, box, command, round_edges, batch


def color(parts, value):
    return command('appearance.assign', bodies=parts, color=value)


def display():
    yield color(['Cradle','Neck','Spacer','Left','Right'], '#f3eee4')
    yield box('Phone', 'Redmi Note 7', [-79.605,-1.7,19.4], [159.21,8.1,75.21])
    yield round_edges('Phone','Rounded phone corners',8,[[x,2,z] for x in [-79.605,79.605] for z in [19.4,94.61]])
    yield color(['Phone'],'#181c27')
    for i,x in enumerate([-34,34]):
        name = f'Eye{i}'
        yield box(name,name,[x-13,-1.85,42],[26,.15,32])
        yield round_edges(name,name+' corners',10,[[a,-1.78,z] for a in [x-13,x+13] for z in [42,74]])
        yield color([name],'#c7efff')
    for i,x in enumerate([-84.6,84.6]):
        for z in [30,85]:
            name = f'Bolt{i}_{z}'
            yield command('solid.cylinder', name=name,body_name=name,operation='new',
                          axis='Y',diameter=5.5,base=[x,-7.4,z],height=2)
            yield round_edges(name,name+' rim',.8,[[x+2.75,-7.4,z]])
            yield command('solid.cylinder', name=name+' socket',operation='cut',targets=[name],
                          axis='Y',diameter=2.3,base=[x,-8,z],height=1.6)
            yield color([name],'#657587')
    yield box('USB','Plug shell',[79.605,-1.65,50.505],[15,8,13])
    yield round_edges('USB','Plug corners',3,[[85,y,z] for y in [-1.65,6.35] for z in [50.505,63.505]])
    yield command('solid.cylinder',name='Lead',body_name='Lead',operation='new',
                  axis='X',diameter=4,base=[94.605,2.35,57.005],height=17)
    yield color(['USB','Lead'],'#293445')


with sc.headless(design=str(CAD/'Redmi7_SO101.sc'), allow_paths=[str(ROOT)]) as d:
    moves = [('Left',[-12,-28,0]),('Right',[12,-28,0]),('Cradle',[0,-6,0]),
             ('Neck',[0,16,-57]),('Spacer',[0,16,-74])]
    batch(d,'Separate five parts for assembly illustration',[
        command('solid.move', bodies=[name], translate=offset, name='Separate '+name) for name,offset in moves])
    d.screenshot(camera={'target':[0,0,12],'yaw':-.55,'pitch':.31,'distance':258},
                 width=1240,height=1100,grid=False,axes=False,labels='bodies',path=str(ROOT/'Exploded.png'))

with sc.headless(design=str(CAD/'Redmi7_SO101.sc'), allow_paths=[str(ROOT)]) as d:
    batch(d,'Add display and screw references only to the render',display())
    r = d.cmd.inspect.interference()
    print('Preview intersections:',r['count'],r['pairs_not_checked'])
    assert r['count']==0 and not r['pairs_not_checked']
    d.screenshot(camera={'target':[6,3,49],'yaw':-.38,'pitch':.26,'distance':178},
                 width=1400,height=920,grid=False,axes=False,path=str(ROOT/'Preview.png'))
