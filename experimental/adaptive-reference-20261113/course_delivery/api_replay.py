"""Exercise the actual bundled service on frozen two-image inputs. No score data is uploaded."""
from argparse import ArgumentParser
from io import BytesIO
import hashlib
import json
from pathlib import Path
import time
from PIL import Image
import numpy as np

from export_examples import Client, save


def png(app,mapping,target):
    body={"mapping_id":mapping,"media_id":target,"kind":"png","strength":1.}
    started=time.monotonic()
    job=app.api("/api/export",body)
    while job["status"] in ("queued","running"):
        if time.monotonic()-started>180:
            raise TimeoutError("PNG")
        time.sleep(.04)
        job=app.api("/api/jobs/"+job["id"])
    if job["status"]!="done":
        raise ValueError(job["error"])
    buf=app.api(job["result_url"],download=True)
    with Image.open(BytesIO(buf)) as im:
        im.load()
        assert im.format=="PNG"
        return np.asarray(im.convert("RGB"))


def run(root,session,receipt):
    gallery=root/"04-全部对照"
    rows=json.loads((root/"05-实验与核验"/"逐图证据.json").read_text(encoding="utf8"))
    app=Client(root,session)
    state={"build":app.build,"rows":[]}
    if receipt.is_file():
        state=json.loads(receipt.read_text(encoding="utf8"))
        assert state["build"]==app.build
    completed={(r["id"],r["mode"]) for r in state["rows"]}
    for entry in rows:
        ident=entry["id"]
        files=entry["files"]
        if all((ident,mode) in completed for mode in ("spatial","tone")):
            continue
        original,reference=[app.api("/api/media",file=gallery/files[m]) for m in ("original","reference")]
        for mode,column in (("spatial","tuned"),("tone","candidate")):
            if (ident,mode) in completed:
                continue
            start=time.monotonic()
            result=app.api("/api/analyze",dict(target_id=original["id"],reference_id=reference["id"],
               strategy=mode,time_seconds=0.,auto_frame=True))
            reported=result["course"]["route"]
            assert reported==mode and result["fixed_cube_supported"]==(mode=="tone")
            a=time.monotonic()
            rgb=png(app,result["mapping_id"],original["id"])
            end=time.monotonic()
            with Image.open(gallery/files[column]) as truth:
                expected=np.asarray(truth.convert("RGB"))
            delta=np.abs(rgb.astype(np.int16)-expected)
            assert not delta.any(),(ident,mode,delta.max())
            state["rows"].append(dict(id=ident,mode=mode,reported=reported,max_code_delta=int(delta.max()),
                rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),analysis_s=a-start,png_s=end-a))
            save(receipt,state)
        print(ident,len(state["rows"]),flush=True)
    assert len(state["rows"])==134 and len({(x["id"],x["mode"])for x in state["rows"]})==134
    print("exact",len(state["rows"]))


if __name__=="__main__":
    parser=ArgumentParser()
    for key in ("root","session","receipt"):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    run(args.root,args.session,args.receipt)
