"""Decode one voluntary local JSON return, preserving ties, N/A and blanks."""
import csv
import sys
from collections import Counter
from pathlib import Path
import json


def read(f):
    return json.loads(f.read_text(encoding="utf-8-sig"))


def decode(keys, ballot):
    if ballot["version"]!="cross30-v1" or ballot["questions"]!=json.loads(
            Path(__file__).with_name("review.html").read_text(encoding="utf8")
            .split(", q=",1)[1].split(";",1)[0].replace("'", '"')):
        raise ValueError("Unexpected questionnaire")
    counts = Counter()
    rows = []
    for item in ballot["items"]:
        key = item["id"]
        a,b = [keys[key][item[x]] for x in ("a","b")]
        if "tuned" not in (a,b) or len(item["answers"])!=10:
            raise ValueError("Unknown pair")
        rival = b if a=="tuned" else a
        counts[key,rival]+=1
        answers = []
        for i,v in enumerate(item["answers"]):
            allowed = ("都有","都没有") if i in (7,8) else ("平局",)
            if v not in ("A","B","不适用",None)+allowed:
                raise ValueError("Unknown choice")
            answers.append({"A":a,"B":b,None:"未答"}.get(v,v))
        rows.append([key,rival,a,b,*answers])
    ids=set(k for k,m in counts)
    valid=[set(keys)]+[{k for k in keys if (int(k[1:])-1)%5==i} for i in range(5)]
    if not ids or ids not in valid or counts!=Counter(
            (k,m) for k in ids for m in keys[k].values() if m!="tuned"):
        raise ValueError("Incomplete or duplicated pairs")
    return rows


if __name__=="__main__":
    rows=decode(read(Path(sys.argv[1])),read(Path(sys.argv[2])))
    with Path(sys.argv[3]).open("x",encoding="utf-8-sig",newline="") as handle:
        w=csv.writer(handle)
        w.writerow(["场景","对手","左","右","风格","明暗","色彩","肤色","协调","细节","自然",
                    "有损坏","过弱","交付偏好"])
        w.writerows(rows)
