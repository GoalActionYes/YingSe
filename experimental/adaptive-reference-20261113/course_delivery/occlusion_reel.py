"""Place the paired, exported occlusion checks together. 0.5x silent diagnostic."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

from make_reels import text, WHITE, MINT, GREY
from panels import retain
from occlusion import PAIR
from verify_exports import PRORES


def run(target,stage,ffmpeg):
    check=stage/"05-实验与核验"
    data=json.loads((check/"遮挡核验.json").read_text("utf-8"))
    audit=target/"05-实验与核验"
    retain(check/"遮挡核验.json",audit/"遮挡核验.json")
    retain(check/"实际导出.json",audit/"遮挡实测导出.json")
    retain(Path(__file__).with_name("occlusion_protocol.md"),audit/"遮挡测试方法.md")
    for part in ["02-演示输入","03-成片与色表"]:
        for name in PAIR:
            for src in (stage/part/name).rglob("*"):
                if src.is_file():
                    retain(src,target/src.relative_to(stage))
    out=target/"03-成片与色表"/"映色_04_遮挡对背景的影响_半速6秒.mp4"
    filters=["color=0x10181d:size=1920x1080:rate=25:duration=6,format=yuv420p[bg]"]
    labels=[text(34,26,"人物被挡住，窗户会跟着变色吗？",39,WHITE,True),
            text(1090,40,"对照左侧窗框内的背景   /   同一暖调参考   /   半速无声",25,GREY)]
    args=[str(ffmpeg),"-v","error","-xerror","-nostdin","-n","-filter_complex_threads","3"]
    last="bg"
    for c,key in enumerate(("原片","分区","曲线")):
        x=34+c*626
        title=["原片","13 号分区","参考曲线"][c]
        for r,clip in enumerate(data[key]["files"]):
            idx=2*c+r
            args+=["-i",str(target/clip)]
            method="format=rgb24" if c==0 else PRORES
            y=133+412*r
            subtitle=["无遮挡","加入遮挡"][r]
            labels.append(text(x,y-43,title+"    /    "+subtitle,29,MINT if c==2 else WHITE,True))
            filters.extend([
                f"[{idx}:v]{method},setpts=2*(PTS-STARTPTS),tpad=stop_mode=clone:stop_duration=0.05,"
                "fps=25,drawbox=x=56:y=82:w=128:h=86:color=0x90eed8:t=2,"
                "scale=600:338:flags=lanczos:in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,"
                f"setsar=1[t{idx}]",
                f"[{last}][t{idx}]overlay=x={x}:y={y}:eof_action=repeat[b{idx}]"])
            last="b"+str(idx)
        results=data[key]
        score=results["window_mean"]
        labels.append(text(x,911,f"遮挡期间框内平均差    {score:.2f} 级",28,MINT if c==2 else WHITE,True))
        if c:
            delay=results["elapsed_after_clear"]
            recovery="移开遮挡后当帧恢复" if delay==0 else (
                f"移开遮挡后 {delay:.2f} 秒恢复" if delay else "结束时仍未恢复")
            labels.append(text(x,963,recovery,25,GREY))
        else:
            labels.append(text(x,963,"上下两次输入的框内像素完全一致",24,GREY))
    labels.extend([text(34,1030,"MediaPipe 运动人物与合成背景    /    第 20 至 39 帧添加遮挡    /    仅作诊断",20,GREY),
                   text(983,1030,"按原速计时。恢复指整帧差异持续不超过 1 级。数值来自原始导出，不从此片测量。",19,GREY)])
    filters.append(f"[{last}]"+",".join(labels)+"[screen]")
    args+=["-filter_complex",";".join(filters),"-map","[screen]","-an","-frames:v","150","-c:v","libx264",
          "-preset","fast","-crf","14","-threads","6","-color_primaries","bt709","-colorspace","bt709",
          "-color_trc","iec61966-2-1","-color_range","tv","-pix_fmt","yuv420p","-movflags","+faststart",str(out)]
    if not out.exists():
        subprocess.run(args,check=True,cwd="C:/Windows/Fonts",timeout=120)
    subprocess.run([str(ffmpeg),"-v","error","-nostdin","-xerror","-i",str(out),"-f","null","-"],check=True)
    print(out.name,out.stat().st_size)


if __name__=="__main__":
    parser=ArgumentParser()
    for name in ("root","stage","ffmpeg"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    run(args.root.resolve(),args.stage.resolve(),args.ffmpeg.resolve())
