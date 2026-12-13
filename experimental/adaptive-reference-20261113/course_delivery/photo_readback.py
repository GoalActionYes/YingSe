"""Audit actual samples and recompute RGB8 / CIEDE2000 from the handoff without model code."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import json
import subprocess
import numpy as np
from PIL import Image
from skimage.color import rgb2lab, deltaE_ciede2000
from panels import digest, read, retain


def values(x, target, lab):
    assert x.shape==target.shape
    mae=int(np.abs(x.astype(np.int16)-target).sum())/x.size
    delta=deltaE_ciede2000(rgb2lab(x),lab)
    return dict(mae=mae,de00=float(np.mean(delta)))


def sample(file, i, ffmpeg):
    # The saved clips are 30fps, five seconds per item. Use frame number, not the study's time seek.
    frame=150*i+75
    data=subprocess.check_output([str(ffmpeg),"-nostdin","-v","error","-xerror","-threads","3","-i",str(file),
          "-vf",f"select=eq(n\\,{frame})","-fps_mode","passthrough","-frames:v","1","-f","rawvideo",
          "-pix_fmt","rgb24","pipe:1"],timeout=65)
    return np.frombuffer(data,np.uint8).reshape(512,768,3)


def summary(batch, first, other):
    diff={k:r[first]["mae"]-r[other]["mae"] for k,r in batch.items()}
    return dict(n=len(batch),wins=[k for k,x in diff.items() if x<-.1],ties=[k for k,x in diff.items() if abs(x)<=.1],
           losses=[k for k,x in diff.items() if x>.1],
           severe=[k for k,x in diff.items() if x>5 and x>batch[k][other]["mae"]*.25],
           lower_both=[k for k,d in diff.items() if d<-.1 and batch[k][first]["de00"]<batch[k][other]["de00"]])


def check(root, ffmpeg, old):
    gallery=root/"04-全部对照"
    evidence=root/"05-实验与核验"
    saved=evidence/"剪映原始回读"
    table=read(evidence/"逐图证据.json")
    if old:
        previous=read(old/"measured.json")["audit"]["videos"]
        for tag in ("first","off"):
            assert retain(old/"delivery"/(tag+".mp4"),saved/(tag+".mp4"))==previous[tag]
            retain(old/tag/"manifest.json",saved/(tag+".json"))
    paths={t:saved/(t+".mp4") for t in ("first","off")}
    checks={t:read(saved/(t+".json")) for t in paths}
    for key in paths:
        assert digest(paths[key])==checks[key]["sha"]
    rows={}
    selected={}
    largest=0.
    n=0
    app=read(evidence/"软件与冻结像素核对.json")
    signatures={(x["id"],x["strategy"]):x["rgb_sha256"] for x in app}
    assert len(signatures)==134
    for i,entry in enumerate(table):
        k=entry["id"]
        files={m:gallery/path for m,path in entry["files"].items()}
        assert all(digest(path)==entry["sha"][m] for m,path in files.items())
        with Image.open(gallery/entry["board"]) as sheet:
            assert sheet.size==(3228,1450) and digest(gallery/entry["board"])==entry["board_sha256"]
        def image(m):
            with Image.open(files[m]) as inp:
                return np.array(inp.convert("RGB"))
        for m in ("candidate","tuned"):
            import hashlib
            assert hashlib.sha256(image(m).tobytes()).hexdigest()==signatures[k,"tone" if m=="candidate" else "spatial"]
        if "answer" not in files:
            assert "jianying" not in files and not entry["scores"]
            continue
        y=image("answer")
        lab=rgb2lab(y)
        rows[k]={}
        for name,score in entry["scores"].items():
            x=image(name)
            scores=values(x,y,lab)
            err=max(abs(score[m]-scores[m]) for m in ("mae","de00"))
            assert err<=.00000051,(k,name,score,scores)
            largest=max(largest,err)
            rows[k][name]={s:round(v,6) for s,v in scores.items()}
            n+=1
        if i<15:
            assert k==f"T{i+1:02d}"
            actual=sample(paths["first"],i,ffmpeg)
            original=image("original")
            assert np.array_equal(actual,image("jianying"))
            assert digest(files["jianying"])==checks["first"]["rows"][k]["sha"]
            bypass=sample(paths["off"],i,ffmpeg)
            floor=float(np.abs(bypass.astype(np.int16)-original).mean())
            assert abs(floor-checks["off"]["rows"][k]["change"])<1e-7
            jy=rows[k]["jianying"]
            candidate=rows[k]["candidate"]
            selected[k]=dict(frame=150*i+75, at_seconds=5*i+2.5, reference=entry["ref"],
                off_rgb_mae=floor, margin_rgb=jy["mae"]-candidate["mae"], margin_de=jy["de00"]-candidate["de00"])
        else:
            assert "jianying" not in files
        print(k,n,flush=True)
    book={r["id"]:r for r in table}
    development={k:rows[k] for k in selected}
    independent={k:r for k,r in rows.items() if book[k]["group"]=="独立原片"}
    assert len(rows)==57 and len(development)==15 and len(independent)==24
    def aggregate(items):
        return {m:{v:float(np.mean([r[m][v] for r in items.values()])) for v in ("mae","de00")}
               for m in next(iter(items.values()))}
    groups=defaultdict(dict)
    for k,r in selected.items():
        groups[r["reference"]][k]=rows[k]
    beyond=[k for k,r in selected.items() if r["margin_rgb"]>r["off_rgb_mae"]]
    over=[k for k in beyond if selected[k]["margin_de"]>0]
    report=dict(pairs=n,max_rounding=largest,app_matches=len(signatures),
        clip_hashes={k:v["sha"] for k,v in checks.items()}, original_grades=selected,
        offset_mean=float(np.mean([r["off_rgb_mae"] for r in selected.values()])),
        wins_larger_than_observed_offset=beyond,lower_both_and_larger_than_offset=over,
        groups={k:aggregate(x) for k,x in groups.items()}, fifteen=aggregate(development),
        comparison={m:summary(development,"candidate",m) for m in next(iter(development.values())) if m!="candidate"},
        baseline={m:summary(development,"tuned",m) for m in ("author","palette","jianying")},
        reserved=aggregate(independent), new_comparison=summary(independent,"candidate","tuned"),
        negative=summary(independent,"candidate","original"),
        caveat="Bypass codec difference is neither an error bound nor a score correction. Do not change gates.")
    (evidence/"整组照片独立复算.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print("photos",n,"raw mean difference",report["offset_mean"],"larger",beyond,"both",over)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("ffmpeg",type=Path)
    parser.add_argument("--from-old",type=Path,default=None)
    args=parser.parse_args()
    check(args.root,args.ffmpeg,args.from_old)
