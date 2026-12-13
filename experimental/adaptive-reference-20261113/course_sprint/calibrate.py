"""Fit once on synthetic edits of 256 local COCO images. No benchmark transforms."""
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn

from fixtures import WORK, read, save, hashfile
from prior_diagnostic import simulated_data, sources, score
from tone_probe import neutral,KNOTS


def pack(parts):
    a,b,f = parts
    return torch.cat([a,b],1),f


def main():
    t0 = time.monotonic()
    report = read(WORK/'sensitivity.json')
    if not report['eligible'] or report['local']['direction']<.80 or report['local']['improvement']<.2:
        raise ValueError('Insufficient held-out signal')
    folder = WORK/'curve-b1'
    folder.mkdir()
    torch.set_num_threads(3)
    torch.backends.cuda.matmul.allow_tf32=False
    source,entries = sources()
    if entries!=report['sources']:
        raise ValueError('Calibration photos changed')
    xt,yt = pack(simulated_data(source[:256],384,1607))
    xv,yv = pack(simulated_data(source[256:304],32,1608))
    print('samples',xt.shape,xv.shape,round(time.monotonic()-t0,2),flush=True)
    mean = xt.mean(0)
    scale = xt.std(0).clamp_min(.0125)
    xt = ((xt-mean)/scale).clamp(-5,5)
    xv = ((xv-mean)/scale).clamp(-5,5)
    n = len(xt)
    torch.manual_seed(306)
    device = xt.device
    model = nn.Sequential(nn.Linear(xt.shape[1],256),nn.SiLU(),nn.Dropout(.08),
                          nn.Linear(256,192),nn.SiLU(),nn.Dropout(.05),
                          nn.Linear(192,128),nn.SiLU(),nn.Linear(128,KNOTS*4)).to(device)
    neutral_curve = neutral(device)[None]
    normalizer = xt.new_tensor([.12,.12,.12,.38])
    def output(x):
        return neutral_curve+model(x).view(len(x),KNOTS,4)*normalizer
    def loss(y,f):
        diff = (y-f)/normalizer
        return torch.sqrt(.01+diff.square()).mean()
    history = []
    optimizer = torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.006)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,32,eta_min=.00008)
    best = np.inf
    for epoch in range(32):
        if time.monotonic()-t0>540:
            break
        model.train()
        for i in torch.randperm(n,device=device).split(512):
            optimizer.zero_grad(set_to_none=True)
            l = loss(output(xt[i]),yt[i])
            l.backward()
            optimizer.step()
        schedule.step()
        model.eval()
        with torch.no_grad():
            prediction = output(xv)
            value = float(loss(prediction,yv))
            record = dict(epoch=epoch+1,loss=value,**score(yv,prediction))
            history.append(record)
            if value<best:
                best = value
                weights = {key:v.detach().cpu().clone() for key,v in model.state_dict().items()}
                chosen = epoch+1
            if (epoch+1)%8==0:
                print(epoch+1,value,record['mae'],record['direction'],flush=True)
    model.load_state_dict(weights)
    model.eval()
    final_x,final_y = pack(simulated_data(source[304:],32,1609))
    with torch.no_grad():
        test = score(final_y,output(((final_x-mean)/scale).clamp(-5,5)))
    archive = folder/'tone.npz'
    np.savez(archive,mean=mean.cpu().numpy(),std=scale.cpu().numpy(),
             **{key:v.numpy() for key,v in weights.items()})
    data=dict(seed=306,training_size=n,held_out=len(final_x),
              weights=hashfile(archive),bytes=archive.stat().st_size,
              parameters=sum(x.numel() for x in model.parameters()),
              epoch=chosen,evaluation=test,validation=history,elapsed_s=round(time.monotonic()-t0,3))
    save(folder/'fit.json',data)
    print('frozen',data['epoch'],data['weights'],test,flush=True)


if __name__=='__main__':
    main()
