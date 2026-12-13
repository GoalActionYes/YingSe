"""Reference-only tone inference. No access to any evaluation manifest."""
from pathlib import Path
import hashlib

import numpy as np
import torch
from torch.nn import functional as F

from .tone_probe import KNOTS, encode, neutral, sample_pairs


class Response:
    def __init__(self, path, digest):
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError('changed calibration')
        import io
        with np.load(io.BytesIO(data),allow_pickle=False) as f:
            self.p = {key:torch.from_numpy(f[key]) for key in f.files}

    @torch.no_grad()
    def curve(self, image):
        x = torch.from_numpy(sample_pairs(image)).unsqueeze(0)
        q = torch.cat(encode(x),dim=1)
        q = ((q-self.p['mean'])/self.p['std']).clamp(-5,5)
        for key in ['0','3','6','8']:
            q = F.linear(q,self.p[key+'.weight'],self.p[key+'.bias'])
            if key!='8':
                q = F.silu(q)
        f = neutral('cpu')+q.view(KNOTS,4)*torch.tensor([.12,.12,.12,.38])
        f[:,:3] = f[:,:3].clamp(0,1).cummax(dim=0).values
        f[:,3] = f[:,3].clamp(.12,1.65)
        if not torch.isfinite(f).all():
            raise ValueError('bad calibration')
        return f.numpy()


def apply_curve(rgb, curve):
    if curve.shape!=(KNOTS,4) or not np.isfinite(curve).all():
        raise ValueError('curve')
    result = np.empty_like(rgb)
    for start in range(0,len(rgb),128):
        x = rgb[start:start+128].astype(np.float32)/255
        y = (.2126*x[:,:,0]+.7152*x[:,:,1]+.0722*x[:,:,2])[:,:,None]
        index = np.clip(y*(KNOTS-1),0,KNOTS-1)
        lo = np.minimum(index.astype('int32'),KNOTS-2)
        t = index-lo.astype(np.float32)
        f = curve[lo[:,:,0]]*(1-t)+curve[lo[:,:,0]+1]*t
        out = f[:,:,:3]+(x-y)*f[:,:,3:]
        result[start:start+128] = np.rint(out*255).clip(0,255).astype('uint8')
    return result

def adjust_key(reference,curve,center,spread):
    """Bound the median discrepancy. Preserve the black and white endpoints."""
    y = np.asarray([.2126,.7152,.0722],dtype=np.float32)
    observed = float(np.median(reference.astype(np.float32)@y))/255.
    axis = np.linspace(0,1,KNOTS)
    locus = curve[:,:3]@y
    recovered = float(np.interp(observed,locus,axis))
    gap = abs(recovered-center)
    if gap<=spread:
        return curve,0.
    weight = 1-(spread/gap)**2
    shift = (observed-np.interp(center,axis,locus))*weight
    shape = axis*(1-axis)**2/(center*(1-center)**2)
    fixed = curve.copy()
    adjusted = curve[:,:3]+shift*shape[:,None]
    fixed[:,:3] = np.maximum.accumulate(np.clip(adjusted,curve[0,:3],curve[-1,:3]),axis=0)
    return fixed,float(shift)
