"""Local SDR export check. Does not read an answer image, an editor or the model."""
from pathlib import Path
from argparse import ArgumentParser
import hashlib
import importlib.util
import json
import re
import subprocess
import tempfile
import sys

import numpy as np
from PIL import Image


def get_reader():
    src=Path(__file__).resolve().with_name("verify_exports.py")
    spec=importlib.util.spec_from_file_location("yingse_offline_readback",src)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reader=get_reader()
NO_FRAMES="原片和成片帧数或尺寸不匹配。不要使用已剪短、调速、带字幕或二次裁切的成片。"


def stage_table(table,scratch):
    if table.suffix.lower()!=".cube" or not 1_000_000<table.stat().st_size<25_000_000:
        raise ValueError("请选择映色直接导出的 64³ CUBE 文件。")
    raw=table.read_bytes()
    header=[x.strip() for x in raw.split(b"\n",4)[:4]]
    titles={b'TITLE "Reference Color"':"srgb",b'TITLE "Reference Color - Rec.709 Gamma 2.4"':"709"}
    if header[0] not in titles or header[1:]!=[b"LUT_3D_SIZE 64",b"DOMAIN_MIN 0 0 0",b"DOMAIN_MAX 1 1 1"]:
        raise ValueError("无法确认这张表的色彩空间或尺寸。请选择映色直接导出的 64³ 表。")
    profile=titles[header[0]]
    local=scratch/("grade-"+profile+".cube")
    local.write_bytes(raw)
    values=np.loadtxt(local,dtype=np.float32,skiprows=4,comments=None)
    if values.shape!=(64**3,3) or not np.isfinite(values).all() or values.min()<0 or values.max()>1:
        raise ValueError("色表数据不完整，或数值超出范围。请重新导出。")
    return local,profile,hashlib.sha256(raw).hexdigest()


