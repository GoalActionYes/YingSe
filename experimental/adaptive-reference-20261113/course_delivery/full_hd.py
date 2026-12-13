"""Controlled 1080p throughput check. No claim of native 1080p capture or a host player."""
from argparse import ArgumentParser
from base64 import b64decode
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from time import perf_counter

from PIL import Image
import numpy as np

from export_examples import Client, digest, save
import verify_exports as audit


def run(root, work, session, binary, modes):
    source=root/"02-演示输入"
    original=source/"06-原比例切镜"/"原片"/"scene-cuts.mp4"
    ref=source/"06-原比例切镜"/"参考"/"R03.png"
    clip=work/"source.mp4"
    work.mkdir(exist_ok=True,parents=True)
    audit.BINARY=binary.resolve()
    if not clip.exists():
        subprocess.run(audit.ff("-ss","1.8","-i",original,"-t","3","-vf",
            "fps=30:start_time=0,scale=-2:1080,crop=1920:1080,setsar=1",
            "-c:v","libx264","-crf","15","-pix_fmt","yuv420p","-c:a","aac","-ar","48000",
            "-movflags","+faststart","-n",clip),check=True)
    same=work/"reference.png"
    if not same.exists():
        frame=subprocess.check_output(audit.ff("-i",clip,"-vf",r"select=eq(n\,18),scale=1920:1080",
              "-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"))
        rgb=np.frombuffer(frame,np.uint8).reshape(1080,1920,3)
        linear=np.array([[.91,.035,-.01],[.016,.935,0],[-.14,.055,.90]],np.float64)
        known=np.rint((rgb@linear.T+[16,1,2]).clip(0,255)).astype(np.uint8)
        Image.fromarray(known).save(same)
    app=Client(work,session)
    for mode in modes:
        name={"aligned":"01-同帧","tone":"02-曲线","spatial":"03-分区"}[mode]
        for part,f in (("原片",clip),("参考",same if mode=="aligned" else ref)):
            p=work/"02-演示输入"/name/part/f.name
            p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():
                shutil.copyfile(f,p)
            assert digest(p)==digest(f)
        app.inputs(name)
        app.analyze("tone" if mode=="tone" else "spatial",mode)
        if mode=="aligned":
            match=app.analysis["course"]["location"]
            assert match["examined"]==90 and abs(match["pts"]-.6)<1e-5
        checks=[]
        for level in (0,10,21,33,46,58,67,79,84,90,93,100):
            started=perf_counter()
            data=app.api("/api/preview",dict(mapping_id=app.mapping, strength=level/100,
                                            interactive=True,include_basis=False))
            dt=perf_counter()-started
            with Image.open(BytesIO(b64decode(data["after"].split(",")[-1]))) as im:
                im.load()
                wh=im.size
            checks.append(dt)
        app.analysis["interaction"]=dict(requests=len(checks),seconds=checks,dimensions=wh,
                 p50_p95_ms=(1000*np.percentile(checks,[50,95])).tolist(),
                 scope="Loopback preview response through JSON parse. Not browser slider or display latency.")
        print(mode,"preview",wh,app.analysis["interaction"]["p50_p95_ms"])
        app.export("result.mp4", mp4_quality="fine")
        video=app.output/"result.mp4"
        record=app.data[video.relative_to(work).as_posix()]
        settings=record["settings"]
        assert (settings["width"],settings["height"],settings["frames"],settings["fps"])==(1920,1080,90,30)
        with audit.frames(video,audit.BT709_MP4,1920,1080) as read:
            assert sum(len(read(3)) for _ in range(30))==90
        assert len(audit.audio(video))>0
        print("worker",settings["timing_seconds"])
    save(work/"scope.json",dict(original=digest(original),clip=digest(clip),reference_aligned=digest(same),
        reference_other=digest(ref),source="3 s scaled, center cropped and resampled from 1280x534 24fps. Includes a cut.",
        setting="1920x1080 30fps, 90 frames, audio, 100% effect, no manual edits, H.264 CRF7, verified full decode."))


if __name__=="__main__":
    parser=ArgumentParser()
    for key in ("root","work","session","binary"):
        parser.add_argument(key,type=Path)
    parser.add_argument("modes",nargs="*")
    args=parser.parse_args()
    run(args.root,args.work,args.session,args.binary,args.modes or ["aligned","tone","spatial"])
