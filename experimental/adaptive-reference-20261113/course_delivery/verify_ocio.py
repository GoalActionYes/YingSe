"""External acceptance check with OpenColorIO 2.6, separate from the application."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

import verify_exports as audit


def read_lut(oc, path, pixels, interp):
    cpu=oc.Config.CreateRaw().getProcessor(oc.FileTransform(src=str(path.resolve()),
                                           interpolation=interp)).getDefaultCPUProcessor()
    arr=np.ascontiguousarray(pixels,dtype=np.float32)/255
    if path.name.endswith("-709.cube"):
        arr = np.ascontiguousarray(audit.to_linear(arr)**(1/2.4),dtype=np.float32)
    cpu.applyRGB(arr)
    assert np.isfinite(arr).all()
    if path.name.endswith("-709.cube"):
        arr = audit.to_display(arr.clip(0,1)**2.4)
    return np.rint(arr.clip(0,1)*255).astype(np.uint8)


def stats(a,b):
    e=abs(a.astype(np.int16)-b)
    return dict(mae=float(e.mean()),max=int(e.max()),p99=float(np.quantile(e,.99)))


def verify(root, oc):
    rng=np.random.default_rng(71493)
    test=rng.integers(0,256,(512,512,3),dtype=np.uint8)
    grays=np.arange(256,dtype=np.uint8)
    test[0,:256]=grays[:,None]
    for i in range(3):
        test[i+1,:256]=0
        test[i+1,:256,i]=grays
    info=dict(version=oc.__version__,grid_sha256=hashlib.sha256(test.tobytes()).hexdigest(),
              samples=512*512,space="Display sRGB RGB8; Rec709 Gamma 2.4 tables wrapped in explicit transfer conversion",
              scope="Independent LUT readers. No Premiere Pro / Resolve host confirmation.",files={})
    for cube in sorted((root/"03-成片与色表").glob("*/*.cube")):
        a=read_lut(oc,cube,test,oc.INTERP_TETRAHEDRAL)
        b=read_lut(oc,cube,test,oc.INTERP_LINEAR)
        c=audit.apply_lut(cube,test[None])[0]
        measurement=dict(sha256=hashlib.sha256(cube.read_bytes()).hexdigest(),
                         ocio_tetra_vs_ffmpeg=stats(a,c),ocio_trilinear_vs_tetra=stats(b,a))
        if cube.parent.name.startswith(("01-","07-")):
            src=audit.image8(next((root/"02-演示输入"/cube.parent.name/"原片").glob("*.png")))
            expected=audit.image8(next(cube.parent.glob("*0003*.png" if cube.name.startswith("manual") else
                          ("*0007*.png" if cube.parent.name.startswith("07-") else "*0002*.png"))))
            measurement["tetra_vs_exported_png"]=stats(read_lut(oc,cube,src,oc.INTERP_TETRAHEDRAL),expected)
            measurement["trilinear_vs_exported_png"]=stats(read_lut(oc,cube,src,oc.INTERP_LINEAR),expected)
        info["files"][cube.relative_to(root).as_posix()]=measurement
        print(cube.parent.name,cube.name,measurement["ocio_tetra_vs_ffmpeg"])
    assert len(info["files"])>=10
    (root/"05-实验与核验"/"OpenColorIO回读.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),
                                                    encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for name in ("root","ffmpeg","library"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    sys.path.insert(0,str(args.library.resolve()))
    import PyOpenColorIO as oc
    audit.BINARY=args.ffmpeg.resolve()
    verify(args.root,oc)
