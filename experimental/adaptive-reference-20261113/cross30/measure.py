"""Score only rendered, paired outputs from the frozen December photo panel."""
from pathlib import Path
import sys
import csv
import json
import numpy as np
from PIL import Image
from prepare import digest, lut, photo, tint, HERE

sys.path.insert(0, str(HERE.parent))
from score_photo_panel import stats, load, read, ensure, deltaE_ciede2000

ROI = [(183,175,202,189),(193,219,211,234),(219,208,239,226),
       (329,186,344,202),(332,224,354,242)]
ARMS = ['original','palette','author','app8','tuned']
JY = 'jianying'
LUT = ARMS+[JY]
EXPECTED = '86020c128d78148a1e036587d054b6a065b951aa7efd404f959f25d84a697b96'


def files(d,row):
    k=row['id']
    paths=dict(original=d/'A'/(k+'.png'),reference=d/'C'/(row['ref']+'.png'))
    for arm in ARMS[1:]:
        paths[arm]=d/'m1'/k/(arm+'.png')
    if int(k[1:])<=15:
        paths[JY]=d/'first'/(k+'.png')
    if int(k[1:]) not in range(16,26):
        paths['answer']=d/'D'/(k+'.png')
    return paths


def verify(d,rows):
    inputs=d/'inputs.json'
    ensure(digest(inputs)==EXPECTED and len(rows)==35,'inputs')
    cfg=read(HERE/'sources.json')
    for name,item in cfg['assets'].items():
        ensure(digest(d/'source'/name)==item['sha'],name)
    a=read(d/'m1/frozen.json')
    ensure(a==read(d/'m2/frozen.json') and a['inputs']==EXPECTED,'runs')
    ensure(a['protocol']==digest(HERE/'protocol.md'),'protocol')
    mp={}
    for name in ['off','first']:
        meta=read(d/name/'manifest.json')
        ensure(meta['sha']==digest(d/'delivery'/(name+'.mp4')),name)
        mp[name]=meta
    ref={}
    for i,(src,style,kind,targets,names) in enumerate(cfg['plan'],1):
        key=f'R{i:02}'
        b=photo(d/'source',src)
        if i==12:
            b=tint(b)
        if style:
            ensure(np.array_equal(b,load(d/'B'/(key+'.png'))),key)
        c=lut(d/'source',b,style) if style else b
        ensure(np.array_equal(c,load(d/'C'/(key+'.png'))),key)
        ref[key]=np.asarray(c)
    ensure(np.array_equal(ref['R11'][183:350,323:446],ref['R12'][183:350,323:446]),'face')
    answers={}
    for i,r in enumerate(rows,1):
        k=r['id']
        paths=files(d,r)
        ensure(k==f'T{i:02}' and digest(paths['original'])==r['A'] and
               digest(paths['reference'])==r['C'] and r['A']!=r['C'],k)
        for arm in ARMS[1:]:
            ensure(digest(paths[arm])==digest(d/'m2'/k/(arm+'.png'))==
                   a['outputs'][k]['sha'][arm],(k,arm))
        for tag,m in mp.items():
            e=m['rows'][k]
            ensure(e['sha']==digest(d/tag/(k+'.png')) and e['corr']>.9,k)
        if 'answer' in paths:
            style=cfg['plan'][int(r['ref'][1:])-1][1]
            check=lut(d/'source',load(paths['original']),style)
            ensure(np.array_equal(check,load(paths['answer'])),k)
            answers[k]=digest(paths['answer'])
    return dict(inputs=EXPECTED,protocol=a['protocol'],sources=digest(HERE/'sources.json'),weights=a['weights'],frozen=digest(d/'m1/frozen.json'),
                videos={k:v['sha'] for k,v in mp.items()},answers=answers)


def mean(x):
    return round(float(np.mean(x)),5)


