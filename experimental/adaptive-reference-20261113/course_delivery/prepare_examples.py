"""Recreate seven pairs before running the teaching copy. Never reads a target answer."""
from argparse import ArgumentParser
from pathlib import Path
import json
import subprocess
import numpy as np
from PIL import Image

from panels import digest,retain
from export_examples import save


def run(root,gallery,portrait,tears,binary):
    dest=root/"02-演示输入"
    for scene,key,refname in [("01-码头帆船","T08","R03.png"),("03-原色反例","U18","U18.png"),
                              ("07-海滩","T13","R05.png")]:
        g=gallery/"原尺寸"/key
        retain(g/"original.png",dest/scene/"原片"/(key+".png"))
        retain(g/"reference.png",dest/scene/"参考"/refname)
    for sub,name in [("原片","target.mp4"),("参考","reference.png")]:
        retain(portrait/name,dest/"02-人像找帧"/sub/name)

    def clip(scene,name,pts,filters):
        p=dest/scene/"原片"/name
        p.parent.mkdir(parents=True,exist_ok=True)
        if not p.is_file():
            subprocess.run([binary,"-v","error","-hide_banner","-nostdin","-n","-ss",pts,"-i",tears,
                "-t","8","-map","0:v:0","-map","0:a:0","-vf",filters,"-c:v","libx264","-crf","13",
                "-pix_fmt","yuv420p","-ar","48000","-c:a","aac","-b:a","160k","-movflags","+faststart",
                "-metadata","comment=Excerpt, Tears of Steel - Blender Foundation (CC BY 3.0).",p],check=True)
        return p

    film=clip("04-电影片段","scene.mp4","25.5","fps=24")
    for scene,name,filt in [("05-跨镜头切换","shot-change.mp4","fps=24,scale=768:320"),
                            ("06-原比例切镜","scene-cuts.mp4","fps=24")]:
        clip(scene,name,"37.5",filt)
        retain(gallery/"原尺寸/T08/reference.png",dest/scene/"参考/R03.png")
    # A deliberately known rendering of one matching frame, not another model input.
    matrix=np.array([[.91,.035,-.01],[.016,.935,0],[-.14,.055,.90]],np.float64)
    bias=[16,1,2]
    ref=dest/"04-电影片段/参考/reference.png"
    ref.parent.mkdir(parents=True,exist_ok=True)
    image=subprocess.check_output([binary,"-v","error","-nostdin","-ss","3.375","-i",film,"-map",
                    "0:v:0","-an","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
    x=np.frombuffer(image,np.uint8).reshape(534,1280,3)
    y=np.rint((x@matrix.T+bias).clip(0,255)).astype(np.uint8)
    if not ref.is_file():
        Image.fromarray(y).save(ref)
    with Image.open(ref) as expected:
        assert np.array_equal(np.asarray(expected),y)
    save(root/"05-实验与核验"/"电影参考构造.json",dict(matrix=matrix.tolist(),bias=bias,clip=digest(film),
         reference=digest(ref),pts=3.375,duration=8,start=25.5,grade_held_out=True))
    print("Seven single-reference pairs.",flush=True)


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("root","gallery","portrait","tears","binary"):
        p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
