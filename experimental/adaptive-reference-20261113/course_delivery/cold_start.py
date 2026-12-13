"""Smoke test the two CLI launchers after starting them into empty working directories."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256
import json

import numpy as np
from PIL import Image

from api_replay import png
from export_examples import Client,save


def run(root,previous):
    name="old" if previous else "app"
    state="spatial-consistent-video-colors" if previous else "spatial-course-final"
    work=root/"运行依赖"/name/"dev-data"/state
    assert not list((work/"projects").iterdir())
    app=Client(root,work/"session.json")
    health=app.api("/api/health")
    assert bool(health.get("course_final"))==(not previous)
    assert health["active_exports"]==0
    assert len(app.api("/",download=True))>1000
    g=root/"04-全部对照"/"原尺寸"
    rows=[]
    if previous:
        a,b=[app.api("/api/media",file=g/"T08"/(k+".png")) for k in ("original","reference")]
        analysis=app.api("/api/analyze",dict(target_id=a["id"],reference_id=b["id"],time_seconds=0.))
        x=png(app,analysis["mapping_id"],a["id"])
        with Image.open(g/"T08"/"tuned.png") as ref:
            assert np.array_equal(x,np.array(ref.convert("RGB")))
        rows.append(dict(scene="harbor",route="original 13",png=sha256(x.tobytes()).hexdigest()))
    else:
        for k,key,expected in [("beach","T13",None),("harbor","T08",None),("failure","U18",None),
                               ("person",None,1.),("movie",None,3.375)]:
            item=app.api("/api/course-example",dict(kind=k))
            a,b=[item[x]["id"] for x in ("target","reference")]
            for strategy in (["spatial","tone"] if key else ["spatial"]):
                mapping=app.api("/api/analyze",dict(target_id=a,reference_id=b,time_seconds=0.,
                                                      auto_frame=True,strategy=strategy))
                route=mapping["course"]["route"]
                assert mapping["fixed_cube_supported"]==(route in ("tone","aligned"))
                if key:
                    assert route==strategy
                    x=png(app,mapping["mapping_id"],a)
                    column="candidate" if strategy=="tone" else "tuned"
                    with Image.open(g/key/(column+".png")) as ref:
                        assert np.array_equal(x,np.array(ref.convert("RGB")))
                    rows.append(dict(scene=k,route=route,png=sha256(x.tobytes()).hexdigest()))
                else:
                    pts=mapping["course"]["location"]["pts"]
                    assert route=="aligned" and abs(pts-expected)<.00001
                    rows.append(dict(scene=k,route=route,pts=pts))
            print(k,flush=True)
    assert not list((work/"projects").iterdir())
    report=dict(edition=name,build=app.build,examples=rows)
    print(name,app.build[:12],len(rows),flush=True)
    return report


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--previous",action="store_true")
    options=p.parse_args()
    save(options.receipt,run(options.root.resolve(),options.previous))
