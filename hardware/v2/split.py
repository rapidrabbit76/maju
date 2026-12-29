# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "trimesh", "scipy", "numpy", "pillow", "networkx"]
# ///
"""Plates grouped by what gets redesigned together. `check` reads the sliced files back."""
from collections import Counter
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np
import trimesh as tm
from package import PRINT, STL

SPLIT=PRINT/'Split'
PLATES={
    '01_Servo_Black':[('Dock',0,0),('Bezel',58,0),('Spacer',58,62)],
    '02_Neck_Rotor_Black':[('Rotor',0,0),('Neck',0,40)],
    '03_Phone_Grip_Black':[('Wing',0,0),('Wing',72,0),
                           *[(n,34*i,68) for i,n in enumerate(['Jaw','Jaw','JawMirror','JawMirror'])]],
    '04_Redmi_White':[(n,23*i,30*j) for i,n in enumerate(['Cap','CapMirror']) for j in range(2)]
                     +[(f'Lift{n}',48+16*i,24*j) for i,n in enumerate([1,2]) for j in range(4)],
    '05_Thick_Phone_White':[(f'Lift{n}',16*i,24*j) for i,n in enumerate([4,8]) for j in range(4)],
}


def build():
    SPLIT.mkdir(exist_ok=True)
    for name,positions in PLATES.items():
        solids=[tm.load(STL/f'{p}.stl').apply_translation([x,y,0]) for p,x,y in positions]
        for i,m in enumerate(solids):
            for other in solids[:i]:
                assert max(np.maximum(m.bounds[0]-other.bounds[1],other.bounds[0]-m.bounds[1])[:2])>=5,name
        file=SPLIT/f'{name}.stl';tm.util.concatenate(solids).export(file)
        plate=tm.load(file);assert plate.is_volume and plate.body_count==len(positions)
        print(name,plate.body_count,plate.extents.round(1),round(plate.volume/1000,2),'cm3')


def check(folder,bed):
    used=Counter()
    for name,positions in PLATES.items():
        used.update(p for p,_,_ in positions)
        black=name.endswith('Black')
        with ZipFile(folder/f'{name}.gcode.3mf') as z:
            assert z.testzip() is None
            cfg=json.loads(z.read('Metadata/project_settings.config'))
            meta=ET.fromstring(z.read('Metadata/slice_info.config'))
            raw=z.read('Metadata/plate_1.gcode')
            assert hashlib.md5(raw).hexdigest()==z.read('Metadata/plate_1.gcode.md5').decode().lower()
        data={n.get('key'):n.get('value') for n in meta.iter('metadata')}
        warnings=[w.attrib for w in meta.findall('.//warning')]
        assert data['outside']=='false' and not warnings,(name,warnings)
        assert cfg['printer_model']=='Bambu Lab X2D' and cfg['curr_bed_type']==bed
        assert cfg['wall_loops']=='4' and cfg['layer_height']=='0.2' and cfg['sparse_infill_density'] in ('20%',['20%'])
        assert cfg['enable_support']==('1' if black else '0')
        assert meta.find('.//filament').get('tray_info_idx')==('GFA00' if black else 'GFA01')
        rate=math.pi*.875**2*float(cfg['filament_density'][0])/1000
        grams=Counter();walls=[];x=y=height=0;role=''
        for line in raw.decode().split('; CHANGE_LAYER',1)[1].splitlines():
            if line.startswith('; Z_HEIGHT: '):height=float(line[12:])
            if line.startswith('; FEATURE: '):role=line[11:]
            if not line.startswith(('G1 ','G2 ','G3 ')) or not (' X' in line or ' Y' in line):continue
            move=dict(re.findall(r'([XYE])([-\d.]+)',line.split(';')[0]))
            x,y=float(move.get('X',x)),float(move.get('Y',y));e=float(move.get('E',0))
            if e<=0:continue
            if role=='Outer wall':walls.append([x,y,height])
            grams['support' if role.startswith('Support') else 'part']+=rate*e
        boxes=np.array([tm.load(STL/f'{p}.stl').bounds+[px,py,0] for p,px,py in positions])
        points=np.array(walls)
        size=boxes[:,1].max(0)-boxes[:,0].min(0)
        origin=np.round((points.min(0)+points.max(0)-size)/2,2);origin[2]=0
        points-=origin
        for (part,_,_),(low,high) in zip(positions,boxes):
            mask=((points[:,:2]>=low[:2]-.1)&(points[:,:2]<=high[:2]+.1)).all(1)
            levels=np.unique(points[mask,2])
            assert abs(levels[0]-.2)<.001 and abs(levels[-1]-high[2])<.11,(name,part)
        assert abs(sum(grams.values())-float(data['weight']))<.1
        print(bed,name,'OK',round(int(data['prediction'])/60),'min',data['weight'],'g',
              {k:round(v,2) for k,v in grams.items()})
    assert used==Counter(Dock=1,Bezel=1,Spacer=1,Rotor=1,Neck=1,Wing=2,Jaw=2,JawMirror=2,Cap=2,CapMirror=2,
                         Lift1=4,Lift2=4,Lift4=4,Lift8=4)


if __name__=='__main__':
    if 'check' in sys.argv:
        check(SPLIT,'Textured PEI Plate')
        check(SPLIT/'SuperTack','Supertack Plate')
    else:build()
