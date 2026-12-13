"""Run the packaged reader in its own isolated interpreter, including bad input."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import json
import tempfile

from export_examples import save


def run(root,path):
    folder=root/"08-剪辑时间线"
    exe=root/"运行依赖/python/python.exe"
    check=folder/"check_handoff.py"
    results=[]
    original=root/"02-演示输入/07-海滩/原片/T13.png"
    sea=root/"03-成片与色表/07-海滩"
    table=sea/"tone-srgb.cube"
    output=next(sea.glob("*B03_0007_*.png"))
    with tempfile.TemporaryDirectory(prefix="yingse-check-") as tmp:
        def test(name,expected,*args):
            p=Path(tmp)/(name+".json")
            cmd=[exe,"-B","-X","utf8",check,*args,"--report",p]
            result=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,timeout=300)
            if result.returncode!=expected:
                raise ValueError(name,expected,result.returncode,
                                 result.stdout.decode("utf8")[-480:],result.stderr.decode("utf8")[-180:])
            row=dict(id=name,expected=expected,actual=result.returncode)
            if result.returncode in (0,1):
                detail=json.loads(p.read_text(encoding="utf8"))
                assert detail["within_limit"]==(expected==0)
                row.update(detail)
            else:
                assert not p.exists()
            results.append(row)
            print(name,result.returncode,round(row.get("mae",0),4),flush=True)

        test("beach-srgb",0,"--demo","photo")
        test("beach-709",0,original,sea/"tone-709.cube",output)
        test("wrong-table",1,original,root/"03-成片与色表/01-码头帆船/manual-srgb.cube",output)
        test("identical-file",2,original,table,original)
        bad=Path(tmp)/"half.cube"
        bad.write_bytes(table.read_bytes()[:4_000_000])
        test("truncated",2,original,bad,output)
        test("dimension",2,original,table,root/"02-演示输入/03-原色反例/原片/U18.png")
        test("mismatched-format",2,original,table,folder/"04/graded.mov")
        for s in ("02","04","06"):
            name=folder/s
            test(s+"-mov",0,name/"source.mp4",name/"grade.cube",name/"graded.mov")
        test("02-std-fail",1,folder/"02/source.mp4",folder/"02/grade.cube",
             root/"03-成片与色表/02-人像找帧/成片-标准.mp4")
        test("02-fine",0,folder/"02/source.mp4",folder/"02/grade.cube",
             root/"03-成片与色表/02-人像找帧/成片-高质量.mp4")
        test("04-fine-fail",1,folder/"04/source.mp4",folder/"04/grade.cube",
             root/"03-成片与色表/04-电影片段/成片-高质量.mp4")
    orig=json.loads((root/"05-实验与核验/独立回读.json").read_text(encoding="utf-8"))
    for rec in results:
        if "frame_mae" not in rec:
            continue
        name=rec["id"]
        scene=next(f for f in (root/"03-成片与色表").iterdir() if f.is_dir() and f.name.startswith(name[:2]+"-"))
        if name.endswith("-mov"):
            movie=next(scene.glob("*剪辑*.mov"))
        else:
            movie=next(scene.glob("*标准.mp4" if "std" in name else "*高质量.mp4"))
        reference=orig[movie.relative_to(root).as_posix()]["frame_errors"]
        assert rec["frame_mae"]==reference,name
        rec["exact_frame_scores"]=len(reference)
    assert len(results)==13
    save(path,results)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    run(args.root.resolve(),args.output.resolve())
