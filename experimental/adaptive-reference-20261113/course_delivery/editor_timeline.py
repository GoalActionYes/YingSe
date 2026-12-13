"""MLT 7.43 CLI interchange test. No application, editor UI or model imports."""
from pathlib import Path
import argparse
import xml.etree.ElementTree as ET
import subprocess
import shutil
import json
import hashlib
from math import gcd
import time

import numpy as np

import verify_exports as audit
from export_examples import save


ZIP = "d704c12a8ce6d1fbe1a13155578ee5cf36b749a26503500cce38d8e68f900b0d"
CASES = {
    "02": ("02-人像找帧","fixed","剪辑成片.mov",640,360,25,75,44100,1),
    "04": ("04-电影片段","fixed","剪辑成片.mov",1280,534,24,192,48000,2),
    "06": ("06-原比例切镜","tone","参考曲线-剪辑.mov",1280,534,24,192,48000,2),
}


def sha(f):
    with f.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def copy(src,dst):
    if not dst.exists():
        shutil.copyfile(src,dst)
    if sha(src)!=sha(dst):
        raise ValueError(f"File differs: {dst.name}")


def prop(node, **keys):
    for k,v in keys.items():
        ET.SubElement(node,"property",name=k.replace("__",":").replace("_dot_",".")).text=str(v)