def check_png(source,table,result):
    def read(p):
        with Image.open(p) as im:
            if (im.format!="PNG" or im.mode!="RGB" or im.info.get("icc_profile")
                    or "transparency" in im.info or getattr(im,"is_animated",False)
                    or im.getexif().get(274,1)!=1 or im.width*im.height>40_000_000):
                raise ValueError("图片检查限普通 sRGB、RGB 三通道、无透明和额外颜色配置的静态 PNG。")
            with p.open("rb") as stream:
                depth=stream.read(25)[24]
            if depth!=8:
                raise ValueError("仅针对 8 位 PNG。")
            return np.array(im)
    x,y=read(source),read(result)
    if x.shape!=y.shape:
        raise ValueError("PNG 尺寸不同，请检查是否选错、旋转或缩放。")
    h,w=x.shape[:2]
    total=peak=changed=0
    row_count=max(1,3000000//w)
    for i in range(0,h,row_count):
        block=x[i:i+row_count]
        pred=reader.apply_lut(table,block[None])[0]
        diff=np.abs(pred.astype(np.int16)-y[i:i+row_count])
        peak=max(peak,int(diff.max()))
        total+=int(diff.sum())
        changed+=int(np.abs(y[i:i+row_count].astype(np.int16)-block).sum())
    return dict(type="png",width=w,height=h,frames=1,mae=total/x.size,max_channel=peak,
                change=changed/x.size,within_limit=peak<=1,threshold="max_channel <= 1")


def metadata(p):
    proc=subprocess.run([str(reader.BINARY),"-hide_banner","-nostdin","-protocol_whitelist","file,pipe",
                         "-f","mov","-i",str(p)],capture_output=True,timeout=45)
    text=proc.stderr.decode("utf-8",errors="replace")
    streams=[s for s in text.splitlines() if "Video: " in s and "(attached pic)" not in s]
    if len(streams)!=1:
        raise ValueError("需要单路常规视频。请先确认文件可完整播放。")
    video=streams[0]
    dim=re.search(r"\b(\d{2,5})x(\d{2,5})\b",video)
    fps=re.search(r"([\d.]+) fps",video)
    if not dim or not fps or "rotation of" in text or any(
            s in video.lower() for s in ("smpte2084","arib-std-b67","bt2020","full-range","yuvj","(pc,")):
        raise ValueError("此工具仅检查未旋转的常规 SDR 视频。请排除 HDR、全范围和异常时间码。")
    w,h=map(int,dim.groups())
    if w*h>4096*2160:
        raise ValueError("检查工具的单帧上限为 4096 × 2160。")
    return video,w,h,float(fps.group(1)),"Audio: " in text


def audio_seconds(p):
    args=reader.ff("-progress","pipe:1","-nostats","-i",p,"-map","0:a:0","-vn","-f","null","-")
    reply=subprocess.run(args,check=True,stdout=subprocess.PIPE,timeout=180).stdout
    times=re.findall(rb"^out_time_us=(\d+)",reply,re.M)
    if not times or int(times[-1])<=0:
        raise ValueError("音轨存在但没有解出有效时长。")
    return int(times[-1])/1e6



def cache_table(table):
    """Evaluate the same independent interpolation once on the finite RGB8 domain."""
    out=np.empty((256,256,256,3),np.uint8)
    grid=np.empty((16,256,256,3),np.uint8)
    grid[...,1]=np.arange(256,dtype=np.uint8)[None,:,None]
    grid[...,2]=np.arange(256,dtype=np.uint8)[None,None,:]
    for i in range(0,256,16):
        grid[...,0]=np.arange(i,i+16,dtype=np.uint8)[:,None,None]
        out[i:i+16]=reader.apply_lut(table,grid)
    return out


def from_cache(cache,x):
    return cache[x[...,0],x[...,1],x[...,2]]


def check_video(source,table,result):
    src,ws,hs,fr,has_audio=metadata(source)
    v,w,h,fps,kept=metadata(result)
    if (w,h)!=(ws,hs) or not 0<fps<=240:
        raise ValueError(NO_FRAMES)
    movie=result.suffix.lower()==".mov"
    if movie:
        if not ("prores" in v and "yuv422p10le(bt709," in v and abs(fr-fps)<.01):
            raise ValueError("MOV 需为映色导出的原帧率 Rec.709 ProRes 422 HQ。")
    elif not ("bt709/bt709/iec61966-2-1" in v and "h264" in v and abs(fps-30)<.01):
        raise ValueError("MP4 需为映色直接导出的 30 fps H.264，保留 sRGB 传递标记。")
    if any(tag in src for tag in ("yuv420p10","yuv422p10","yuv444p10","bt709/bt709/bt709","smpte432","rgb48")):
        raise ValueError("这份原片的色彩标记或位深超出便携检查范围。请使用普通 SDR 8 位样片。")
    ref_filter=f"scale={w}:{h}" if movie else f"fps=30,scale={w}:{h}"
    errs=[]
    change=[]
    block=max(1,min(12,5000000//(w*h)))
    print("正在核对原始色表并准备逐帧比较。",flush=True)
    cache=cache_table(table)
    with reader.frames(source,ref_filter,w,h) as a,reader.frames(
            result,reader.PRORES if movie else reader.BT709_MP4,w,h) as b:
        while True:
            x,y=a(block),b(block)
            if x.shape!=y.shape:
                raise ValueError(NO_FRAMES)
            if not len(x):
                break
            pred=from_cache(cache,x)
            errs.extend(np.abs(y.astype(np.int16)-pred).mean(axis=(1,2,3)).tolist())
            change.extend(np.abs(y.astype(np.int16)-x).mean(axis=(1,2,3)).tolist())
            if len(errs)//30>(len(errs)-len(x))//30:
                print("已逐帧检查",len(errs),"帧",flush=True)
    if not errs:
        raise ValueError("没有读到画面。")
    audio_in=audio_seconds(source) if has_audio else 0
    audio_out=audio_seconds(result) if kept else 0
    audio_ok=has_audio==kept and abs(audio_in-audio_out)<max(.1,2/fps)
    return dict(type="mov" if movie else "mp4",frames=len(errs),width=w,height=h,fps=fps,
                worst_frame=int(np.argmax(errs)),worst_second=float(np.argmax(errs))/fps,
                max_frame_mae=max(errs),frame_mae=errs,mae=float(np.mean(errs)),change=float(np.mean(change)),
                audio_in=audio_in,audio_out=audio_out,audio_ok=audio_ok,
                within_limit=max(errs)<=1.5 and audio_ok,
                threshold="max_frame_mae <= 1.5; audio stream preserved and duration drift < max(0.1 s, 2 frames)")


def run(source,table,result):
    for f in [source,table,result]:
        if not f.is_file():
            raise ValueError("找不到所选本机文件，请重选。")
    if source.samefile(result):
        raise ValueError("原片与成片是同一个文件，请分开选择。")
    with tempfile.TemporaryDirectory(prefix="yingse-lut-") as folder:
        lut,profile,digest=stage_table(table,Path(folder))
        a,b=source.suffix.lower(),result.suffix.lower()
        print("色表检查通过。", "sRGB" if profile=="srgb" else "Rec.709 Gamma 2.4",
              "  64³  SHA-256",digest[:12],flush=True)
        if a==b==".png":
            r=check_png(source,lut,result)
        elif a in {".mov",".mp4"} and b in {".mov",".mp4"}:
            r=check_video(source,lut,result)
        else:
            raise ValueError("请选择两张 PNG，或一段原始视频和一段 MOV 或 MP4 成片。")
    return dict(profile=profile,table_sha256=digest,**r)


def explain(r):
    print(f"共 {r['frames']} 帧，{r['width']} × {r['height']}。相对原片变化 {r['change']:.3f} 级。")
    print(f"成片与原片重新套表的平均差为 {r['mae']:.3f} 级。")
    if r["type"]=="png":
        print(f"单通道最大差 {r['max_channel']} 级。要求最多 1 级。")
    else:
        print(f"最差帧 {r['max_frame_mae']:.3f} 级，要求不超过 1.5 级。"
              f"位置约 {r['worst_second']:.3f} 秒，第 {r['worst_frame']} 帧，从 0 开始。")
        print(f"原音轨与输出音轨解码时长 {r['audio_in']:.3f} / {r['audio_out']:.3f} 秒。0 表示没有音轨。")
        if not r["audio_ok"]:
            print("音轨或时长不符，请检查是否有截断。")
    if r["within_limit"]:
        print("本次交片核对通过。")
    else:
        print("本次未达到要求。检查是否用错了原片、强度、手调、色表版本或传递标记。MP4 可改试 MOV。")
    if r["change"]<.5:
        print("注意，画面接近未处理原片，请确认这是否符合创作意图。")
    print("只验证按指定编码回放的文件一致性，不评价美感、音质、口型同步或第三方剪辑软件。")


def choose(root,key):
    if key=="photo":
        where=root/"03-成片与色表"/"07-海滩"
        return (root/"02-演示输入"/"07-海滩"/"原片"/"T13.png",where/"tone-srgb.cube",
                next(where.glob("*B03_0007_*.png")))
    if key=="movie":
        where=root/"08-剪辑时间线"/"04"
        return tuple(where/n for n in ["source.mp4","grade.cube","graded.mov"])
    paths=[]
    for name in ("未调的原片","映色导出的 CUBE","与这张表设置相同的映色成片"):
        value=input("把"+name+"拖入此窗口或粘贴路径，按回车\n").strip().strip('"')
        if not value:
            raise KeyboardInterrupt()
        paths.append(Path(value).resolve())
    return paths


def main():
    root=Path(__file__).resolve().parents[1]
    p=ArgumentParser()
    p.add_argument("files",type=Path,nargs="*")
    p.add_argument("--demo",choices=["photo","movie"])
    p.add_argument("--report",type=Path)
    p.add_argument("--root",type=Path,default=root)
    args=p.parse_args()
    root=args.root.resolve()
    reader.BINARY=root/"运行依赖/app/.deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    print("映色   /   本机交片核对\n需要原片、CUBE 和导出的成片。无需参考图，不上传文件。")
    if args.files:
        if len(args.files)!=3 or args.demo:
            raise ValueError("参数顺序为原片、CUBE、成片。")
        inputs=[f.resolve() for f in args.files]
    else:
        key=args.demo
        if key is None:
            sel=input("1  海滩照片    2  电影 8 秒    3  我自己的文件    回车退出\n").strip()
            if not sel:
                return 0
            key={"1":"photo","2":"movie","3":"user"}.get(sel)
            if not key:
                raise ValueError("请选 1、2 或 3。")
        inputs=choose(root,key)
    r=run(*inputs)
    explain(r)
    if args.report:
        with args.report.open("x",encoding="utf-8") as out:
            json.dump(r,out,ensure_ascii=False,indent=2)
    return 0 if r["within_limit"] else 1


if __name__=="__main__":
    try:
        result=main()
    except (KeyboardInterrupt,EOFError):
        print("已退出。")
        result=0
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError,StopIteration) as error:
        print("未能完成核对。",str(error)[:240])
        result=2
    sys.exit(result)
