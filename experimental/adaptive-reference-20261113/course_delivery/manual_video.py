"""One non-default 73% grading preset. Preserve every failed delivery and wall-clock measurement."""
from argparse import ArgumentParser
from pathlib import Path
import shutil
import subprocess
import json

from export_examples import Client, digest, save


def copyfile(source,target):
    target.parent.mkdir(exist_ok=True,parents=True)
    if not target.exists():
        shutil.copyfile(source,target)
    if digest(target)!=digest(source):
        raise ValueError("Inputs changed. Use a fresh test folder.")


def export(where,q):
    src=where/"02-演示输入"
    app=Client(q,where/'运行依赖/app/dev-data/spatial-course-final/session.json')
    assert app.build=='fbfbc645041684fb3e3abe800991515c66becacac2e4f9da392fb62374c53767'
    manual=dict(strength=.73,adjustments={'basic':{'brightness':8,'temperature':-6},
                'hsl':{'blue':[5,7,-3]},'curves':{'rgb':[[0,0],[.4,.43],[1,1]]}})
    for key,label,r in [('aligned','01-人像同帧','02-人像找帧/参考/reference.png'),('tone','02-跨画面曲线','07-海滩/参考/R05.png')]:
        folder=q/'02-演示输入'/label
        copyfile(src/'02-人像找帧/原片/target.mp4',folder/'原片/source.mp4')
        copyfile(src/r,folder/'参考/reference.png')
        app.inputs(label)
        app.analyze('spatial' if key=='aligned' else 'tone',key)
        app.export('manual.mov',**manual)
        app.export('manual-srgb.cube',**manual)
        app.export('manual-709.cube',cube_encoding='rec709-gamma24',**manual)
    print('exported',len(app.data))


def verify(where,q):
    py=where/'运行依赖/python/python.exe'
    verify=where/'08-剪辑时间线/check_handoff.py'
    res=[]
    for num,label in enumerate(['01-人像同帧','02-跨画面曲线']):
        orig=q/'02-演示输入'/label/'原片/source.mp4'
        output=q/'03-成片与色表'/label
        table=['manual-srgb','manual-709']
        if not num:table.append('mismatch')
        for key in table:
            cube=output/(key+'.cube') if key!='mismatch' else where/'08-剪辑时间线/02/grade.cube'
            report=q/'05-实验与核验'/(label+'-'+key+'.json')
            if not report.exists():
                p=subprocess.run([py,'-B','-u','-X','utf8',verify,orig,cube,output/'manual.mov','--report',report],stdin=subprocess.DEVNULL,capture_output=True,timeout=140)
                if p.returncode not in (0,1):raise RuntimeError(p.stdout.decode("utf8")[-220:],p.stderr.decode("utf8")[-220:])
            r=json.loads(report.read_text(encoding='utf8'))
            assert r['table_sha256']==digest(cube)
            print(label,key,r['frames'],r['mae'],r['max_frame_mae'],r['within_limit'],flush=True)
            res.append(dict(scene=label,table=key,**{k:v for k,v in r.items() if k!='frame_mae'}))
    (q/'05-实验与核验/手调交接汇总.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf8')
    assert len(res)==5
    actual=json.loads((q/"05-实验与核验/实际导出.json").read_text(encoding="utf-8"))
    out=[]
    for key,row in actual.items():
        assert digest(q/key)==row["sha256"]
        if not key.endswith(".mov"):
            continue
        assert row["settings"]["frames"]==75 and row["strength"]==.73
        out.append(dict(scene=Path(key).parent.name,route=row["route"],strength=row["strength"],
              options=row["options"],seconds=row["export_seconds"],setup=row["inputs"]["import_seconds"],
              analysis=row["analysis"]["analysis_seconds"],preview=row["analysis"]["preview_seconds"],
              timing_seconds=row["settings"]["timing_seconds"],sha256=row["sha256"]))
    assert len(out)==2
    save(q/"05-实验与核验/手调视频复核.json",dict(movies=out,scores=res,scope="3s 640x360 25fps, 75 frames per clip"))
    for r in res:
        assert r["within_limit"]==(r["table"]!="mismatch") and r["audio_ok"] and r["frames"]==75


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("stage",type=Path)
    p.add_argument("--verify-only",action="store_true")
    a=p.parse_args()
    root,stage=a.root.resolve(),a.stage.resolve()
    if not a.verify_only:
        export(root,stage)
    verify(root,stage)
