"""Render 35 fixed development conditions. Score separately after files are frozen."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from fixtures import OLD, WORK, read, save, hashfile, HERE
from clipped_cast import estimate_cast, apply_cast


def load(path):
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB'))


def render_curve(folder,second):
    import torch
    from tone_response import Response,apply_curve,adjust_key
    torch.set_num_threads(2)
    w = WORK/'curve-b1'
    info = read(w/'fit.json')
    model = Response(w/'tone.npz',info['weights'])
    if second:
        refkeys = []
        for path in sorted((HERE.parents[2]/'.downloads/coco/images').glob('*.jpg'))[:256]:
            with Image.open(path) as im:
                a = np.asarray(im.convert('RGB').resize((64,64)))
            refkeys.append(np.median(a@np.array([.2126,.7152,.0722]))/255.)
        center = float(np.median(refkeys))
        spread = float(np.median(abs(np.array(refkeys)-center)))
        print(center,spread,flush=True)
    def infer(a,c):
        offset,evidence = estimate_cast(c)
        if offset is not None:
            return apply_cast(a,offset),dict(method='cast',shift=offset.tolist())
        curve = model.curve(c)
        shift = 0.
        if second:
            curve,shift = adjust_key(c,curve,center,spread)
        return apply_curve(a,curve),dict(method='curve',correction=shift,
                                          knots=np.round(curve,6).tolist())
    render(folder,infer)


def render(folder,infer):
    identity = read(OLD/'m1/frozen.json')['inputs']
    if hashfile(OLD/'inputs.json')!=identity:
        raise ValueError('inputs changed')
    folder.mkdir()
    out = {}
    for r in read(OLD/'inputs.json'):
        k = r['id']
        a,c = OLD/'A'/(k+'.png'),OLD/'C'/(r['ref']+'.png')
        if hashfile(a)!=r['A'] or hashfile(c)!=r['C']:
            raise ValueError('source changed')
        x,meta = infer(load(a),load(c))
        dest = folder/(k+'.png')
        Image.fromarray(x).save(dest,compress_level=1)
        out[k]=dict(meta=meta,sha=hashfile(dest))
    save(folder/'frozen.json',dict(inputs=identity,outputs=out))


def summary(data,arms):
    candidate = np.asarray([r['candidate']['mae'] for r in data])
    means = {m:{key:round(float(np.mean([r[m][key] for r in data])),6)
                for key in ('mae','de00')} for m in [*arms,'candidate']}
    vs = {}
    for m in arms:
        base = np.asarray([r[m]['mae'] for r in data])
        gaps = candidate-base
        def keys(mask):
            return [r['id'] for r,yes in zip(data,mask) if yes]
        vs[m] = dict(wins=keys(gaps<-.1),losses=keys(gaps>.1),ties=keys(abs(gaps)<=.1),
                     severe=keys((gaps>5)&(gaps>base*.25)))
    return dict(n=len(data),means=means,vs=vs)


def score(folder):
    sys.path.insert(0,str(HERE.parent/'cross30'))
    import measure
    result = []
    frozen = read(folder/'frozen.json')
    truth = read(OLD/'measured.json')
    for r,row in zip(read(OLD/'inputs.json'),truth['rows'],strict=True):
        k = row['id']
        path = folder/(k+'.png')
        if k!=r['id'] or hashfile(path)!=frozen['outputs'][k]['sha']:
            raise ValueError(k)
        if k not in truth['audit']['answers']:
            continue
        ans = OLD/'D'/(k+'.png')
        if hashfile(ans)!=truth['audit']['answers'][k]:
            raise ValueError('changed truth')
        x = measure.load(path)
        a = measure.load(OLD/'A'/(k+'.png'))
        s = measure.stats(x,measure.load(ans),a)
        print(k,'RGB',round(s['mae'],2),'bias',round(s['y_bias'],2), 'tuned',round(row['tuned']['mae'],2),flush=True)
        result.append(dict(row,candidate=s))
    out = dict(rows=result,frozen=hashfile(folder/'frozen.json'),
               lut=summary(result[:15],measure.LUT),paired=summary(result[15:],measure.ARMS))
    save(folder/'measured.json',out)
    print(out['lut']['means'])
    for m in ['original','tuned','jianying']:
        print(m,out['lut']['vs'][m])


if __name__=='__main__':
    dest = WORK/sys.argv[2]
    if sys.argv[1]=='score':
        score(dest)
    elif sys.argv[1] in ('b1','b2'):
        render_curve(dest,sys.argv[1]=='b2')
    else:
        raise ValueError('unknown mode')
