"""Controlled sensitivity test before fitting anything. No benchmark photo is read."""
import hashlib
from pathlib import Path
import time

import numpy as np
from PIL import Image
import torch

from fixtures import ROOT,WORK,save,hashfile
from tone_probe import sample_pairs,neutral,encode,render,KNOTS


def sources():
    images = sorted((ROOT/'.downloads/coco/images').glob('*.jpg'))
    if len(images)!=360:
        raise ValueError('source count')
    entries,patches = [],[]
    for path in images:
        with Image.open(path) as f:
            patches.append(sample_pairs(np.asarray(f.convert('RGB'))))
        entries.append([path.stem,hashfile(path)])
    if len({e[1] for e in entries})!=360:
        raise ValueError('duplicate sources')
    return torch.as_tensor(np.stack(patches),device='cuda'),entries


def simulate(n,device):
    """A continuous synthetic prior. No supplied or downloaded LUTs."""
    def rand(width=1):
        return 2*torch.rand(n,1,width,device=device)-1
    y = neutral(device)[None,:,:1]
    # Generalized monotone toe and shoulder in display code space.
    k = torch.exp(.47*rand()+.12)
    ev = .92*rand()
    sigmoid = torch.sigmoid(k*torch.logit(y,eps=1e-5)+ev)
    black = .10*rand()
    white = 1+.10*rand()
    base = black+sigmoid*(white-black)
    def chroma():
        s = rand(3)
        return s-s.mean(-1,keepdim=True)
    a = chroma()*.115
    b = chroma()*.105
    high = chroma()*.095
    tint = (1-y)**2*a+2*y*(1-y)*b+y**2*high+.075*chroma()
    cast = (base+tint).clamp(0,1)
    sat = (.95+.52*rand()+.18*rand()*(2*y-1)).clamp(.14,1.65)
    return torch.cat([cast,sat],dim=2)


def simulated_data(pairs,count,seed,batch=64):
    torch.manual_seed(seed)
    device = pairs.device
    result = []
    for start in range(0,len(pairs)*count,batch):
        idx = torch.arange(start,min(start+batch,len(pairs)*count),device=device)%len(pairs)
        x = pairs[idx]
        f = simulate(len(idx),device)
        y = render(x.view(len(idx),-1,3).float()/255, f)
        bytes_y = (y*255).round().view_as(x)
        base,grad = encode(bytes_y)
        result.append((base,grad,f))
    return [torch.cat(t) for t in zip(*result)]


def score(truth,guess):
    ident = neutral(truth.device)[None,:,:3]
    a,b = truth[:,:,:3]-ident,guess[:,:,:3]-ident
    power = a.abs().mean((1,2))*255
    delta = (a-b).abs().mean((1,2))*255
    strong = power>=10
    ratio = (a*b).sum((1,2))/a.square().sum((1,2)).clamp_min(1e-8)
    return dict(n=len(truth),base=float(power.mean()),mae=float(delta.mean()),
        improvement=float(1-delta.mean()/power.mean()),direction=float((ratio[strong]>0).float().mean()),
        strong=int(strong.sum()),median_response=float(ratio[strong].median()),
        sat_mae=float((truth[:,:,3]-guess[:,:,3]).abs().mean()))


def analogues(train,val,neighbors=16):
    base,grad,f = train
    vb,vg,vf = val
    record = {}
    for name,x,y in [('hist',base,vb),('local',torch.cat([base,grad],1),torch.cat([vb,vg],1))]:
        scale = x.std(0).clamp_min(.015)
        d = torch.cdist(y/scale,x/scale)
        j = d.topk(neighbors,largest=False).indices
        record[name] = score(vf,f[j].mean(1))
    return record


if __name__=='__main__':
    torch.set_num_threads(3)
    start = time.monotonic()
    samples,entries = sources()
    bank = simulated_data(samples[:256],24,706)
    val = simulated_data(samples[256:304],12,707)
    out = analogues(bank,val)
    out['eligible'] = out['local']['improvement']>=.20 and out['local']['direction']>=.8
    out['elapsed_s'] = round(time.monotonic()-start,2)
    print(out)
    out['sources'] = entries
    save(WORK/'sensitivity.json',out)