def summary(items,arms):
    means={m:{key:mean([r[m][key] for r in items]) for key in ('mae','de00')} for m in arms}
    vs={}
    for m in arms:
        if m=='tuned':
            continue
        gap=np.array([r['tuned']['mae']-r[m]['mae'] for r in items])
        idx=lambda cond:[r['id'] for r,flag in zip(items,cond) if flag]
        loss=idx(gap>.1)
        severe=idx((gap>5)&(gap>.25*np.array([r[m]['mae'] for r in items])))
        wins=idx(gap<-.1)
        vs[m]=dict(wins=wins,losses=loss,ties=idx(abs(gap)<=.1),severe=severe)
        if len(items)==15:
            vs[m]['pass']=bool(len(wins)>=10 and not severe and
                               all(means['tuned'][k]<means[m][k] for k in ('mae','de00')))
    return dict(means=means,vs=vs)


def faces(d,rows):
    out=[]
    for i,box in enumerate(ROI):
        u,v=[files(d,rows[j+i]) for j in [25,30]]
        def crop(f):
            return np.asarray(load(f).crop(box),dtype=float)
        a,truth=crop(u['original']),crop(u['answer'])
        ensure(np.array_equal(truth,crop(v['answer'])) and
               digest(u['original'])==digest(v['original']),'different targets')
        rb=lambda x:float(np.mean(x[:,:,0]-x[:,:,2]))
        goal=rb(truth-a)
        item=dict(id=rows[i+25]['id'],pair=rows[i+30]['id'],box=box,expected=goal)
        for m in ARMS:
            x,y=crop(u[m]),crop(v[m])
            change=[rb(z-a) for z in [x,y]]
            green=[float((z-truth).mean((0,1))@np.array([-.5,1.,-.5])) for z in [x,y]]
            delta=float(abs(x-y).mean())
            warm=all(.75*goal<=n<=1.25*goal for n in change)
            ok=max(map(abs,green))<=5
            item[m]=dict(rb=change,green_error=green,error=[float(abs(z-truth).mean()) for z in [x,y]],
                         delta=delta,warm_ok=warm,green_ok=ok,stable=delta<=5,passed=ok and warm and delta<=5)
        out.append(item)
    return out


def main(d):
    ensure(abs(float(deltaE_ciede2000(np.array([50.,2.6772,-79.7751]),
                                      np.array([50.,0.,-82.7485])))-2.0425)<.0001,'Lab check')
    rows=read(d/'inputs.json')
    audit=verify(d,rows)
    off=read(d/'off/manifest.json')['rows']
    data=[]
    csvrows=[]
    for i,r in enumerate(rows,1):
        p=files(d,r)
        k=r['id']
        original=load(p['original'])
        base=load(d/'off'/(k+'.png'))
        check=load(d/'first'/(k+'.png'))
        mae=float(np.abs(np.asarray(base,dtype=float)-np.asarray(check)).mean())
        item=dict(id=k,ref=r['ref'],off_change=off[k]['change'],export_delta=mae)
        ensure((i<=15 and mae>2) or (i>15 and mae<1),k)
        if 'answer' in p:
            y=load(p['answer'])
            for m in (LUT if i<=15 else ARMS):
                item[m]=stats(load(p[m]),y,original)
                csvrows.append(dict(id=k,ref=r['ref'],method=m,**item[m]))
        data.append(item)
        print(k,flush=True)
    out=dict(audit=audit,rows=data,lut=summary(data[:15],LUT),faces=faces(d,rows),
             looks=[summary(data[i:i+3],LUT)['means'] for i in range(0,15,3)],
             gray=summary(data[25:30],ARMS),green=summary(data[30:],ARMS),
             mean_codec_change=mean([r['off_change'] for r in data]))
    (d/'measured.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n',encoding='utf8')
    with (d/'metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=csvrows[0].keys())
        w.writeheader()
        w.writerows(csvrows)


if __name__=='__main__':
    main(Path(sys.argv[1]))
