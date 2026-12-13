"""Offline preparation and scoring-only transforms. Never import from the application."""
from pathlib import Path
import hashlib
import io
import json
import sys
import tarfile

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT/'outputs/2026-12-13-映色冲刺验证'
OLD = ROOT/'outputs/2026-12-12-映色跨场景30组'
STUDY = WORK/'reserved'
ARCHIVE = '7f855a00491a3f1ca2609b3c96651b88b265fe59b70a7b007cc7a2850a22b386'
URL = 'https://www2.eecs.berkeley.edu/Research/Projects/CS/vision/bsds/BSDS300-images.tgz'
HALD = ['TealOrange','CrispWinter','LateSunset','BleachBypass2','Kodak Kodachrome 25']
OTHER = ['chill','sun','soft','rich','cinema','cyan']
BIASES = [[19, 3, -18],[-17, 1, 16],[11, -14, 10],[-12, 15, -9]]


def hashfile(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def save(f, obj):
    f.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n',
                 encoding='utf8', newline='\n')


def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))


def phash(im):
    from scipy.fft import dctn
    x = im.convert('L').resize((32,32),Image.Resampling.LANCZOS)
    f = dctn(np.asarray(x,dtype=float),norm='ortho')[:8,:8].reshape(-1)[1:]
    return int.from_bytes(np.packbits(f>np.median(f)), 'big')


def exclusion():
    roots = [ROOT/'.downloads/coco/images', OLD/'A', OLD/'B', OLD/'C']
    train = ROOT/'outputs/adaptive-reference-20261113/tst100k'
    roots += [train/'cohort-v1',train/'cohort-multiref-v1/srgb-v1']
    for folder in roots:
        for p in sorted(folder.rglob('*')):
            if p.suffix.lower() in ('.png','.jpg','.jpeg') and p.is_file():
                with Image.open(p) as im:
                    yield phash(im)


def candidates():
    pack = WORK/'BSDS300-images.tgz'
    if hashfile(pack)!=ARCHIVE:
        raise ValueError('unexpected archive')
    with tarfile.open(pack,'r:gz') as tar:
        pool = [m for m in tar.getmembers() if m.isfile() and 'images/train/' in m.name and
                m.name.endswith('.jpg') and m.size<2000000]
        if len(pool)!=200:
            raise ValueError(len(pool))
        def priority(member):
            return hashlib.sha256(('yingse-course-20261213|'+member.name).encode()).digest()
        for m in sorted(pool,key=priority):
            raw = tar.extractfile(m).read()
            with Image.open(io.BytesIO(raw)) as im:
                yield Path(m.name).stem,hashlib.sha256(raw).hexdigest(),im.convert('RGB')


def selected():
    prior = list(exclusion())
    signatures = []
    groups = set()
    keep = []
    for key,sha,im in candidates():
        series = int(key)//1000
        if series in groups:
            continue
        sig = phash(im)
        mindist = min((sig^p).bit_count() for p in prior+signatures)
        if mindist<=8:
            continue
        groups.add(series)
        signatures.append(sig)
        keep.append((dict(source=key,series=series,sha=sha,phash_distance=mindist),im))
        if len(keep)==48:
            return keep,len(prior)
    raise ValueError('Insufficient unique source groups')


def paint(im,style):
    if style in HALD:
        sys.path.insert(0,str(HERE.parent/'cross30'))
        from prepare import lut
        return lut(OLD/'source',im,style)
    if style=='untouched':
        return im.copy()
    if style.startswith('bias'):
        a = np.asarray(im,dtype=float)+BIASES[int(style[-1])]
        return Image.fromarray(a.clip(0,255).astype('uint8'))
    # Fixed, previously unused analytic mappings, never passed to model code.
    m = np.asarray(im,dtype=float)/255
    y = (m @ np.array([.2126,.7152,.0722]))[...,None]
    if style=='chill':
        a = m**1.16*[.92,1.02,1.08]+np.array([.01,.025,.055])*(1-y)
    elif style=='sun':
        a = (m**.88)*[1.08,1,.84]+[.035,.01,0]
    elif style=='soft':
        a = .11+.85*(.65*m+.35*y)
    elif style=='rich':
        a = y+y*(1-y)*(y-.5)*1.1+(m-y)*1.27
    elif style=='cinema':
        a = .92*m + (1-y)*[0,.055,.08]+y*[.16,.045,-.05]
    elif style=='cyan':
        a = m*[.83,.98,1.06]+[0,.04,.025]
    else:
        raise ValueError(style)
    return Image.fromarray(np.rint(255*a).clip(0,255).astype('uint8'))


def backdrop(im, green):
    # Controlled side panels. They do not claim to be real scene masks.
    x = np.asarray(im, dtype=float)
    ceiling = max(90,np.percentile(x.min(2),98))
    view = Image.fromarray(np.rint(x*255/ceiling).clip(0,255).astype('uint8'))
    w = im.width//3
    col = (53,116,64) if green else (99,99,99)
    return ImageOps.expand(view,border=(w,0,w,0),fill=col)


def prepare():
    items, prior_count = selected()
    STUDY.mkdir()
    for sub in ('A','C'):
        (STUDY/sub).mkdir()
    data = []
    for j in range(24):
        meta,a = items[2*j]
        donor,b = items[2*j+1]
        if j<10:
            style = HALD[j//2]
        elif j<16:
            style = OTHER[j-10]
        elif j<20:
            style = 'untouched'
        else:
            style = 'bias'+str(j-20)
        choices = [('scene',b)]
        if j>=20:
            choices += [('gray',backdrop(b,False)), ('green',backdrop(b,True))]
        for kind,src in choices:
            k = f'U{j+1:02}'+dict(scene='',gray='a',green='b')[kind]
            c = paint(src,style)
            p,q = STUDY/'A'/(k+'.png'),STUDY/'C'/(k+'.png')
            a.save(p)
            c.save(q)
            data.append(dict(id=k,kind=kind,target=meta,donor=donor,style=style,A=hashfile(p),C=hashfile(q)))
    save(STUDY/'design.json',dict(url=URL,checksum=ARCHIVE,excluded=prior_count,rows=data))
    save(STUDY/'inputs.json',[{key:r[key] for key in ('id','A','C')} for r in data])
    print('Separated 48 sources from',prior_count,'signatures;',len(data),'conditions')
    print('design',hashfile(STUDY/'design.json'),'inputs',hashfile(STUDY/'inputs.json'))


def score_inputs(frozen):
    if not frozen.is_file() or read(frozen)['inputs']!=hashfile(STUDY/'inputs.json'):
        raise ValueError('need frozen renders first')
    (STUDY/'D').mkdir()
    for r in read(STUDY/'design.json')['rows']:
        key = r['id']
        a = STUDY/'A'/(key+'.png')
        if hashfile(a)!=r['A']:
            raise ValueError(key)
        with Image.open(a) as im:
            paint(im,r['style']).save(STUDY/'D'/(key+'.png'))


if __name__=='__main__':
    if sys.argv[1:] == ['prepare']:
        prepare()
    elif len(sys.argv)==3 and sys.argv[1]=='answers':
        score_inputs(Path(sys.argv[2]))
    else:
        raise SystemExit('prepare OR answers <frozen.json>')
