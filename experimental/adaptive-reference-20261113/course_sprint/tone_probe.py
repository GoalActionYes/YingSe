"""Estimate a shared response from photographic statistics, without label lookup."""
import numpy as np
import torch

COUNT = 4096
KNOTS = 17
BINS = 9


def sample_pairs(a, n=COUNT):
    # No image resize. Half of the pairs are horizontal, half vertical.
    h,w = a.shape[:2]
    if min(h,w)<2:
        raise ValueError('insufficient extent')
    p = np.arange(n)
    # Fixed seed and offsets to avoid grid aliasing or request-dependent output.
    rng = np.random.default_rng(6689)
    y = rng.integers(0,h-1,n)
    x = rng.integers(0,w-1,n)
    return np.stack([a[y,x], a[y+p%2,x+1-p%2]],axis=1)


def gray(rgb):
    return .2126*rgb[...,0]+.7152*rgb[...,1]+.0722*rgb[...,2]


def neutral(device):
    axis = torch.linspace(0,1,KNOTS,device=device)
    return torch.stack([axis,axis,axis,torch.ones_like(axis)],dim=-1)


def render(samples,curve):
    """BxNx3 RGB to RGB, with saturation applied around the neutral locus."""
    y = gray(samples).unsqueeze(-1)
    index = (y*(KNOTS-1)).clamp(0,KNOTS-1)
    lo = index.long().clamp(0,KNOTS-2)
    t = index-lo
    a = torch.gather(curve,1,lo.expand(-1,-1,4))
    b = torch.gather(curve,1,(lo+1).expand(-1,-1,4))
    params = a+t*(b-a)
    return ((samples-y)*params[:,:,3:]+params[:,:,:3]).clamp(0,1)


def encode(samples):
    """Features over RGB8 pairs. The first group doesn't require neighbors."""
    n = samples.shape[0]
    samples = samples.float()/255
    x = samples[:,:,0]
    y = gray(x)
    avg = y.unsqueeze(-1)
    diff = x-avg
    quant = torch.tensor([.001,.01,.05,.15,.25,.5,.75,.85,.95,.99,.999],device=x.device)
    marginal = torch.quantile(torch.cat([x,avg],dim=-1),quant,dim=1).permute(1,0,2).reshape(n,-1)
    mean_clip = torch.cat([(x==0).float(), (x==1).float()],dim=-1).mean(dim=1).sqrt()
    b = torch.clamp((y*BINS).long(),max=BINS-1)
    def pool(v):
        out = v.new_zeros(n,BINS,v.shape[-1])
        return out.scatter_add_(1,b.unsqueeze(-1).expand_as(v),v)
    count = pool(torch.ones_like(avg))
    # Keep sparse bins from dominating the output.
    denom = count.clamp_min(16)
    chroma = pool(torch.cat([diff,diff.abs(),diff.square()],dim=-1))/denom
    chroma = torch.cat([chroma[:,:,:6],chroma[:,:,6:].sqrt()],dim=-1)
    base = torch.cat([marginal,mean_clip,(count/x.shape[1]).sqrt().flatten(1),
                      chroma.flatten(1)],dim=1)
    dx = samples[:,:,1]-x
    dy = gray(dx).unsqueeze(-1)
    small = (dy.abs()*255).clamp(max=32)
    # A shared tone curve changes the color of local gradients. Flat and
    # highly textured regions have different reliability. Limit large edges.
    rate = torch.cat([torch.log1p(small),(small<.49).float(),(small<1.5).float(),
                      (small>5).float(),(small>15).float()],dim=-1)
    rate = pool(rate)/denom
    slide = (dx*dy/(dy.square()+(.01**2))).clamp(-2,3)
    active = (dy.abs()>.01).float()
    slope = pool(slide*active)/pool(active).clamp_min(12)
    noise = (dx-dy).abs().mul(255).clamp(max=12)
    variation = pool(torch.log1p(noise))/denom
    micro = torch.cat([rate,slope,variation],dim=-1).flatten(1)
    return base,micro
