"""Assemble frozen A/C inputs. Generate B and D in separate folders."""
import json
import subprocess
from pathlib import Path
from hashlib import sha256
import sys
import numpy as np
from PIL import Image, ImageOps
import rawpy

HERE = Path(__file__).resolve().parent
FF = next((HERE.parents[2]/'.deps/imageio_ffmpeg/binaries').glob('ffmpeg*.exe'))
SIZE = (768,512)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def photo(src,key):
    if isinstance(key,int):
        buf = subprocess.check_output([str(FF),'-v','error','-ss',str(key),'-i',str(src/'tears.mov'),
            '-frames:v','1','-vf','crop=trunc(ih*0.75)*2:ih,scale=768:512:flags=lanczos','-pix_fmt','rgb24',
            '-f','rawvideo','pipe:1'])
        return Image.frombytes('RGB',SIZE,buf)
    if key.startswith('M'):
        with rawpy.imread(str(src/(key+'.dng'))) as raw:
            a = raw.postprocess(use_camera_wb=True,half_size=True,output_bps=8,
                    output_color=rawpy.ColorSpace.sRGB,gamma=(2.4,12.92))
        im = Image.fromarray(a)
    else:
        im = Image.open(src/(key+'.png')).convert('RGB')
    return ImageOps.fit(im,SIZE,Image.Resampling.LANCZOS,centering=(.5,.37 if key=='K04' else .21 if key=='K17' else .5))


def lut(src,im,style):
    if style=='Warm':
        x=np.asarray(im,dtype=float)
        return Image.fromarray(np.clip(x+[14,2,-13],0,255).astype('uint8'))
    # Hald level 12, red index changes fastest. Tri-linear RGB8 interpolation.
    cube = np.asarray(Image.open(src/(style+'.png')).convert('RGB')).reshape(144,144,144,3)
    q = np.asarray(im,dtype=float)*(143/255)
    lo = np.minimum(q.astype(int),142)
    t = q-lo
    out = np.zeros_like(q)
    for dr,dg,db in np.ndindex(2,2,2):
        r,g,b = (lo+[dr,dg,db]).transpose(2,0,1)
        weights = np.prod(np.where([dr,dg,db],t,1-t),axis=2)
        out += cube[b,g,r]*weights[:,:,None]
    return Image.fromarray(np.rint(out).clip(0,255).astype('uint8'))


def tint(im):
    # Only edit the empty wall. Exclude person and studio softbox.
    a = np.asarray(im,dtype=float)
    from PIL import ImageDraw, ImageFilter
    wall=Image.new('L',im.size,255)
    paint=ImageDraw.Draw(wall)
    paint.polygon([(190,512),(212,449),(321,391),(269,301),(270,185),(303,138),(365,109),
                   (463,121),(503,205),(528,330),(553,375),(683,435),(721,512)],fill=0)
    paint.polygon([(635,0),(690,140),(768,200),(768,0)],fill=0)
    weight=np.asarray(wall.filter(ImageFilter.BoxBlur(12)),dtype=float)/255
    z = np.array([-45.,18.,-34.])
    z -= z @ np.array([.2126,.7152,.0722])
    a += weight[:,:,None]*z
    return Image.fromarray(np.clip(np.rint(a),0,255).astype('uint8'))


def main(d):
    src=d/'source'
    cfg=json.loads((HERE/'sources.json').read_text(encoding='utf8'))
    for name,meta in cfg['assets'].items():
        if digest(src/name)!=meta['sha']:
            raise ValueError(name)
    if (d/'inputs.json').exists():
        raise FileExistsError('existing inputs')
    for folder in ('A','B','C','D'):
        (d/folder).mkdir(exist_ok=True)
    inputs=[]
    for i,(donor,style,kind,targets,names) in enumerate(cfg['plan'],1):
        b=photo(src,donor)
        if i==12:
            b=tint(b)
        c=lut(src,b,style) if style else b
        tag=f'R{i:02}'
        if style:
            b.save(d/'B'/(tag+'.png'))
        c.save(d/'C'/(tag+'.png'))
        for target,name in zip(targets,names,strict=True):
            if target==donor:
                raise ValueError('same scene')
            k=f'T{len(inputs)+1:02}'
            a=photo(src,target)
            a.save(d/'A'/(k+'.png'))
            inputs.append(dict(id=k,target=target,name=name,ref=tag,kind=kind,
                               A=digest(d/'A'/(k+'.png')),C=digest(d/'C'/(tag+'.png'))))
    if len(set(r['A'] for r in inputs))!=30 or len(inputs)!=35:
        raise ValueError('target count')
    if {r['A'] for r in inputs}&{r['C'] for r in inputs}:
        raise ValueError('self-reference')
    (d/'inputs.json').write_text(json.dumps(inputs,ensure_ascii=False,indent=2),encoding='utf8')


def truth(d):
    rows=json.loads((d/'inputs.json').read_text(encoding='utf8'))
    cfg=json.loads((HERE/'sources.json').read_text(encoding='utf8'))
    for row in rows:
        style=cfg['plan'][int(row['ref'][1:])-1][1]
        if style:
            f=row['id']+'.png'
            lut(d/'source',Image.open(d/'A'/f),style).save(d/'D'/f)


if __name__=='__main__':
    if sys.argv[2]=='prepare':
        main(Path(sys.argv[1]))
    elif sys.argv[2]=='truth':
        truth(Path(sys.argv[1]))
