"""Allowlisted numeric record. Excludes media, secrets, host paths and all questionnaires."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json

from export_examples import save


def read(f):
    return json.loads(f.read_text(encoding="utf8"))


def run(root,out):
    receipt=root/"05-实验与核验"
    report=read(receipt/"实测汇总.json")
    locator=read(receipt/"找帧分段复核.json")["rows"]
    selfcheck=read(receipt/"交片自检.json")
    masking=read(receipt/"遮挡核验.json")
    walls=read(receipt/"换墙脸颊复核.json")
    programs=[read(receipt/(name+"冷启动.json")) for name in ["新版本","回退版"]]
    mlt=read(root/"08-剪辑时间线/editor-report.json")
    assert report["build"]==programs[0]["build"]
    proof=read(receipt/"交付程序逐图回放.json")
    assert proof["build"]==report["build"]
    assert all(r["max_code_delta"]==0 for r in proof["rows"])
    photo=report["photo"]
    def compact(c):
        return {k:len(c[k]) for k in ("wins","ties","losses","severe")}
    reference=dict(
        mean_rgb8_and_ciede2000=photo["fifteen"],
        curve_vs_13=compact(photo["comparison"]["tuned"]),
        curve_vs_jianying=compact(photo["comparison"]["jianying"]),
        winners_beyond_observed_export_residual=len(photo["wins_larger_than_observed_offset"]),
        both_metrics_and_beyond_observed_residual=photo["lower_both_and_larger_than_offset"],
        mean_jianying_reexport_rgb8=photo["offset_mean"])
    hold=dict(mean_rgb8_and_ciede2000=photo["reserved"],curve_vs_13=compact(photo["new_comparison"]),
              curve_vs_source=compact(photo["negative"]),independent_veto=True)
    keyframe=[]
    for r in locator:
        keyframe.append({k:r[k] for k in ["type","expected_frame","actual_frame","correct","seconds"]})
    timing=[]
    for r in report["bench"]:
        timing.append({k:r[k] for k in ["mode","before_export","repeat_exports","repeat_p95",
                      "setup","read","inference","render","write","tail","worker","overall"]})
    mlt_summary=[]
    for case in mlt["files"]:
        row={k:case[k] for k in ["case","fps","frames","cli_roundtrip"]}
        row["metrics"]={label:{k:v[k] for k in ["average","worst","worst_index"]}
                        for label,v in case["metrics"].items()}
        mlt_summary.append(row)
    occlusion={}
    for key,item in masking.items():
        occlusion[key]={k:item[k] for k in ["window_mean","window_peak","elapsed_after_clear"]}
    movies=[]
    for v in report["video"]:
        movies.append(dict(case=v["scene"][:2],**{k:v[k] for k in
                      ["name","mode","frames","fps","mean","peak","upload","analysis","preview","export","copied"]}))
    assert all(r["actual"]==r["expected"] for r in selfcheck)
    record=dict(application_commit=read(root/"运行依赖/app/snapshot.json")["base"],
        previous_commit=read(root/"运行依赖/old/snapshot.json")["base"],
        builds=[r["build"] for r in programs],cold_checks=[len(r["examples"]) for r in programs],
        dev15=reference,new24=hold,equal_png_exports=len(proof["rows"]),
        paired_wall_test={k:walls[k] for k in ["tuned","candidate"]},occlusion=occlusion,
        locator_single_film=keyframe,mp4_mov=movies,benchmark_three_seconds_1080p=timing,
        mlt_version=mlt["mlt"],mlt_command_line=mlt_summary,handoff_tests=len(selfcheck),
        exact_handoff_frame_scores=sum(r.get("exact_frame_scores",0) for r in selfcheck),
        release=False,human_results_collected=False,premiere_or_resolve_tested=False)
    raw=json.dumps(record,ensure_ascii=False)
    assert not any(x in raw.lower() for x in ["\\\\",":/","wxid","session","token","http://","user/"])
    save(out,record)
    print(out.name,out.stat().st_size,hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    run(a.root,a.out)
