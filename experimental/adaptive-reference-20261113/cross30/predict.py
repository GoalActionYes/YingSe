"""No offline answers or masks are required for inference."""
from pathlib import Path
import sys
import torch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from five_way_photos import SpatialEngine, Original, grading, digest, checked, rgb, save, read


def render(folder,engines,a,c):
    import numpy as np
    from PIL import Image
    folder.mkdir()
    x=a.astype(np.float32)/255
    w,_=grading.recommend(x,c.astype(np.float32)/255)
    mix,gain=grading.split_strength(w)
    raw=grading.apply_lut(x,grading.make_lut(mix,gain))
    images={'palette':np.rint(raw*255).clip(0,255).astype('uint8')}
    images.update({k:e.prepare(a,c).apply(a) for k,e in engines.items()})
    for name,y in images.items():
        Image.fromarray(y).save(folder/(name+'.png'))
    return dict(weights=w,sha={k:digest(folder/(k+'.png')) for k in images})


def run(root,dest):
    torch.set_num_threads(4)
    folder=root/dest
    folder.mkdir()
    engines={'tuned':SpatialEngine('multiref-v1'),'app8':SpatialEngine('app8'),'author':Original()}
    path=checked(root/'inputs.json','86020c128d78148a1e036587d054b6a065b951aa7efd404f959f25d84a697b96')
    meta=dict(inputs=digest(path),weights={k:e.checkpoint_sha for k,e in engines.items()},
              protocol=digest(HERE/'protocol.md'),outputs={})
    for row in read(path):
        k=row['id']
        a=rgb(checked(root/'A'/(k+'.png'),row['A']))
        c=rgb(checked(root/'C'/(row['ref']+'.png'),row['C']))
        # Reuse the native-resolution branch, without a UI preview in the output.
        meta['outputs'][k]=render(folder/k,engines,a,c)
        print(k,flush=True)
    save(folder/'frozen.json',meta)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2])
