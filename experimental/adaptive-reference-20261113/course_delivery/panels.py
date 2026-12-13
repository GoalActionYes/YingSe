"""Publish all comparisons as local 4x2 boards with immutable evidence links."""
import argparse
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import shutil

from PIL import Image, ImageDraw, ImageFont, ImageOps


METHODS = {"original":"原片", "reference":"参考图", "answer":"核验图", "jianying":"剪映实际成片",
           "palette":"八预设混合", "author":"Hist2Style 原模型", "app8":"首次微调 App8",
           "tuned":"映色 13 号分区", "candidate":"映色参考曲线"}
STYLES = {"TealOrange":"青橙", "CrispWinter":"冬日冷调", "LateSunset":"紫色晚霞",
          "BleachBypass2":"低饱和", "Kodak Kodachrome 25":"胶片 25", "untouched":"无编辑",
          "chill":"冷调", "sun":"日光", "soft":"柔和", "rich":"浓郁", "cinema":"电影色调", "cyan":"青调"}
ACCENT = "#87e7d1"
PAPER = "#eef3f2"
MUTED = "#adb8bd"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def retain(source, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    signature = digest(source)
    if dest.exists():
        if digest(dest) != signature:
            raise FileExistsError(dest)
    else:
        shutil.copyfile(source, dest)
    return signature


@lru_cache(maxsize=None)
def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/msyh"+("bd" if bold else "")+".ttc",size)


def label(row, compared):
    if compared not in row:
        return "无成绩"
    a,b = row["candidate"]["mae"],row[compared]["mae"]
    if abs(a-b) <= .1: return "平局"
    if a < b: return "误差更低"
    if a-b>5 and a-b>b*.25: return "严重退步"
    return "误差更高"


def collect(old, exp):
    scored = {r["id"]:r for r in read(exp/"develop-b2/measured.json")["rows"]}
    new_scores = {r["id"]:r for r in read(exp/"reserved-scores.json")["rows"]}
    for c in read(old/"inputs.json"):
        k = c["id"]
        n = int(k[1:])
        s = scored.get(k,{})
        files = dict(original=old/"A"/(k+".png"),reference=old/"C"/(c["ref"]+".png"),
                     candidate=exp/"develop-b2"/(k+".png"))
        files.update({m:old/"m1"/k/(m+".png") for m in ("palette","author","app8","tuned")})
        if s:files["answer"] = old/"D"/(k+".png")
        if "jianying" in s:
            files["jianying"] = old/"first"/(k+".png")
        assert (n<=15)==("jianying" in s)
        assert digest(files["original"]) == c["A"] and digest(files["reference"]) == c["C"]
        group = "剪映实测" if n<=15 else "电影参考" if n<=25 else "人物与墙面"
        info = dict(id=k,title=c["name"],style=c["kind"],target=c["target"],ref=c["ref"],
                    source="Kodak" if n<=15 else "FiveK", cohort="开发",group=group)
        yield info, files, s
    base=exp/"reserved"
    for c in read(base/"design.json")["rows"]:
        k=c["id"]
        s={m:v for m,v in new_scores[k].items() if m in METHODS and isinstance(v,dict)}
        files = dict(original=base/"A"/(k+".png"),reference=base/"C"/(k+".png"),answer=base/"D"/(k+".png"))
        files.update({m:base/"outputs"/k/(m+".png") for m in ("palette","author","app8","tuned","candidate")})
        assert digest(files["original"])==c["A"] and digest(files["reference"])==c["C"]
        assert digest(files["answer"])==new_scores[k]["answer"]
        for m,signature in new_scores[k]["hashes"].items():assert digest(files[m])==signature
        mode = c["style"]
        style = STYLES.get(mode,"色偏 "+mode[-1])
        if mode.startswith("bias"):
            style += " · "+{"gray":"灰墙","green":"绿墙","scene":"原场景"}[c["kind"]]
        info=dict(id=k,title="自然图 "+str(c["target"]["source"]),style=style,target=str(c["target"]["source"]),
                  ref=str(c["donor"]["source"]),source="BSDS300",cohort="保留",group="附加背景" if k[-1].isalpha() else "独立原片")
        yield info, files, s


def make_board(path, info, files, scores):
    board = Image.new("RGB", (3228, 1450), "#12171a")
    d = ImageDraw.Draw(board)
    def put(x,y,value,size=28,ink=PAPER,bold=False,anchor="lm"):
        d.text((x,y),value,font=font(size,bold),fill=ink,anchor=anchor)
    put(54,56,"映色   /   参考调色实测",29,ACCENT,True)
    put(54,119,info["id"]+"　"+info["title"]+"   ·   "+info["style"],48,PAPER,True)
    put(3174,59,info["source"]+"    /    "+info["cohort"]+"组    /    "+info["group"],28,MUTED,False,"rm")
    if scores:
        text="数字是每通道平均绝对误差，越低越接近核验图"
    else:
        text="电影参考没有指定答案，仅供观察，不打分"
    put(3174,117,text,30,PAPER,False,"rm")
    order = ["original","reference","answer","jianying","palette","author","tuned","candidate"]
    for i,m in enumerate(order):
        x = 54 + (i%4)*784
        y = 178 + (i//4)*594
        ink = ACCENT if m=="candidate" else "#f1ca90" if m=="answer" else PAPER
        put(x,y+21,METHODS[m],31,ink,True)
        if m in scores:
            put(x+768,y+21,f"{scores[m]['mae']:.2f}",33,ink,True,"rm")
        elif m=="reference":
            put(x+768,y+22,"只提供风格",24,MUTED,False,"rm")
        elif m=="answer" and m in files:
            put(x+768,y+22,"仅用于核验",24,MUTED,False,"rm")
        top=y+57
        d.rectangle((x,top,x+767,top+511),fill="#20272a")
        if m in files:
            with Image.open(files[m]) as inp:
                tile=ImageOps.contain(inp.convert("RGB"), (768,512), Image.Resampling.LANCZOS)
                board.paste(tile,(x+(768-tile.width)//2,top+(512-tile.height)//2))
        else:
            msg="没有可核验的调色成片" if m=="jianying" else "没有独立核验图"
            put(x+384,top+252,msg,34,MUTED,True,"mm")
    d.line((54,1373,3174,1373),fill="#425057",width=2)
    if "jianying" in scores:
        detail="剪映取自 100 档实际视频导出。各方法使用相同原片和参考。"
    elif info["group"]=="电影参考":
        detail="电影画面提供色彩参考。缺少这组剪映实测，空位不计胜负。"
    elif info["group"]=="人物与墙面":
        detail="同一人物搭配灰墙和绿墙两种参考，五对共用同一组色偏。"
    else:
        detail="算法冻结后评估。背景变体单列，每张独立原片只计一次。"
    put(54,1410,detail,26,MUTED)
    put(3174,1410,"逐张还原误差不代表审美偏好    /    仅供非商业课程研究",25,MUTED,False,"rm")
    board.save(path, compress_level=3)


def run(work,old,exp):
    out = work/"04-全部对照"
    folder = out/"高清拼版"
    folder.mkdir(exist_ok=True,parents=True)
    parity = {(r["id"],r["strategy"]):r for r in read(exp/"product-parity.json")}
    data = []
    flat = []
    for i,(info,files,scores) in enumerate(collect(old,exp),1):
        k=info["id"]
        tile=folder/f"{info['title']}_{info['source']}_多方法对照_B02_{i:04d}_{k}参考调色_V1.png"
        info.update(board=tile.relative_to(out).as_posix(), files={},sha={},scores={},
                    jianying=label(scores,"jianying"),spatial=label(scores,"tuned"))
        for name,src in files.items():
            dest=out/"原尺寸"/k/(name+".png")
            info["sha"][name]=retain(src,dest)
            info["files"][name]=dest.relative_to(out).as_posix()
            if name in scores:
                info["scores"][name]=scores[name]
            if name in ("tuned","candidate"):
                with Image.open(src) as im:
                    actual = hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()
                assert parity[k,"tone" if name=="candidate" else "spatial"]["rgb_sha256"]==actual
            if name not in ("reference","answer"):
                m=scores.get(name,{})
                flat.append([k,info["cohort"],info["group"],info["target"],info["style"],info["ref"],METHODS[name],
                             *[m.get(field,"") for field in ("mae","de00","y_bias","grad_error","end_pct","rb_shift")],
                             info["sha"][name]])
        if not tile.exists():
            make_board(tile,info,files,scores)
        info["board_sha256"] = digest(tile)
        data.append(info)
        print(k,info["jianying"],info["spatial"], flush=True)
    assert len(data)==67 and sum("jianying" in r["files"] for r in data)==15
    assert sum("answer" in r["files"] for r in data)==57
    text=json.dumps(data,ensure_ascii=False,separators=(",",":"))
    (out/"panels.js").write_text("window.PANELS="+text+";\n",encoding="utf-8")
    (work/"05-实验与核验"/"逐图证据.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    with (work/"05-实验与核验"/"逐图数值.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["编号","样本","组别","原片来源","调色","参考来源","方法","RGB8绝对误差","ΔE00",
                         "有符号亮度偏移","梯度误差","端点比例百分数","红蓝偏移","PNG SHA-256"])
        writer.writerows(flat)
    for license in (old/"licenses").glob("*.txt"):
        retain(license,work/"07-回退与环境"/"素材说明"/license.name)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for key in ("work","old","exp"):parser.add_argument(key,type=Path)
    args=parser.parse_args()
    run(args.work,args.old,args.exp)
