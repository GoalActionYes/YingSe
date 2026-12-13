"""Development only. Check shifted highlights, interference, negatives and JPEG loss."""
from pathlib import Path
from io import BytesIO
import sys

import numpy as np
from PIL import Image

from fixtures import ROOT, WORK, OLD, read, save, hashfile
from clipped_cast import estimate_cast as _estimate_cast, apply_cast

JOINT = True


def estimate_cast(rgb):
    return _estimate_cast(rgb,joint=JOINT)

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'cross30'))
from measure import ROI


def jpg(x):
    stream = BytesIO()
    Image.fromarray(x).save(stream,'JPEG',quality=92,subsampling=0)
    return np.asarray(Image.open(BytesIO(stream.getvalue())))


def infer(x):
    y,reason = estimate_cast(x)
    return None if y is None else y.tolist()


def development(folder):
    old = read(OLD/'inputs.json')
    references = {}
    for key in sorted({r['ref'] for r in old}):
        rgb = np.asarray(Image.open(OLD/'C'/(key+'.png')))
        shift,evidence = estimate_cast(rgb)
        references[key] = dict(shift=shift.tolist() if shift is not None else None,
                               evidence=evidence,jpeg=infer(jpg(rgb)))
    for r in old:
        key = r['id']
        out = folder/(key+'.png')
        shift = references[r['ref']]['shift']
        if shift is None:
            out.write_bytes((OLD/'m1'/key/'tuned.png').read_bytes())
        else:
            a = np.asarray(Image.open(OLD/'A'/(key+'.png')))
            Image.fromarray(apply_cast(a,shift)).save(out)
    print('active references:', {k:i for k,i in references.items() if i['shift'] is not None},flush=True)
    rows = []
    for i,box in enumerate(ROI):
        k,p = [old[25+i+delta]['id'] for delta in (0,5)]
        def crop(path):
            return np.array(Image.open(path).crop(box), dtype=float)
        x = crop(OLD/'A'/(k+'.png'))
        d = crop(OLD/'D'/(k+'.png'))
        a,b = (crop(folder/(key+'.png')) for key in (k,p))
        def rb(y):
            return float(np.mean(y[:,:,0]-y[:,:,2]))
        goal = rb(d-x)
        warm = [rb(y-x) for y in (a,b)]
        green = [float((y-d).mean((0,1))@np.array([-.5,1.,-.5])) for y in (a,b)]
        delta = float(abs(a-b).mean())
        ok = all(.75*goal<=t<=1.25*goal for t in warm) and max(map(abs,green))<=5 and delta<=5
        rows.append(dict(id=k,pair=p,goal=goal,warm=warm,green=green,delta=delta,passed=ok))
    print('face pairs:',sum(r['passed'] for r in rows),flush=True)
    return dict(references=references,faces=rows)


def evaluate():
    # Exposure is only normalized for the controlled clipping subset, never on real input.
    paths = sorted((ROOT/'.downloads/coco/images').glob('*.jpg'))
    if len(paths)!=360:
        raise ValueError(len(paths))
    offsets = np.array([[16,2,-15],[-15,2,16],[10,-12,8],[-9,13,-10]],dtype=np.int16)
    records = []
    for i,f in enumerate(paths):
        goal = offsets[i%4]
        with Image.open(f) as im:
            a = np.asarray(im.convert('RGB'))
        white = max(100, np.percentile(a.min(axis=2),97))
        bright = np.rint(a.astype(float)*255/white).clip(0,255).astype('uint8')
        original = apply_cast(a,goal)
        positive = apply_cast(bright,goal)
        masked = np.pad(positive,((0,0),(a.shape[1]//3,0),(0,0)),mode='constant')
        masked[:,:a.shape[1]//3] = [86,120,61]
        entry = dict(sha=hashfile(f),truth=goal.tolist(),plain=infer(a),control=infer(bright),
                     original=infer(original),normalized=infer(positive),
                     panel=infer(masked),jpeg=infer(jpg(positive)))
        records.append(entry)
        if (i+1)%90==0:
            print(i+1,flush=True)
    summary = {}
    for arm in ('plain','control','original','normalized','panel','jpeg'):
        accepted = [r for r in records if r[arm] is not None]
        stats = dict(selected=len(accepted),n=len(records))
        if accepted and arm not in ('plain','control'):
            errs = [float(np.abs(np.subtract(r[arm],r['truth'])).mean()) for r in accepted]
            stats.update(mean_error=float(np.mean(errs)),p90=float(np.percentile(errs,90)),
                         within5=sum(v<=5 for v in errs))
        summary[arm] = stats
    summary['same_after_padding'] = sum(r['normalized'] is not None and
                                         r['normalized']==r['panel'] for r in records)
    return dict(summary=summary,individual=records)


if __name__=='__main__':
    JOINT = '--first' not in sys.argv[2:]
    folder = WORK/sys.argv[1]
    folder.mkdir()
    report = development(folder)
    save(folder/'first.json',report)
    extra = evaluate()
    save(folder/'checks.json',extra)
    print(extra['summary'])
