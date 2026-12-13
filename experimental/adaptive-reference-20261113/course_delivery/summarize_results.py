"""Summarize receipts for the static report. Keep repeated measurements of one sample separate."""
from pathlib import Path
import argparse,json
from panels import read, digest
from export_examples import save


def run(root):
    ev=root/"05-实验与核验"
    rescored=read(ev/"整组照片独立复算.json")
    package=read(ev/"交付程序逐图回放.json")
    camera=read(ev/"交付构建导出.json")
    occlusion=read(ev/"遮挡实测导出.json")
    picture=read(ev/"逐图证据.json")
    previous=read(ev/"实际导出.json")
    recheck=read(ev/"最终副本复跑.json")
    standalone=read(ev/"独立回读.json")
    ocio=read(ev/"OpenColorIO回读.json")
    spatial=read(ev/"空间视频复核.json")
    guard=read(ev/"播放代理与73强度.json")
    assert guard["build"]==package["build"]
    assert set(camera)==set(previous)==set(recheck)==set(standalone)
    assert len(camera)==29 and len(occlusion)==4 and len(ocio["files"])==12
    assert len(package["rows"])==134 and all(x["max_code_delta"]==0 for x in package["rows"])
    shas={(v["id"],v["strategy"]):v["rgb_sha256"] for v in read(ev/"软件与冻结像素核对.json")}
    assert all(r["rgb_sha256"]==shas[(r["id"],r["mode"])] for r in package["rows"])
    assert len({(r["id"],r["mode"]) for r in package["rows"]})==134
    for key,r in {**camera,**occlusion}.items():
        assert r["build"]==package["build"] and r["sha256"]==digest(root/key)
        if key in camera:
            assert r["sha256"]==standalone[key]["sha256"]==previous[key]["sha256"]==recheck[key]["sha256"]
    for key,row in ocio["files"].items():
        assert row["sha256"]==camera[key]["sha256"]
    scope=read(ev/"1080p"/"测试条件.json")
    hd=[read(ev/"1080p"/(label+".json")) for label in ("hd-base","hd-fast","hd-gpu","hd-package")]
    repeats=[hd[-1]]+[read(ev/"1080p"/(label+".json")) for label in ("hd-repeat2","hd-repeat3")]
    shots=[]
    for key,r in hd[-1].items():
        assert r["build"]==package["build"] and r["inputs"]["target"]==scope["clip"]
        for source in hd:
            a=source[key]
            assert a["inputs"]["target"]==scope["clip"] and a["inputs"]["reference"]==r["inputs"]["reference"]
            assert a["sha256"]==r["sha256"] and a["settings"]["frames"]==90 and a["strength"]==1
        for candidate in repeats:
            item=candidate[key]
            assert item["build"]==r["build"] and item["sha256"]==r["sha256"]
            assert item["inputs"]["target"]==scope["clip"] and item["inputs"]["reference"]==r["inputs"]["reference"]
            assert item["settings"]["frames"]==90 and item["analysis"]["interaction"]["requests"]==12
        a=r["analysis"]
        t=r["settings"]["timing_seconds"]
        shots.append(dict(mode=r["route"],upload=r["inputs"]["import_seconds"],analysis=a["analysis_seconds"],
                preview=a["preview_seconds"],interactive_ms=a["interaction"]["p50_p95_ms"],
                setup=t["setup"],read=t["read_pipe"],inference=t["grid_inference"],render=t["rendering"],
                write=t["write_pipe"],tail=t["final_flush"],worker=t["worker"],export=r["export_seconds"],
                repeat_exports=[batch[key]["export_seconds"] for batch in repeats],
                repeat_p95=[batch[key]["analysis"]["interaction"]["p50_p95_ms"][1] for batch in repeats],
                before_export=hd[0][key]["export_seconds"],copied=r["export_and_copy_seconds"],
                overall=r["inputs"]["import_seconds"]+a["analysis_seconds"]+a["preview_seconds"]+r["export_and_copy_seconds"],
                frame_ms=r["settings"]["frame_timings_ms"],export_fps=90/r["export_seconds"]))
    files=[]
    for key,r in camera.items():
        if r["kind"] not in ("mp4","mov"):
            continue
        record=standalone[key]
        p=Path(key)
        a=r["analysis"]
        measured=spatial[key] if key in spatial else record
        files.append(dict(scene=p.parent.name,name=p.name,mode=r["route"],frames=record["frames"],fps=record["fps"],
                    mean=measured["mae"] if key in spatial else measured["whole_mae"],
                    peak=measured["max_frame_mae"],upload=r["inputs"]["import_seconds"],
                    analysis=a["analysis_seconds"],preview=a["preview_seconds"],export=r["export_seconds"],
                    copied=r["export_and_copy_seconds"]))
    table=dict(build=package["build"],photo=rescored,bench=shots,video=files)
    text="window.COURSE_REPORT="+json.dumps(table,separators=(",",":"),ensure_ascii=False)+";\n"
    (ev/"实测汇总.js").write_text(text,encoding="utf-8")
    save(ev/"实测汇总.json",table)
    print(len(picture),len(files),[round(r["overall"],3) for r in shots],package["build"][:12])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    run(parser.parse_args().root)
