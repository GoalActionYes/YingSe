"""Read sealed results. Never import from the application."""
from pathlib import Path
import sys

import numpy as np
from fixtures import HERE, WORK, STUDY, ROOT, hashfile, read, save
from development import summary, load

sys.path.insert(0,str(HERE.parent))
from score_photo_panel import stats

ARMS = ['original','palette','author','app8','tuned']


def main():
    folder = STUDY/'outputs'
    records = read(folder/'frozen.json')
    design = read(STUDY/'design.json')
    lock = read(ROOT/'docs/research/2026-12-13-course-sprint-development.json')
    if (hashfile(STUDY/'design.json')!=lock['reserved']['plan'] or
            hashfile(STUDY/'inputs.json')!=lock['reserved']['inputs'] or
            records['inputs']!=lock['reserved']['inputs'] or
            records['weights']['candidate']!=lock['model']['weights']):
        raise ValueError('source mismatch')
    rows = []
    for r in design['rows']:
        k = r['id']
        a = load(STUDY/'A'/(k+'.png'))
        truth = STUDY/'D'/(k+'.png')
        d = load(truth)
        frozen = records['outputs'][k]
        row = dict(id=k,style=r['style'],condition=r['kind'],answer=hashfile(truth),
                   method=frozen['prediction']['method'],hashes=frozen['sha'])
        for m in [*ARMS,'candidate']:
            if m=='original':
                im = a
            else:
                path = folder/k/(m+'.png')
                if hashfile(path)!=frozen['sha'][m]:
                    raise ValueError((k,m))
                im = load(path)
            row[m]=stats(im,d,a)
        print(k,r['style'],row['method'],*[round(row[arm]['mae'],2) for arm in
                                           ('original','tuned','candidate')],flush=True)
        rows.append(row)
    unique = [r for r in rows if r['condition']=='scene']
    if len(unique)!=24 or len(rows)!=32:
        raise ValueError('unexpected count')
    pair_info = []
    for j in range(21,25):
        k = f'U{j:02}'
        info = dict(id=k)
        for m in ['candidate','tuned']:
            a,b = [load(folder/(k+c)/(m+'.png')) for c in ['a','b']]
            info[m] = float(np.abs(a.astype(float)-b).mean())
        pair_info.append(info)
    output = dict(rows=rows,weights=records['weights'],freeze=hashfile(folder/'frozen.json'),
                  unique=summary(unique,ARMS),paired=summary([r for r in rows if r['condition']!='scene'],ARMS),
                  pairs=pair_info,looks=summary(unique[:10],ARMS),
                  analytic=summary(unique[10:16],ARMS),negative=summary(unique[16:20],ARMS),
                  shifts=summary(unique[20:],ARMS),all_conditions=summary(rows,ARMS))
    severe = output['unique']['vs']['tuned']['severe']
    repeats = any(unique[j]['id'] in severe and unique[j+1]['id'] in severe for j in range(0,10,2))
    output['gates'] = dict(equal_weighted_targets=all(
        output['unique']['means']['candidate'][key]<=output['unique']['means']['tuned'][key]
        for key in ['mae','de00']), all_conditions=all(
        output['all_conditions']['means']['candidate'][key]<=output['all_conditions']['means']['tuned'][key]
        for key in ['mae','de00']), no_double_severe=not repeats,
        no_new_severe_identity=not output['negative']['vs']['tuned']['severe'])
    save(WORK/'reserved-scores.json',output)
    print(output['gates'],output['unique'],pair_info)


if __name__=='__main__':
    main()
