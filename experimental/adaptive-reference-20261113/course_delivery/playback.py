"""Real compressed proxy and export data. No claim of a physical browser or operator."""
from argparse import ArgumentParser
import io
import json
from pathlib import Path
import shutil
from time import monotonic,sleep

from PIL import Image
import numpy as np

from export_examples import Client, save, digest
import verify_exports as verify


def wait_for(app, body, url="/api/export"):
    job=app.api(url,body)
    started=monotonic()
    while job["status"] in ("running","queued"):
        if monotonic()-started>140:
            raise TimeoutError(url)
        sleep(.05)
        job=app.api("/api/jobs/"+job["id"])
    if job["status"]!="done":
        raise ValueError(job["error"])
    return job


def guards(root,app):
    source=root/"02-演示输入"/"07-海滩"/"原片"/"T13.png"
    ref=root/"02-演示输入"/"07-海滩"/"参考"/"R05.png"
    original=verify.image8(source)
    a,c=[app.api("/api/media",file=f)["id"] for f in (source,ref)]
    def load(ref_id,mode):
        return app.api("/api/analyze",dict(target_id=a,reference_id=ref_id,
                       time_seconds=0.,auto_frame=True,strategy=mode))
    def export(result,strength,adjustments=None):
        args=dict(mapping_id=result["mapping_id"],media_id=a,kind="png",
                  strength=strength,adjustments=adjustments or {})
        receipt=wait_for(app,args)
        with Image.open(io.BytesIO(app.api(receipt["result_url"],download=True))) as im:
            return np.asarray(im.convert("RGB"))
    data={}
    for mode in ("spatial","tone"):
        identical=load(a,mode)
        assert identical["course"]["route"]=="identity"
        same=export(identical,1)
        assert np.array_equal(same,original)
        result=load(c,mode)
        assert result["course"]["route"]==mode
        disabled=export(result,0)
        manual=export(result,0,{"basic":{"brightness":8}})
        manual_shift=verify.mae(manual,original)
        assert np.array_equal(disabled,original) and manual_shift>1
        data[mode]=dict(same_image=0,strength_zero=0,manual_at_zero_mae=manual_shift)
        if mode=="spatial":
            try:
                app.api("/api/export",dict(mapping_id=result["mapping_id"],media_id=a,kind="cube",strength=1.))
            except ValueError as exc:
                assert "CUBE" in str(exc) or "画面位置" in str(exc)
                data[mode]["cube_rejected"]=str(exc)
            else:
                raise ValueError("Spatial CUBE unexpectedly accepted")
    return data


def check(root,stage,entry):
    name="02-人像找帧"
    source=root/"02-演示输入"/name
    folder=stage/"02-演示输入"/name
    if not folder.exists():
        shutil.copytree(source,folder)
    app=Client(stage,entry)
    result=dict(build=app.build,checks=guards(root,app))
    print("guards",result,flush=True)
    app.inputs(name)
    app.analyze("spatial","aligned")
    started=monotonic()
    receipt=wait_for(app,dict(mapping_id=app.mapping,media_id=app.target["id"]),"/api/video-strength-preview")
    wall=monotonic()-started
    proxy=stage/"preview.mp4"
    if not proxy.exists():
        proxy.write_bytes(app.api(receipt["result_url"],download=True))
    info=app.api(receipt["report_url"])["settings"]
    w,h=info["preview_panel_width"],info["height"]
    assert (w,h,info["frames"])==(480,270,90)
    app.export("strength73.mp4",strength=.73,mp4_quality="fine")
    app.export("strength73.mov",strength=.73)
    app.export("strength73-srgb.cube",strength=.73)
    cube=app.output/"strength73-srgb.cube"
    target=folder/"原片"/"target.mp4"
    # Proxy contents are separately decoded and mixed at the same alpha used by the client.
    errors=[]
    basis=[]
    with verify.frames(proxy,verify.BT709_MP4,2*w,h) as a, verify.frames(app.output/"strength73.mp4",
        verify.BT709_MP4+f",scale={w}:{h}:flags=bilinear,format=rgb24",w,h) as b:
        for i in range(90):
            joined=a(1)[0]
            before=joined[:,:w].astype(np.float32)
            after=joined[:,w:].astype(np.float32)
            mixed=np.rint(.27*before+.73*after).astype(np.uint8)
            basis.append(float(abs(after-before).mean()))
            errors.append(verify.mae(mixed,b(1)[0]))
    assert len(errors)==90 and min(basis)>1
    result["preview"]=dict(size=[2*w,h],seconds=wall,frames=90,proxy=digest(proxy),
        changed=float(np.mean(basis)),mix=.73,mean=float(np.mean(errors)),peak=max(errors),
        frames_mae=errors,scope="Independent RGB8 blend of decoded halves compared with scaled MP4. No physical display measurement.")
    for extension in ("mp4","mov"):
        mov=extension=="mov"
        out=app.output/("strength73."+extension)
        n=75 if mov else 90
        err=[]
        with verify.frames(target,("fps=30," if not mov else "")+"scale=640:360",640,360) as a, verify.frames(
                out,verify.PRORES if mov else verify.BT709_MP4,640,360) as b:
            for i in range(n//15):
                truth=verify.apply_lut(cube,a(15))
                delta=abs(b(15).astype(np.int16)-truth)
                err.extend(delta.mean(axis=(1,2,3)).tolist())
        assert len(err)==n and len(verify.audio(out))
        result[extension]=dict(frames=n,cube=digest(cube),sha256=digest(out),mean=float(np.mean(err)),peak=max(err),
                    frame_mae=err,scope="CUBE vs exported video at 73% strength, both on original source, no manual edits")
    for group in ("preview","mp4","mov"):
        print(group,result[group]["mean"],result[group]["peak"])
    save(stage/"playback.json",result)


if __name__=="__main__":
    parser=ArgumentParser()
    for key in ("root","stage","session","binary"):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    verify.BINARY=args.binary.resolve()
    check(args.root,args.stage,args.session)
