"""Lay out already exported video, original and reference at matched times for projection."""
import argparse
from pathlib import Path
import subprocess

from verify_exports import PRORES

WHITE="0xf2f5f7"
MINT="0x84ebd0"
GREY="0xb5c0c5"


def text(x,y,caption,size=30,color=WHITE,bold=False):
    face="msyhbd.ttc" if bold else "msyh.ttc"
    assert not set(":'%[];").intersection(caption)
    return f"drawtext=fontfile={face}:text='{caption}':fontcolor={color}:fontsize={size}:x={x}:y={y}"


def produce(root, ffmpeg, idx):
    settings={
        1:("04-电影片段", "映色_01_电影调色前后_8秒.mp4",24,8),
        2:("02-人像找帧", "映色_02_人物调色前后_3秒.mp4",25,3),
        3:("06-原比例切镜", "映色_03_两条路线与切镜_8秒.mp4",24,8),
    }
    folder,name,rate,length=settings[idx]
    inputs=root/"02-演示输入"/folder
    exports=root/"03-成片与色表"/folder
    destination=exports.parent/name
    src=next((inputs/"原片").glob("*.mp4"))
    ref=next((inputs/"参考").glob("*.png"))
    grade=exports/("剪辑成片.mov" if idx!=3 else "分区-手标切镜.mov")
    files=[src,grade,ref]
    if idx==3:files.append(exports/"参考曲线-剪辑.mov")
    filters=[f"color=0x11181c:size=1920x1080:rate={rate}:duration={length},format=yuv420p[base]"]
    captions=[]
    last="base"
    def tile(label, x, y, w, h, crop=None):
        nonlocal last
        i=len(filters)
        before=(f"crop={crop}," if crop else "")
        filters.append(f"[{label}]{before}scale={w}:{h}:flags=lanczos:in_range=full:out_range=tv:out_color_matrix=bt709,"
                       f"format=yuv420p,setsar=1[p{i}]")
        filters.append(f"[{last}][p{i}]overlay=x={x}:y={y}:shortest=1[o{i}]")
        last="o"+str(i)
    # Decode both sources to the display RGB8 convention used by the independent audit.
    splitting=",split=2[upper1][close1]" if idx!=3 else "[upper1]"
    splitting2=",split=2[upper2][close2]" if idx!=3 else "[upper2]"
    filters.extend(["[0:v]format=rgb24"+splitting,"[1:v]"+PRORES+splitting2,"[2:v]format=rgb24[reference]"])
    if idx==3:filters.append("[3:v]"+PRORES+"[tone]")
    top=100
    wide=916
    height=516 if idx==2 else 382
    tile("upper1",32,top,wide,height)
    tile("upper2",972,top,wide,height)
    captions.extend([text(32,34,"原片",37,WHITE,True),
                     text(972,34,"映色   /   "+("13 号分区" if idx==3 else "同帧还原"),37,MINT,True),
                     text(1722,46,f"0{idx}   /   {rate} fps",24,GREY)])
    if idx==3:
        tile("reference",202,588,570,380)
        tile("tone",972,588,wide,382)
        captions.extend([text(32,523,"异场景参考   /   海岛晚霞",31,WHITE,True),
                         text(972,523,"映色   /   参考曲线",31,MINT,True),
                         text(32,1009,"同一张参考。观察切镜前后人物和背景的色调如何变化。没有指定答案。",25,GREY)])
    else:
        bottom=690 if idx==2 else 610
        size=600
        crop="352:196:160:0" if idx==2 else "640:382:324:0"
        close_h=334 if idx==2 else 358
        ref_h=338 if idx==2 else 250
        tile("reference",32,bottom,size,ref_h)
        tile("close1",660,bottom,size,close_h,crop)
        tile("close2",1288,bottom,size,close_h,crop)
        captions.extend([text(32,bottom-54,"参考图   /   "+("1.000 秒" if idx==2 else "3.375 秒"),28,WHITE,True),
                         text(660,bottom-54,"原片局部",28,WHITE,True),
                         text(1288,bottom-54,"成片同一位置",28,MINT,True)])
        if idx==1:
            captions.extend([text(32,916,"自动找帧   /   192 帧中定位第 81 帧",25,GREY),
                             text(32,957,"帧号从 0 开始。固定暖调，强度 100。",23,GREY)])
        else:
            captions.append(text(32,1040,"MediaPipe 运动人像，合成背景与测试音轨   /   已知调色参考",19,GREY))
    if idx!=2:
        captions.append(text(1210,1018,"Tears of Steel  ·  Blender Foundation  ·  CC BY 3.0",23,GREY))
    filters.append(f"[{last}]"+",".join(captions)+"[screen]")
    args=[str(ffmpeg),"-v","error","-nostdin","-n","-filter_complex_threads","3"]
    for file in files:
        if file==ref:args+=["-loop","1","-framerate",str(rate)]
        args+=["-i",str(file)]
    args+=["-filter_complex",";".join(filters),"-map","[screen]","-map","0:a:0",
           "-t",str(length),"-c:v","libx264","-preset","fast","-crf","14","-threads","6",
           "-color_primaries","bt709","-colorspace","bt709","-color_trc","iec61966-2-1",
           "-color_range","tv","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k",
           "-movflags","+faststart+write_colr", str(destination)]
    if not destination.exists():
        subprocess.run(args,check=True,cwd="C:/Windows/Fonts",timeout=200)
    subprocess.run([str(ffmpeg),"-v","error","-nostdin","-xerror","-i",str(destination),
                    "-map","0:v:0","-map","0:a:0","-f","null","-"],check=True,timeout=90)
    print(destination.name,destination.stat().st_size)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("ffmpeg",type=Path)
    parser.add_argument("indices",type=int,nargs="*",default=[1,2,3])
    options=parser.parse_args()
    for i in options.indices:
        produce(options.root.resolve(),options.ffmpeg.resolve(),i)
