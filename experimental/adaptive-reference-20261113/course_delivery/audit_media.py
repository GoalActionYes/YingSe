"""Validate the entire media handoff offline without opening user-generated data."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from argparse import ArgumentParser
import collections
import hashlib
import json
import re
import subprocess
from PIL import Image

from export_examples import save


def checksum(f):
    with f.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def audit_video(ff,root,path):
    rel=path.relative_to(root).as_posix()
    r=subprocess.run([ff,"-hide_banner","-nostdin","-v","info","-xerror","-threads","3",
        "-progress","pipe:1","-nostats","-i",path,"-map","0:v:0","-map","0:a:0?",
        "-fps_mode","passthrough","-f","null","-"],capture_output=True,timeout=150,check=True)
    txt=r.stderr.decode(errors="replace").split("Stream mapping:")[0]
    stream=next(s for s in txt.splitlines() if "Video: " in s)
    audio=next((s for s in txt.splitlines() if "Audio: " in s),"")
    width,height=re.search(r"\b(\d{2,5})x(\d{2,5})\b",stream).groups()
    rate=float(re.search(r"([\d.]+) fps",stream).group(1))
    out=r.stdout.decode()
    n=int(re.findall(r"^frame=(\d+)",out,re.M)[-1])
    assert n>0 and "progress=end" in out
    if path.name.startswith("映色_04_"):
        assert not audio and n==150
    elif rel.startswith(("02-","03-","08-")):
        assert audio,rel
    return dict(file=rel,sha256=checksum(path),width=int(width),height=int(height),
                fps=rate,decoded_frames=n,video=stream.split("Video: ")[1].split(" ")[0].strip(","),
                audio=audio.split("Audio: ")[1].split(" ")[0].strip(",") if audio else None)


def run(root,ff):
    paths=[root/f for f in ["02-演示输入","03-成片与色表","04-全部对照",
        "05-实验与核验/剪映原始回读","06-联合试用/匿名看图/images","08-剪辑时间线"]]
    files=sorted(p for d in paths for p in d.rglob("*") if p.is_file())
    png=[p for p in files if p.suffix.lower()==".png"]
    video=[p for p in files if p.suffix.lower() in {".mov",".mp4"}]
    def verify_image(p):
        with Image.open(p) as image:
            image.load()
            assert image.width>0 and image.height>0
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(verify_image,png))
    print("PNG",len(png),flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        movies=list(pool.map(lambda p:audit_video(ff,root,p),video))
    exports=root/"03-成片与色表"
    n=collections.Counter(f.suffix.lower() for f in exports.rglob("*") if f.is_file())
    assert n[".cube"]==12 and n[".png"]==7 and n[".mp4"]+n[".mov"]==18
    receipts=root/"05-实验与核验"
    lookup={r["file"]:r for r in movies}
    for filename in ("交付构建导出.json","遮挡实测导出.json"):
        for key,rec in json.loads((receipts/filename).read_text(encoding="utf-8")).items():
            assert rec["sha256"]==checksum(root/key)
            if key in lookup:
                row=lookup[key]
                for prop in ("width","height","fps"):
                    assert abs(rec["settings"][prop]-row[prop])<.01
                assert rec["settings"]["frames"]==row["decoded_frames"]
    data=dict(video_count=len(movies),frames=sum(r["decoded_frames"] for r in movies),
              image_count=len(png),exports={k:v for k,v in n.items() if k!=".html"},
              unique_movies=len({r["sha256"] for r in movies}),movies=movies)
    save(receipts/"媒体全解码.json",data)
    print({k:v for k,v in data.items() if k!="movies"})


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("ffmpeg",type=Path)
    a=p.parse_args()
    run(a.root.resolve(),a.ffmpeg.resolve())