def project(folder, label, width, height, fps, count):
    # Both untagged camera examples are decoded as 601 by our RGB input path.
    # MOV is tagged Rec.709. Preserve those YUV coefficients. Do not convert transfer here.
    mov = label=="baked"
    matrix = "709" if mov else "601"
    d = gcd(width,height)
    root = ET.Element("mlt",LC_NUMERIC="C",title="YingSe "+label,producer="tractor0")
    ET.SubElement(root,"profile",width=str(width),height=str(height),progressive="1",
                  sample_aspect_num="1",sample_aspect_den="1",display_aspect_num=str(width//d),
                  display_aspect_den=str(height//d),frame_rate_num=str(fps),frame_rate_den="1",colorspace=matrix)
    clip = ET.SubElement(root,"chain",id="chain0",out=str(count-1))
    resource="graded.mov" if mov else "source.mp4"
    prop(clip,length=count,resource=resource,mlt_service="avformat",seekable=1,
         shotcut__caption=resource,video_index=0,audio_index=1,force_colorspace=matrix)
    if label=="cube":
        filt=ET.SubElement(clip,"filter",id="filter0")
        prop(filt,mlt_service="avfilter.lut3d",av_dot_file="grade.cube",av_dot_interp="tetrahedral")
    bin_=ET.SubElement(root,"playlist",id="main_bin")
    prop(bin_,**{"xml_retain":1})
    ET.SubElement(bin_,"entry",producer="chain0",**{"in":"0","out":str(count-1)})
    bg=ET.SubElement(root,"producer",id="black",out=str(count-1))
    prop(bg,resource="black",mlt_service="color",length=count,set__test_audio=0)
    back=ET.SubElement(root,"playlist",id="background")
    ET.SubElement(back,"entry",producer="black",**{"in":"0","out":str(count-1)})
    tr=ET.SubElement(root,"playlist",id="playlist0")
    prop(tr,shotcut__video=1,shotcut__name="V1")
    ET.SubElement(tr,"entry",producer="chain0",**{"in":"0","out":str(count-1)})
    tractor=ET.SubElement(root,"tractor",id="tractor0",**{"in":"0","out":str(count-1)})
    prop(tractor,shotcut=1,shotcut__projectAudioChannels=2,shotcut__projectFolder=".")
    ET.SubElement(tractor,"track",producer="background",hide="audio")
    ET.SubElement(tractor,"track",producer="playlist0")
    link=ET.SubElement(tractor,"transition",id="transition0")
    prop(link,mlt_service="mix",a_track=0,b_track=1,always_active=1,sum=1)
    doc=ET.ElementTree(root)
    ET.indent(doc)
    file=folder/(label+".mlt")
    content=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    if not file.exists():
        file.write_bytes(content)
    if content!=file.read_bytes():
        raise ValueError("Different project. Use a new staging folder.")
    return file


def prepare(root,package,s):
    name,kind,mov,w,h,fps,n,hz,a=CASES[s]
    targets=root/"03-成片与色表"/name
    dest=package/s
    dest.mkdir(parents=True,exist_ok=True)
    for src,filename in [(next((root/"02-演示输入"/name/"原片").glob("*.mp4")),"source.mp4"),
            (targets/mov,"graded.mov"),(targets/(kind+"-srgb.cube"),"grade.cube")]:
        copy(src,dest/filename)
    for key in ("original","cube","baked"):
        project(dest,key,w,h,fps,n)
    return dest


def render(melt,dest,work,s,which):
    name,kind,mov,w,h,fps,n,rate,ch=CASES[s]
    clip=dest/(("cube" if which=="second" else which)+".mlt")
    target=work/(s+"-"+which+".mkv")
    cmd=[melt,"-silent","-abort","xml:"+(clip.as_posix() if which=="second" else clip.name),"-consumer","avformat:"+target.as_posix(),
         "vcodec=ffv1","pix_fmt=bgr0","acodec=pcm_s16le","ar="+str(rate),"channels="+str(ch),
         "real_time=-1","threads=3","f=matroska"]
    if target.exists():
        raise FileExistsError(target)
    t=time.perf_counter()
    result=subprocess.run(cmd,capture_output=True,cwd=work if which=="second" else dest,timeout=150,stdin=subprocess.DEVNULL)
    elapsed=time.perf_counter()-t
    log=work/(s+"-"+which+".log")
    log.write_bytes(result.stderr+result.stdout)
    if result.returncode or not target.exists() or target.stat().st_size<1000:
        raise RuntimeError(result.returncode,log.read_text(encoding="utf8",errors="replace")[-800:])
    print(s,which,round(elapsed,2),target.stat().st_size,log.stat().st_size,flush=True)
    return target



# For the separate tag-aware check, the host has already converted 709 YUV to RGB.
MOV_TRANSFER=("format=gbrp,zscale=transferin=709:transfer=iec61966-2-1:primariesin=709:"
              "primaries=709:rangein=full:range=full,format=gbrp16le,format=rgb24")


def verify(dest,work,s):
    from contextlib import ExitStack
    _,_,_,w,h,fps,n,rate,ch=CASES[s]
    idx=("original","cube","baked","second")
    outputs={label:work/(s+"-"+label+".mkv") for label in idx}
    digests={label:hashlib.sha256() for label in idx}
    errors={}
    def diff(key,x,y):
        e=np.abs(x.astype(np.int16)-y).mean(axis=(1,2,3))
        errors.setdefault(key,[]).extend(e.tolist())
    logs={}
    for k,f in outputs.items():
        msg=f.with_suffix(".log").read_text(encoding="utf8",errors="replace").strip()
        if msg:
            logs[k]="discarded AAC sample timestamps" if all(
               "Could not update timestamps for discarded samples" in row for row in msg.splitlines()) else "check original log"
    with ExitStack() as stack:
        inputs={"raw":(dest/"source.mp4",None),"mov":(dest/"graded.mov",audit.PRORES),
                "corrected":(outputs["baked"],MOV_TRANSFER),**{k:(v,None) for k,v in outputs.items()}}
        streams={k:stack.enter_context(audit.frames(p,filt,w,h)) for k,(p,filt) in inputs.items()}
        batch=max(3,5000000//(w*h))
        for i in range(0,n,batch):
            count=min(n-i,batch)
            data={k:read(count) for k,read in streams.items()}
            assert all(x.shape==(count,h,w,3) for x in data.values())
            for k in idx:
                digests[k].update(data[k])
            both=np.concatenate((data["raw"],data["original"]),axis=0)
            goal,via_host=np.split(audit.apply_lut(dest/"grade.cube",both),2)
            diff("source_roundtrip",data["raw"],data["original"])
            diff("cube_end_to_end",data["cube"],goal)
            diff("cube_filter",data["cube"],via_host)
            diff("cube_effect",data["cube"],data["original"])
            diff("mov_file_managed",data["mov"],goal)
            diff("mov_host_plain",data["baked"],goal)
            diff("mov_host_managed",data["corrected"],goal)
            diff("mov_host_vs_cube_plain",data["baked"],data["cube"])
            diff("mov_host_vs_cube_managed",data["corrected"],data["cube"])
    decoded={k:v.hexdigest() for k,v in digests.items()}
    stats={k:dict(average=float(np.mean(v)),worst=max(v),worst_index=v.index(max(v)),
                  pass_1_5=(max(v)<=1.5 if k!="cube_effect" else None),by_frame=v) for k,v in errors.items()}
    sounds={}
    raw=audit.audio(dest/"source.mp4")
    ref_count=n*rate*ch//fps
    for label,f in outputs.items():
        a=audit.audio(f)
        size=min(len(raw),len(a))
        sounds[label]=dict(samples_per_channel=len(a)//ch,expected=ref_count//ch,
                     rms=float(np.sqrt(np.mean(a.astype(float)**2))),
                     sha256=hashlib.sha256(a).hexdigest(),original_pcm_length=len(raw)//ch,
                     pcm_max_delta=int(np.abs(a[:size].astype(np.int32)-raw[:size]).max()))
    valid=(decoded["cube"]==decoded["second"] and stats["cube_effect"]["average"]>.1
           and all(a["samples_per_channel"]==a["expected"] and a["rms"]>0 for a in sounds.values())
           and sounds["cube"]["sha256"]==sounds["second"]["sha256"] and "check original log" not in logs.values())
    summary=dict(case=s,width=w,height=h,fps=fps,frames=n,rate=rate,channels=ch,media=decoded,
                 sha256={f.name:sha(f) for f in dest.iterdir() if f.suffix in {".mlt",".cube",".mp4",".mov"}},
                 audio=sounds,metrics=stats,logs=logs,cli_roundtrip=valid)
    print(s,valid,{k:round(v["worst"],3) for k,v in stats.items()},flush=True)
    return summary


def run(root,package,work,melt,ffmpeg,mode="all"):
    audit.BINARY=ffmpeg
    work.mkdir(parents=True,exist_ok=True)
    if mode!="prepare":
        identity=subprocess.run([melt,"-version"],capture_output=True,timeout=60,check=True)
        version=(identity.stdout+identity.stderr).decode(errors="replace").splitlines()[0]
        print(version,flush=True)
    reports=[]
    for s in CASES:
        dest=prepare(root,package,s)
        if mode in {"all","render"}:
            for which in ("original","cube","baked","second"):
                render(melt,dest,work,s,which)
        if mode in {"all","verify"}:
            reports.append(verify(dest,work,s))
    if reports:
        save(package/"editor-report.json",dict(mlt=version,files=reports,
             scope="MLT CLI, no GUI, Premiere or Resolve. RGB8 MAE, 0-based worst frame. Four FFV1 and PCM renders per source."))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ["root","package","work","melt","ffmpeg"]:
        p.add_argument(name,type=lambda arg:Path(arg).resolve())
    p.add_argument("--mode",choices=["all","prepare","render","verify"],default="all")
    run(**vars(p.parse_args()))
