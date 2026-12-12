"""Exploratory W06 after viewing, separate from frozen thresholds. No ranking."""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from score_photo_panel import WEB_BOX, PLAYER, load, sha, align, ensure


def main(root):
    key = 'W06'
    src = root/'public-a'/key
    off, on = [root/'native'/(key+'-'+s+'.jpg') for s in ('selected','100')]
    panels = {m:load(src/(m+'.png')).crop(WEB_BOX).resize((621,414),Image.Resampling.LANCZOS)
              for m in ('original','palette','author','tuned')}
    panels.update(off=load(off).crop(PLAYER),on=load(on).crop(PLAYER))
    corr,err = align(panels['off'],panels['original'])
    ensure(corr>.98 and err<5,'preview baseline')
    data = {'scope':'Exploratory. No truth. Native on relative to off only.',
            'off_sha':sha(off),'on_sha':sha(on),'regions':{}}
    for name,box in dict(dome=(315,110,387,145),facade=(194,206,459,320),
                         sky=(75,40,200,150)).items():
        rgb = {m:np.asarray(p.crop(box),dtype=float).mean((0,1)) for m,p in panels.items()}
        values = {}
        for m,v in rgb.items():
            d = v-rgb['off' if m in ('on','off') else 'original']
            values[m] = dict(mean_rgb=v.round(2).tolist(),shift_rb=round(float(d[0]-d[2]),2),
                             shift_y=round(float(d@[.2126,.7152,.0722]),2))
        data['regions'][name]=dict(box=box,results=values)
        print(name,[(m,v['shift_rb'],v['shift_y']) for m,v in values.items()])
    (root/'stone.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main(Path(sys.argv[1]))
