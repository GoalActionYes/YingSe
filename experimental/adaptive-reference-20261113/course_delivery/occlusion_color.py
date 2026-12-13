"""Secondary check on already exported clips. Never supplies an answer to inference."""
from argparse import ArgumentParser
from contextlib import ExitStack
import json
from pathlib import Path
import numpy as np
import verify_exports as video
from export_examples import save, digest


def audit(root, report, i):
    def path(label):
        p=root/report[label]["files"][i]
        assert digest(p)==report[label]["sha256"][i]
        return p
    mask=np.ones((360,640),dtype=bool)
    mask[:268,222:430]=False
    data=[]
    with ExitStack() as stack:
        r={item:stack.enter_context(video.frames(path(item),"scale=640:360" if item=="原片" else
            video.PRORES,640,360)) for item in ["原片","分区","曲线"]}
        for frame in range(75):
            values={key:read(1)[0][mask].astype(np.int16) for key,read in r.items()}
            source=values["原片"]
            answer=(source+[14,2,-13]).clip(0,255)
            values["答案"]=answer
            row={}
            for k,b in values.items():
                delta=b-source
                row[k]=dict(mae=float(abs(b-answer).mean()),red_minus_blue_change=float(
                    np.mean(delta[:,0]-delta[:,2])))
            data.append(row)
    result={}
    for k in data[0]:
        result[k]={s:float(np.mean([x[k][s] for x in data])) for s in data[0][k]}
    return dict(means=result,frames=data)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("ffmpeg",type=Path)
    args=parser.parse_args()
    video.BINARY=args.ffmpeg.resolve()
    evidence=args.root/"05-实验与核验"
    report=json.loads((evidence/"遮挡核验.json").read_text(encoding="utf-8"))
    out={label:audit(args.root,report,i) for i,label in enumerate(["运动基准","有遮挡"])}
    save(evidence/"补充暖调核验.json",out)
    for label,result in out.items():
        print(label,result["means"])
