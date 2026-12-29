# /// script
# requires-python = ">=3.11"
# dependencies = ["solidcraft==0.64.0", "trimesh", "scipy", "numpy", "pillow", "networkx"]
# ///
"""Read the shipped X2D toolpaths, including spare shims and non-printing moves."""
from collections import Counter
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np
import trimesh as tm
from package import PRINT, STL, layout


def verify(name, positions):
    with ZipFile(PRINT/f'{name}.gcode.3mf') as z:
        assert z.testzip() is None
        cfg=json.loads(z.read('Metadata/project_settings.config'))
        meta=ET.fromstring(z.read('Metadata/slice_info.config'))
        data={n.get('key'):n.get('value') for n in meta.iter('metadata')}
        assert data['outside']=='false' and not meta.findall('.//warning')
        assert cfg['printer_model']=='Bambu Lab X2D' and cfg['curr_bed_type']=='Textured PEI Plate'
        assert cfg['wall_loops']=='4' and cfg['layer_height']=='0.2' and cfg['sparse_infill_pattern']=='gyroid'
        raw=z.read('Metadata/plate_1.gcode')
        assert hashlib.md5(raw).hexdigest()==z.read('Metadata/plate_1.gcode.md5').decode().lower()
    black=name.startswith('01')
    assert meta.find('.//filament').get('tray_info_idx')==('GFA00' if black else 'GFA01')
    assert cfg['enable_support']==('1' if black else '0')
    rate=math.pi*.875**2*float(cfg['filament_density'][0])/1000
    names=[part for part,_,_ in positions]
    boxes=np.array([tm.load(STL/f'{part}.stl').bounds+[x,y,0] for part,x,y in positions])
    plate=tm.load(PRINT/f'{name}.stl')
    assert plate.is_volume and plate.body_count==len(boxes)
    counts=Counter();walls=[];x=y=0;role=''
    for line in raw.decode().split('; CHANGE_LAYER',1)[1].splitlines():
        if line.startswith('; Z_HEIGHT: '):height=float(line[12:])
        if line.startswith('; FEATURE: '):role=line[11:]
        if not line.startswith(('G1 ','G2 ','G3 ')) or not (' X' in line or ' Y' in line):continue
        move=dict(re.findall(r'([XYE])([-\d.]+)',line.split(';')[0]))
        x,y=float(move.get('X',x)),float(move.get('Y',y));e=float(move.get('E',0))
        if e<=0:continue
        if role=='Outer wall':walls.append([x,y,height])
        key='support' if role.startswith('Support') else ('Lift'+str(2**int((x-133)/16)) if not black and x>132 else 'part')
        counts[key]+=rate*e
    points=np.array(walls)
    origin=np.round((points.min(0)+points.max(0)-plate.extents)/2,2);origin[2]=0
    points-=origin
    for part,(low,high) in zip(names,boxes):
        mask=((points[:,:2]>=low[:2]-.1)&(points[:,:2]<=high[:2]+.1)).all(1)
        levels=np.unique(points[mask,2]);assert abs(levels[0]-.2)<.001 and abs(levels[-1]-high[2])<.11,part
    assert abs(sum(counts.values())-float(data['weight']))<.1
    print(name,len(boxes),'first/last walls OK',data['prediction'],'s',data['weight'],'g',dict(counts))
    return counts


if __name__=='__main__':
    material=sum((verify(k,v) for k,v in layout().items()),Counter())
    for n in range(10):
        installed=material['part']+sum(material[f'Lift{h}'] for h in [1,2,4,8] if h&n)
        print('Lift',n,round(installed,2),'g')
        assert installed<100
