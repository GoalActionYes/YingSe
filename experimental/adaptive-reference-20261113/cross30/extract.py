"""Extract middle frame, verify identity and temporal order against A."""
import sys
import subprocess
from pathlib import Path
from PIL import Image
import numpy as np
import json
from prepare import FF, digest


def small(im):
    return np.asarray(im.convert('L').resize((96,64)),dtype=float).flatten()


def extract(d,tag):
    f=d/'delivery'/(tag+'.mp4')
    z=d/tag
    z.mkdir(exist_ok=True)
    rows=json.loads((d/'inputs.json').read_text(encoding='utf8'))
    base=np.stack([small(Image.open(d/'A'/(r['id']+'.png'))) for r in rows])
    out={'sha':digest(f),'rows':{}}
    for n,r in enumerate(rows):
        t=str(n*5+2.5)
        a=subprocess.check_output([str(FF),'-v','error','-ss',t,'-i',str(f),'-frames:v','1',
            '-pix_fmt','rgb24','-f','rawvideo','pipe:1'])
        if len(a)!=768*512*3:
            raise ValueError('unexpected dimensions or duration')
        x=Image.frombytes('RGB',(768,512),a)
        corr=np.corrcoef(np.vstack([small(x),base]))[0,1:]
        if corr[n]<.65 or corr[n]<max(corr)-1e-6:
            raise ValueError((r['id'],corr[n],corr.argmax()+1))
        target=np.array(Image.open(d/'A'/(r['id']+'.png')),dtype=float)
        mae=np.abs(np.asarray(x)-target).mean()
        path=z/(r['id']+'.png')
        x.save(path)
        out['rows'][r['id']]=dict(sha=digest(path),corr=float(corr[n]),change=float(mae))
    print(tag,'min corr',min(r['corr'] for r in out['rows'].values()),
          'mean RGB change',np.mean([r['change'] for r in out['rows'].values()]))
    (z/'manifest.json').write_text(json.dumps(out,indent=2),encoding='utf8')


if __name__=='__main__':
    extract(Path(sys.argv[1]),sys.argv[2])
