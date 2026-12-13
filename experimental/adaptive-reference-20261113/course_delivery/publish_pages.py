"""Publish the local offline pages without touching any user media or ballots."""
from pathlib import Path
import argparse
import os

PAGES={
    "home.html": "00-从这里开始.html",
    "guide.html": "01-使用与答辩/使用说明.html",
    "talk.html": "01-使用与答辩/答辩讲解.html",
    "refs.html": "01-使用与答辩/资料来源.html",
    "proof.html": "05-实验与核验/验收结论.html",
    "film.html": "03-成片与色表/成片与色表.html",
    "recovery.html": "07-回退与环境/环境与回退.html",
    "joint.html": "06-联合试用/先读我.html",
    "gallery.html": "04-全部对照/逐图对照.html",
    "reader.css": "01-使用与答辩/reader.css",
    "editor.html": "08-剪辑时间线/剪辑回读.html",
    "blind.html": "06-联合试用/匿名看图/开始看图.html",
    "questions.js": "06-联合试用/匿名看图/questions.js",
    "tally.html": "06-联合试用/整理答卷.html",
    "trial.html": "06-联合试用/剪辑试用.html"
}


def publish(root):
    source=Path(__file__).resolve().parent/"views"
    if not all((source/r).is_file() for r in PAGES):
        raise FileNotFoundError("Missing page source")
    for rel,target in PAGES.items():
        out=root/target
        out.parent.mkdir(exist_ok=True,parents=True)
        if not out.resolve().is_relative_to(root):
            raise ValueError("External destination")
        data=(source/rel).read_bytes()
        if out.is_file() and out.read_bytes()==data:
            continue
        temp=out.with_suffix(out.suffix+".new")
        with temp.open("xb") as stream:
            stream.write(data)
        os.replace(temp,out)
    print("Ready",len(PAGES))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    publish(p.parse_args().root.resolve())
