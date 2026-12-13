"""Prepare a local, voluntary, method-masked review. Never generates a vote."""
from argparse import ArgumentParser
import hashlib
from itertools import chain
import json
from pathlib import Path
from secrets import token_hex, SystemRandom
from panels import read, digest, retain, METHODS


def media_index(root):
    gallery = root/"04-全部对照"
    aid = root/"05-实验与核验"
    source = {v["id"]:v for v in read(aid/"逐图证据.json")}
    output = root/"06-联合试用"/"匿名看图"
    output.mkdir(exist_ok=True, parents=True)
    key_path = aid/"评审对应表.json"
    if key_path.exists():
        identity = read(key_path)
    else:
        identity = {"set":token_hex(10),"tokens":{}}
    random=SystemRandom()
    groups={}
    image_names={}
    tokens = identity["tokens"]

    def batch(name, label, entries):
        pairs=[]
        for code,a,b in entries:
            scene=source[code]
            names={}
            for method in ("original","reference",a,b):
                image=gallery/scene["files"][method]
                sha=scene["sha"][method]
                k=(code,method)
                if k not in image_names:
                    fname=tokens.setdefault(code,{}).setdefault(method,token_hex(12))+".png"
                    assert len(fname)==28 and fname[:-4].isalnum() and image.is_file()
                    assert retain(image,output/"images"/fname)==sha
                    image_names[k]=fname[:-4]
                names[method]=image_names[k]
            # Use independently opaque record IDs and randomized slot tokens.
            key=hashlib.sha256((identity["set"]+"|"+name+"|"+code).encode()).hexdigest()[:16]
            if key not in identity.setdefault("items",{}):
                identity["items"][key]=dict(id=code, group=scene["group"], set=name,
                    first=a, second=b, slots=random.sample([names[a],names[b]],2))
            saved=identity["items"][key]
            assert set(saved["slots"])=={names[a],names[b]} and saved["first"]==a and saved["second"]==b
            pairs.append(dict(key=key, original=names["original"], ref=names["reference"], slots=saved["slots"]))
        groups[name]=dict(label=label,items=pairs)

    active=[i for i in source if source[i]["group"]=="剪映实测"]
    movie=[i for i in source if source[i]["group"]=="电影参考"]
    face=[i for i in source if source[i]["group"]=="人物与墙面"]
    hold=[i for i in source if source[i]["group"]=="独立原片"]
    assert list(map(len,(active,movie,face,hold)))==[15,10,10,24]
    def versus(ids,a="candidate",b="tuned"):
        return [(i,a,b) for i in ids]

    batch("S","体验卷 · 6 对 · 约 4 分钟",list(chain(
        versus(["T13","T03","T05"],b="jianying"),versus(["T18","T27","U18"]))))
    batch("A","A 卷 · 实拍 15 对",versus(active,b="jianying"))
    batch("B","B 卷 · 电影参考 10 对",versus(movie))
    batch("C","C 卷 · 新场景 24 对",versus(hold))
    batch("D","D 卷 · 实拍 15 对",versus(active))
    batch("E","E 卷 · 人像 10 对",versus(face))
    batch("F","F 卷 · 实拍 15 对",versus(active,b="author"))
    batch("G","G 卷 · 实拍 15 对",versus(active,b="palette"))
    batch("H","H 卷 · 实拍 15 对",versus(active,a="tuned",b="jianying"))
    batch("J","J 卷 · 实拍 15 对",versus(active,a="tuned",b="author"))

    def js(path,name,value):
        path.write_text("window."+name+"="+json.dumps(value,separators=(",",":"),ensure_ascii=False)+";\n",
                        encoding="utf-8")
    identity["methods"]={k:METHODS[k] for k in ("candidate","tuned","jianying","author","palette")}
    assert len(identity["items"])==sum(len(g["items"]) for g in groups.values())
    identity["groups"]={k:[x["key"] for x in g["items"]] for k,g in groups.items()}
    key_path.write_text(json.dumps(identity,ensure_ascii=False,indent=2),encoding="utf-8")
    js(aid/"评审对应表.js","KEYS",identity)
    js(output/"pack.js","PACK",dict(set=identity["set"],groups=groups))
    for f,dest in [("blind.html",output/"开始看图.html"),("questions.js",output/"questions.js"),
                   ("tally.html",output.parent/"整理答卷.html"),("trial.html",output.parent/"剪辑试用.html")]:
        p=Path(__file__).parent/"views"/f
        if p.exists():
            dest.write_bytes(p.read_bytes())
    print("Masked images",len(image_names),"pairs",len(identity["items"]),"No responses created")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("work",type=Path)
    media_index(parser.parse_args().work)
