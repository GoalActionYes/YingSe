"""Offline release checks. All test forms are in memory only."""
from pathlib import Path
import csv
import json
import sys
from PIL import Image
from decode import decode
from measure import files, read, ensure, HERE


def data(path,token):
    code=path.read_text(encoding='utf8').split(token,1)[1]
    return json.JSONDecoder().raw_decode(code)[0]


def pixels(p):
    with Image.open(p) as im:
        return im.convert('RGB').tobytes()


def check(d):
    e=read(d/'measured.json')
    ensure(e==read(HERE.parents[2]/'docs/research/2026-12-13-cross30-evidence.json'),'snapshot')
    g=data(d/'打开对照.html','const data=')
    keys=read(d/'评审密钥.json')
    rows=read(d/'inputs.json')
    ensure(len(rows)==len(keys)==35,'count')
    review=d/'匿名评审'
    for c,r in zip(g['cases'],rows,strict=True):
        p=files(d,r)
        k=r['id']
        ensure(c['id']==k and c['score']==(e['rows'][int(k[1:])-1] if 'answer' in p else None),k)
        with Image.open(d/c['sheet']) as im:
            for j,(m,name) in enumerate(c['files'].items()):
                if m not in p:
                    ensure(name is None,k)
                    continue
                x,y=32+j%4*780,174+j//4*588
                ensure(d/name==p[m] and im.crop((x,y,x+768,y+512)).tobytes()==pixels(p[m]),(k,m))
        for name,m in keys[k].items():
            ensure(pixels(review/name)==pixels(p[m]),(k,m))
        for m in ['original','reference']:
            ensure(pixels(review/'images'/f'{k}-{m}.png')==pixels(p[m]),(k,m))
    for f,n in [('待补清单.csv',20),('metrics.csv',140)]:
        with (d/f).open(encoding='utf-8-sig',newline='') as stream:
            ensure(len(list(csv.DictReader(stream)))==n,f)
    for name in ['全部']+[f'小组{i}' for i in range(1,6)]:
        path=review/(name+'.html')
        scenes=data(path,'const scenes=')
        q=path.read_text(encoding='utf8').split(', q=',1)[1].split(';',1)[0]
        items=[dict(id=c['id'],a=a,b=b,answers=['A','B',None,'平局','不适用',None,None,'都有','都没有',None])
               for c in scenes for a,b in c['pairs']]
        test=dict(version='cross30-v1',questions=json.loads(q.replace("'",'"')),items=items)
        for row in decode(keys,test):
            ensure(row[4:]==[row[2],row[3],'未答','平局','不适用','未答','未答','都有','都没有','未答'],name)
        for bad in (items[:-1],items+[items[0]]):
            try:
                decode(keys,dict(test,items=bad))
            except ValueError:
                continue
            raise ValueError(name)
    print('35 boards, 190 blind images, 6 questionnaires, CSVs and snapshot verified')


if __name__=='__main__':
    check(Path(sys.argv[1]))
