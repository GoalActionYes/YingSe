"""Compare time-matched MOVs. All measurements include independent video decoding."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
from shutil import copyfile
from contextlib import ExitStack

import numpy as np
import verify_exports as decoder
from export_examples import Client,digest,save


PAIR=["08-运动基准","09-遮挡干扰"]
OUTPUT={"原片":"motion.mp4","分区":"分区.mov","曲线":"曲线.mov"}


def generate(root,stage):
    src=root/"02-演示输入"/"02-人像找帧"/"原片"/"target.mp4"
    ref=root/"04-全部对照"/"原尺寸"/"T26"/"reference.png"
    for i,name in enumerate(PAIR):
        folder=stage/"02-演示输入"/name
        for title in ("原片","参考"):
            (folder/title).mkdir(exist_ok=True,parents=True)
        r=folder/"参考"/"reference.png"
        if not r.exists():
            copyfile(ref,r)
        assert digest(ref)==digest(r)
        p=folder/"原片"/OUTPUT["原片"]
        if not p.exists():
            effect=("drawbox=x=230:y=0:w=192:h=260:color=0x191919:t=fill:enable='between(n,20,39)'"
                    if i else "null")
            subprocess.run(decoder.ff("-n","-i",src,"-vf",effect,"-map","0:v:0","-map","0:a:0",
                "-fps_mode","passthrough","-c:v","libx264","-crf","0","-pix_fmt","yuv420p",
                "-c:a","copy","-movflags","+faststart",p),check=True,timeout=40)


def measure(base,paths,kind):
    records=[]
    inputs=(kind=="原片")
    audio=[decoder.audio(p) for p in paths]
    assert len(audio[0]) and np.array_equal(audio[0],audio[1])
    with ExitStack() as stack:
        read=[stack.enter_context(decoder.frames(p,"scale=640:360" if inputs else decoder.PRORES,640,360)) for p in paths]
        for i in range(75):
            a,b=[f(1)[0].astype(np.int16) for f in read]
            e=np.abs(a-b)
            window=e[84:166,58:182]
            full=float(e.mean())
            if inputs:
                outer=e.copy()
                if 20<=i<40:
                    assert full>5
                    outer[:268,222:430]=0
                assert not outer.any(), (i,int(outer.max()))
            if i<20 or inputs:
                assert not window.any(),(i,window.max())
            if i<20:
                assert full==0
            records.append(dict(frame=i,window=float(window.mean()),full=full,peak_window=int(window.max())))
    match=[r["full"] for r in records]
    interval=[r["window"] for r in records[20:40]]
    frame=next((i for i in range(40,75) if max(match[i:])<=1),None)
    return dict(files=[p.relative_to(base).as_posix() for p in paths],sha256=[digest(p) for p in paths],
                audio_samples_including_channels=len(audio[0]),window_mean=float(np.mean(interval)),
                window_peak=max(interval),window_peak_frame=20+interval.index(max(interval)),
                whole_frame_40=match[40],whole_frame_post_max=max(match[40:]),
                first_sustained_le_1=frame, elapsed_after_clear=None if frame is None else (frame-40)/25, rows=records)


def main():
    parser=ArgumentParser()
    for k in ("root","stage","session","ffmpeg"):
        parser.add_argument(k,type=Path)
    args=parser.parse_args()
    decoder.BINARY=args.ffmpeg.resolve()
    base=args.stage
    generate(args.root,base)
    raw=[base/"02-演示输入"/p/"原片"/OUTPUT["原片"] for p in PAIR]
    results={"原片":measure(base,raw,"原片")}
    print("outside occlusion area unchanged",flush=True)
    service=Client(base,args.session)
    for name in PAIR:
        service.inputs(name)
        for mode,key in [("spatial","分区"),("tone","曲线")]:
            service.analyze(mode,mode)
            service.export(OUTPUT[key])
    for key in ("分区","曲线"):
        paths=[base/"03-成片与色表"/p/OUTPUT[key] for p in PAIR]
        results[key]=measure(base,paths,key)
        print(key,{k:v for k,v in results[key].items() if k not in ("files","sha256","rows")})
    save(base/"05-实验与核验"/"遮挡核验.json",results)


if __name__=="__main__":
    main()
