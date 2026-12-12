"""Score frozen renders. Native previews are checked for identity only."""
from pathlib import Path
from hashlib import sha256
import csv
import json
import sys
import numpy as np
from PIL import Image
from skimage.color import deltaE_ciede2000, rgb2lab

HERE = Path(__file__).resolve().parent
BANK = HERE.parents[1]/'outputs/adaptive-reference-20261113/tst100k/reserved-multiref-v1'
METHODS = ['original','palette','author','app8','tuned']
WEB_BOX = (18, 12, 1422, 948)
PLAYER = (1070, 370, 1691, 784)


def sha(f):
    return sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))


def ensure(condition, label):
    if not condition:
        raise ValueError(str(label))


def load(f):
    with Image.open(f) as a:
        return a.convert('RGB')


def align(a, b):
    a, b = [x.resize((132,88)) for x in [a,b]]
    corr = np.corrcoef(*[np.asarray(x.convert('L')).flatten() for x in [a,b]])[0,1]
    diff = np.abs(np.asarray(a,dtype=float)-np.asarray(b)).mean()
    return float(corr), float(diff)


def native(root, key):
    p = root/'public-a'/key
    r, s = [root/'native'/(key+t+'.jpg') for t in ('-ref','-100')]
    a, b = load(r), load(s)
    ensure((a.size,b.size)==((724,656),(2203,1152)),key)
    ref, err = align(a.crop((63,68,660,466)),load(p/'reference.png'))
    tgt, change = align(b.crop(PLAYER),load(p/'original.png').crop(WEB_BOX))
    ensure(ref>.98 and err<5 and tgt>.95 and change>4,key)
    return dict(ref_sha256=sha(r), preview_sha256=sha(s), reference_corr=round(ref,5),
                target_corr=round(tgt,5))


def stats(image, answer, target):
    x,y,t = [np.asarray(z,dtype=float) for z in (image,answer,target)]
    ensure(x.shape==y.shape==t.shape,'size mismatch')
    l = np.array([.2126,.7152,.0722])
    e = (x-y)@l
    # Independent horizontal and vertical first differences.
    grad = np.mean([np.abs(np.diff(e,axis=i)).mean() for i in (0,1)])
    de = [deltaE_ciede2000(rgb2lab(u/255),rgb2lab(v/255)).sum()
          for u,v in zip(np.array_split(x,8),np.array_split(y,8))]
    rb = (x-t).mean((0,1))
    values = dict(mae=np.abs(x-y).mean(), de00=sum(de)/e.size, y_bias=e.mean(),
                  grad_error=grad, end_pct=100*np.mean((x==0)|(x==255)), rb_shift=rb[0]-rb[2])
    return {k:round(float(v),6) for k,v in values.items()}


def aggregate(rows):
    means = {arm:{k:round(float(np.mean([r[arm][k] for r in rows])),5)
                  for k in ('mae','de00')} for arm in METHODS}
    result = {}
    for arm in METHODS[:-1]:
        def gap(r):
            return r['tuned']['mae']-r[arm]['mae']
        wins = sum(gap(r)<-.1 for r in rows)
        loss = [r['id'] for r in rows if gap(r)>.1]
        result[arm] = dict(wins=wins, losses=loss, ties=len(rows)-wins-len(loss),
            severe=[r['id'] for r in rows if gap(r)>5 and gap(r)>.25*r[arm]['mae']],
            reduction_pct={k:round(100*(1-means['tuned'][k]/means[arm][k]),3)
                           for k in ('mae','de00')})
    return dict(means=means, versus=result)


def main(root):
    ensure(abs(deltaE_ciede2000(np.array([50.,2.6772,-79.7751]),np.array([50.,0.,-82.7485]))-2.0425)<.0001,'Lab check')
    hist, web = root/'run-a',root/'public-a'
    script = HERE/'photo-panel-sources.json'
    meta = read(web/'frozen.json')
    ensure(meta['source']==sha(script) and meta['inputs']==sha(root/'inputs/manifest.json'),'source')
    for a,b in ((web,root/'public-b'),(hist,root/'run-b')):
        hashes = {p.relative_to(a):sha(p) for p in a.rglob('*') if p.is_file()}
        ensure(hashes=={p.relative_to(b):sha(p) for p in b.rglob('*') if p.is_file()},a)
        for key,case in read(a/'frozen.json')['cases'].items():
            for file,expected in case['sha256'].items():
                ensure(sha(a/key/(file if file.endswith('.png') else file+'.png'))==expected,key)
    truth = read(BANK/'predictions.json')
    ensure(truth['before_control']=='Current App epoch8' and
           truth['checkpoint_sha256']==meta['checkpoints']['tuned'],'weights')
    before = {str(c['index']):c['outputs']['before'] for c in truth['cases']}
    old = read(hist/'scores.json')
    ensure(len(before)==32 and len(meta['cases'])==9,'count')
    groups = dict(external=[],film=[],development=[])
    capture = {}
    for source in read(script):
        key = source['id']
        for tag,arm in [('T','original'),('R','reference')]:
            f = root/'inputs'/(key+tag+'.png')
            ensure(sha(f)==sha(f.parent/tag/f.name)==sha(web/key/(arm+'.png')),key)
        capture[key] = native(root,key)
        if source['style']!='source':
            groups['external'].append(key)
    groups['film'] = ['film']
    groups['development'] = list(before)
    out = dict(scope='Preview QA only. No Jianying export scores or human ratings.',
               checkpoints=meta['checkpoints'], public_sha=sha(web/'frozen.json'),
               historical_sha=sha(hist/'frozen.json'), native=capture, green=old['green'],
               green_pass=old['green_pass'], groups={})
    csv_rows = []
    for group,keys in groups.items():
        rows = []
        for key in keys:
            folder = (web if group=='external' else hist)/key
            target = load(folder/'original.png')
            expected = load(folder/('answer.png' if key in before else 'reference.png'))
            vals = dict(id=key)
            for m in METHODS:
                f = folder/(m+'.png')
                if m=='app8' and key in before:
                    f = BANK/before[key]['path']
                    ensure(sha(f)==before[key]['sha256'],key)
                vals[m] = stats(load(f),expected,target)
                csv_rows.append(dict(group=group,id=key,method=m,**vals[m]))
            if group=='external':
                vals['expected_rb'] = stats(expected,expected,target)['rb_shift']
            rows.append(vals)
        out['groups'][group] = dict(**aggregate(rows),rows=rows)
        print(group,aggregate(rows),flush=True)
    ext = out['groups']['external']
    a = ext['versus']['author']
    ensure(len(ext['rows'])==5,'external pairs')
    out['external_pass'] = a['wins']>=3 and not a['severe'] and min(a['reduction_pct'].values())>0
    for m,v in old['means'].items():
        ensure(abs(out['groups']['development']['means'][m]['mae']-v)<.00001,m)
    (root/'evidence.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    with (root/'scores.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w = csv.DictWriter(f,fieldnames=csv_rows[0].keys())
        w.writeheader()
        w.writerows(csv_rows)


if __name__=='__main__':
    main(Path(sys.argv[1]))
