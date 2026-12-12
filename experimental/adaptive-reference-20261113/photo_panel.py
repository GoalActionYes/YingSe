"""Offline course comparison. No application routes or additional training."""
from pathlib import Path
import sys
import hashlib
import json
from PIL import Image, ImageOps
import numpy as np
import torch
from five_way_photos import (BANK, DATA, Original, SpatialEngine, checked, digest, grading,
                             read, rgb, save)
from triplet_color import to_srgb

HERE = Path(__file__).parent
SOURCES = HERE / 'photo-panel-sources.json'


def inputs(folder):
    sources = read(SOURCES)
    known = set()
    for cohort in ('cohort-v1','cohort-v2','cohort-multiref-v1'):
        for row in read(DATA / 'tst100k' / cohort / 'srgb-v1/manifest.json')['files']:
            known.update((row['pixel_sha256'], row['original_sha256']))
    items, info = {}, {}
    for src in sources:
        f = checked(folder/'web'/src['file'], src['sha256'])
        with Image.open(f) as raw:
            if raw.mode == 'L':
                # Neutral gray, replicated in the three channels.
                im = raw.convert('RGB')
                meta = {'policy':'gray replicated as RGB'}
            else:
                im, meta = to_srgb(raw)
        arr = np.asarray(im)
        sha = hashlib.sha256(np.array(arr.shape, dtype='<i8').tobytes()+arr.tobytes()).hexdigest()
        if sha in known or src['sha256'] in known:
            raise ValueError('Duplicate '+src['k'])
        known.update((sha, src['sha256']))
        items[src['k']] = np.array(ImageOps.fit(im,(1440,960), Image.Resampling.LANCZOS))
        info[src['k']] = dict(pixel_sha256=sha, conversion=meta)
    dst = folder / 'inputs'
    dst.mkdir()
    for row in sources:
        key = row['id']
        a, b = items[row['k']], items[row['ref']]
        if row['style'] != 'source':
            sat, offset = {'amber': (.90,[22,6,-18]), 'cool': (.75,[-17,2,19])}[row['style']]
            y = (b @ np.array([.2126,.7152,.0722]))[...,None]
            b = np.rint(np.clip(y+sat*(b-y)+offset,0,255)).astype('uint8')
        for suffix, arr in [('T',a),('R',b)]:
            path = dst / (key+suffix+'.png')
            Image.fromarray(arr).save(path)
            info[row['k']][suffix] = digest(path)
    save(dst/'manifest.json', info)


def run(folder, dest):
    torch.set_num_threads(4)
    engines = {'tuned':SpatialEngine('multiref-v1'),'app8':SpatialEngine('app8'),'author':Original()}
    dst = folder / dest
    dst.mkdir()
    src = folder/'inputs'
    meta = read(src/'manifest.json')
    outputs = {}
    for row in read(SOURCES):
        key = row['id']
        d = dst/key
        d.mkdir()
        a,b = [rgb(checked(src/(key+s+'.png'),meta[row['k']][s])) for s in ('T','R')]
        x = a.astype(np.float32)/255
        weights, _ = grading.recommend(x,b.astype(np.float32)/255)
        mix, gain = grading.split_strength(weights)
        lookup = grading.make_lut(mix,gain)
        palette = np.vstack([grading.apply_lut(chunk,lookup) for chunk in np.array_split(x,8)])
        results = {'original':a,'reference':b,'palette':np.rint(palette*255).clip(0,255).astype('uint8')}
        for name,engine in engines.items():
            results[name] = engine.prepare(a,b).apply(a)
        for name,image in results.items():
            Image.fromarray(image).save(d/(name+'.png'))
        outputs[key] = dict(weights=weights,sha256={p.name:digest(p) for p in sorted(d.glob('*.png'))})
        print(key, flush=True)
    save(dst/'frozen.json',dict(checkpoints={k:e.checkpoint_sha for k,e in engines.items()},
        inputs=digest(src/'manifest.json'),source=digest(SOURCES),script=digest(Path(__file__)),
        protocol=digest(HERE/'photo-panel-protocol.md'),cases=outputs))


if __name__ == '__main__':
    root = Path(sys.argv[1])
    if sys.argv[2]=='prepare':
        inputs(root)
    else:
        run(root,sys.argv[2])
