"""Fixed temporal retrieval check, executed by the packaged isolated Python."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
from time import perf_counter
import json
import subprocess
import numpy as np
from PIL import Image

from reference_color_app import media
from spatial_video_color import ConsistentVideoColorStore
from course_locator import locate


IDS=[0,17,56,93,144,187,242,287]
JPEG=[17,93,187,287]
MATRICES=[([[.92,.03,0],[.02,.94,.01],[.04,.015,.83]],[17,3,1]),
          ([[.84,.04,.01],[0,.93,.045],[.015,.04,.95]],[1,6,15])]


def verify(root,film,work):
    binary=root/"运行依赖/app/.deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    work.mkdir(parents=True,exist_ok=True)
    f=work/"source.mp4"
    args=[binary,"-nostdin","-v","error","-xerror","-n"]
    subprocess.run(args+["-ss","254","-i",film,"-t","12","-map","0:v:0","-vf","fps=24",
               "-an","-pix_fmt","yuv420p","-c:v","libx264","-crf","13",f],check=True)
    select="select="+"+".join("eq(n\\,"+str(i)+")" for i in IDS)
    buf=subprocess.check_output(args+["-i",f,"-vf",select,"-fps_mode","passthrough","-f","rawvideo",
                                      "-pix_fmt","rgb24","pipe:1"])
    frames=np.frombuffer(buf,np.uint8).reshape(len(IDS),534,1280,3)
    examples=[]
    for i,(idx,rgb) in enumerate(zip(IDS,frames)):
        mat,bias=MATRICES[i%2]
        out=Image.fromarray(np.rint((rgb@np.array(mat).T+bias).clip(0,255)).astype(np.uint8))
        p=work/("p"+str(i)+".png")
        out.save(p)
        examples.append(("png",idx,p))
        if idx in JPEG:
            jpg=p.with_suffix(".jpg")
            out.save(jpg,quality=88)
            examples.append(("jpeg",idx,jpg))
        if idx==144:
            out.crop((128,53,1152,481)).resize(out.size,Image.Resampling.LANCZOS).save(work/"crop.png")
    Image.new("RGB",(1280,534),(128,128,128)).save(work/"flat.png")
    sample=root/"02-演示输入"
    examples.extend([("unrelated-film",None,sample/"04-电影片段/参考/reference.png"),
                     ("unrelated-person",None,sample/"02-人像找帧/参考/reference.png"),
                     ("crop",None,work/"crop.png"),("flat",None,work/"flat.png")])
    store=object.__new__(ConsistentVideoColorStore)
    target=dict(kind="video",path=str(f),metadata=media.probe_media(f))
    rows=[]
    for k,expected,path in examples:
        ref=dict(kind="image",path=str(path),metadata=media.probe_media(path))
        started=perf_counter()
        located=locate(store,target,ref,0.)
        elapsed=perf_counter()-started
        found=round(24*located["pts"]) if located.get("matched") else None
        passed=(expected==found and located["status"] not in ("scan_unavailable","unsupported"))
        print(k,expected,found,located["status"],round(elapsed,2),flush=True)
        rows.append(dict(type=k,expected_frame=expected,actual_frame=found,correct=passed,
                         seconds=elapsed,reference=sha256(path.read_bytes()).hexdigest(),details=located))
    report=dict(scope="One interval of Tears of Steel, 254s to 266s. Locator only. No user trial.",
                original_fps=24,frames=288,clip=sha256(f.read_bytes()).hexdigest(),transforms=MATRICES,rows=rows)
    with (work/"location.json").open("x",encoding="utf8") as fp:
        json.dump(report,fp,ensure_ascii=False,indent=2)


if __name__=="__main__":
    parser=ArgumentParser()
    for s in ("root","film","work"):
        parser.add_argument(s,type=Path)
    args=parser.parse_args()
    verify(args.root.resolve(),args.film.resolve(),args.work.resolve())
