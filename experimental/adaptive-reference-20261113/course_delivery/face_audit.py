"""Recompute five pre-registered cheek checks from the packaged PNGs. No inference here."""
import argparse
from pathlib import Path
import json

import numpy as np
from PIL import Image, ImageDraw
from panels import font, ACCENT, PAPER, MUTED, read, digest


NAME = "换墙人像_FiveK_肤色对照_B02_0068_灰墙与绿墙_V1.png"
BOXES = [(183,175,202,189), (193,219,211,234), (219,208,239,226), (329,186,344,202), (332,224,354,242)]


def rgb(path,rect):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB").crop(rect),dtype=np.float64)


def evaluate(original, answer, gray, green):
    def red_blue(p):
        return float((p[:,:,0]-p[:,:,2]).mean())
    warmth = [red_blue(x-original) for x in (gray,green)]
    goal = red_blue(answer-original)
    bias = [float((x-answer).mean((0,1))@np.array([-.5,1.,-.5])) for x in (gray,green)]
    distance = float(np.abs(gray-green).mean())
    ok = (distance<=5 and max(map(abs,bias))<=5 and all(.75*goal<=v<=1.25*goal for v in warmth))
    return dict(expected=goal, gray_green_mae=distance, warmth=warmth, green_error=bias, passed=ok)


def audit(work):
    output=work/"05-实验与核验"
    entries={x["id"]:x for x in read(output/"逐图证据.json")}
    def filename(k,method):
        item=entries[k]
        p=work/"04-全部对照"/item["files"][method]
        assert digest(p)==item["sha"][method]
        return p
    def crop(k,method):
        return rgb(filename(k,method),box)
    paper=Image.new("RGB",(2760,2040),"#12171a")
    d=ImageDraw.Draw(paper)
    def label(x,y,text,size=29,color=PAPER,bold=False,anchor="lm"):
        d.text((x,y),text,font=font(size,bold),anchor=anchor,fill=color)
    label(55,63,"映色    /    人物与背景   ·   T26 – T35",32,ACCENT,True)
    label(55,139,"只换参考图的墙色，脸还会跟着变吗？",57,PAPER,True)
    label(55,221,"参考里的人物和暖调相同。每次只输入一张参考和一张原片。",34)
    label(55,285,"同一行取同一处脸颊，比较两张输出。数字越小，墙色对脸的影响越小。",30,MUTED)
    label(55,339,"五位被测人物共用一对合成背景参考。此实验只测背景干扰和已知暖调。",30,MUTED)
    for j,k in enumerate(("T26","T31")):
        with Image.open(filename(k,"reference")) as img:
            paper.paste(img.resize((420,280),Image.Resampling.LANCZOS),(1790+458*j,39))
        label(2000+458*j,355,("参考 A    灰墙","参考 B    绿墙")[j],31,PAPER,True,"mm")
    d.line((55,396,2704,396),fill="#405058",width=2)
    headers=["原片局部","核验图","13 号  ·  A","13 号  ·  B","参考曲线  ·  A","参考曲线  ·  B"]
    for j,title in enumerate(headers):
        label(381+316*j,447,title,31,[PAPER,"#f1ca90",PAPER,PAPER,ACCENT,ACCENT][j],True,"mm")
    label(2154,447,"换墙后脸颊变化",30,PAPER,True)
    label(2450,447,"暖调变化 / 期望",30,PAPER,True)
    pairs=[]
    for i,box in enumerate(BOXES):
        a,b=f"T{26+i}",f"T{31+i}"
        assert entries[a]["sha"]["original"]==entries[b]["sha"]["original"]
        assert entries[a]["sha"]["answer"]==entries[b]["sha"]["answer"]
        assert entries[a]["sha"]["reference"]==entries["T26"]["sha"]["reference"]
        assert entries[b]["sha"]["reference"]==entries["T31"]["sha"]["reference"]
        y=491+276*i
        label(52,y+85,a,36,PAPER,True)
        label(52,y+149,b,36,MUTED)
        x0,y0,x1,y1=box
        cx,cy=(x0+x1)//2,(y0+y1)//2
        roi=(cx-75,cy-62,cx+75,cy+62)
        methods=[(a,"original"),(a,"answer"),(a,"tuned"),(b,"tuned"),(a,"candidate"),(b,"candidate")]
        for j,(k,m) in enumerate(methods):
            x=231+316*j
            with Image.open(filename(k,m)) as img:
                paper.paste(img.crop(roi).resize((300,248),Image.Resampling.NEAREST),(x,y))
            if not j:
                d.rectangle((x+2*(x0-roi[0])-2,y+2*(y0-roi[1])-2,
                             x+2*(x1-roi[0])+1,y+2*(y1-roi[1])+1),outline=ACCENT,width=2)
        row=dict(a=a,b=b,box=box,source=entries[a]["target"])
        for j,m in enumerate(("tuned","candidate")):
            values=evaluate(crop(a,"original"),crop(a,"answer"),crop(a,m),crop(b,m))
            row[m]=values
            delta=values["gray_green_mae"]
            tone=sum(values["warmth"])/2
            ink=ACCENT if j else PAPER
            label(2154,y+77+j*86,["13 号","曲线"][j],30,ink)
            label(2422,y+77+j*86,f"{delta:.2f}",38,ink,True,"rm")
            label(2702,y+77+j*86,f"{tone:.1f}  /  {values['expected']:.1f}",36,ink,False,"rm")
        pairs.append(row)
    d.line((55,1880,2704,1880),fill="#405058",width=2)
    label(55,1921,"暖调取两次脸颊红蓝差变化的均值。逐项判定时，灰墙、绿墙都须保留期望的 75% 至 125%，绿偏和换墙差均不超过 5 级。",28,MUTED)
    label(55,1980,"框线仅标出测量位置。没有给软件提供脸部标注。这组结果不能推算真实换灯、遮挡或其他肤色下的表现。",28,MUTED)
    dest=work/"04-全部对照"/NAME
    paper.save(dest)
    result=dict(conditions=pairs,show_only="2x nearest crop, no retouch; coordinates left top right-exclusive bottom-exclusive",
                source_pair=[entries[k]["sha"]["reference"] for k in ("T26","T31")],chart_sha256=digest(dest))
    for m in ("tuned","candidate"):
        result[m]=dict(mean_delta=np.mean([p[m]["gray_green_mae"] for p in pairs]),
                       passed=sum(p[m]["passed"] for p in pairs))
        print(m,result[m])
    (output/"换墙脸颊复核.json").write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    audit(parser.parse_args().folder)
