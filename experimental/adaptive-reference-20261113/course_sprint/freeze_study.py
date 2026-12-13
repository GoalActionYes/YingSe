"""Reserve and render in source order. No scoring dependencies or design labels."""
import sys
from pathlib import Path
import time

from PIL import Image
import torch
import numpy as np
from fixtures import HERE,OLD,STUDY,WORK,read,save,hashfile
from frozen import CHECKSUM,load_model,prepare,apply

EXPECTED = 'b5749a23edc94b3717e578acb50ee19e1472ec25b9f52c69b6fc7b2e18890923'


def verify():
    from development import render
    model = load_model(WORK/'curve-b1/tone.npz')
    def infer(a,c):
        meta = prepare(model,c)
        return apply(a,meta),meta
    folder = WORK/'repeated-development'
    render(folder,infer)
    for r in read(OLD/'inputs.json'):
        key = r['id']+'.png'
        if hashfile(folder/key)!=hashfile(WORK/'develop-b2'/key):
            raise ValueError('reproduction mismatch '+key)
    print('all 35 frozen outputs reproduced')


def reserved():
    sys.path.insert(0,str(HERE.parent/'cross30'))
    from predict import render,SpatialEngine,Original
    if hashfile(STUDY/'inputs.json')!=EXPECTED:
        raise ValueError('reserved files changed')
    inputs = read(STUDY/'inputs.json')
    model = load_model(WORK/'curve-b1/tone.npz')
    engines = {'tuned':SpatialEngine('multiref-v1'),'app8':SpatialEngine('app8'),'author':Original()}
    weights = {k:e.checkpoint_sha for k,e in engines.items()}
    if weights!=read(OLD/'m1/frozen.json')['weights']:
        raise ValueError('control model mismatch')
    weights['candidate'] = CHECKSUM
    dest = STUDY/'outputs'
    dest.mkdir()
    records = {}
    start = time.monotonic()
    for r in inputs:
        k = r['id']
        a,c = STUDY/'A'/(k+'.png'),STUDY/'C'/(k+'.png')
        if hashfile(a)!=r['A'] or hashfile(c)!=r['C']:
            raise ValueError(k)
        x,y = [np.array(Image.open(p).convert('RGB')) for p in (a,c)]
        key = prepare(model,y)
        candidate = apply(x,key)
        info = render(dest/k,engines,x,y)
        p = dest/k/'candidate.png'
        Image.fromarray(candidate).save(p)
        info['sha']['candidate'] = hashfile(p)
        info['prediction'] = key
        records[k] = info
        print(k,flush=True)
    save(dest/'frozen.json',dict(inputs=EXPECTED,weights=weights,outputs=records,
                                 elapsed=round(time.monotonic()-start,4)))


if __name__=='__main__':
    torch.set_num_threads(2)
    if sys.argv[1]=='repeat':
        verify()
    elif sys.argv[1]=='reserved':
        reserved()
    else:
        raise ValueError('unknown action')
