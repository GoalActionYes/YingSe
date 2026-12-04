"""Test reference-relative chroma redirection on ordinary frozen workbench exports."""

from argparse import ArgumentParser
from functools import lru_cache
import json
from pathlib import Path
from shutil import copyfile

import numpy as np
from scipy.spatial import cKDTree

from probe_playraw_snow_authored_warmth import BOXES, write_json
from probe_snow_wheel_cross import SNOW_PNG, TARGET_ZONES, checks
from probe_sparks_shared_chroma import LUMA, render
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, checked_json, checked_rgb, input_cases, read_export, read_manifest, score_cases,
)


PARENT = "c8ca2e1a495337b5f93348d99e889548fa5731ddc29c3f517d042c4f7c830dea"
SNOW_EXPORTS = "713dfa3cbf5d434dbe352708dea48115c76505585d1edf9171d447c3f1195ac4"
SNOW_RESULTS = "3960cfdf1c429b2e374a42a505257e30aaa49ba1a035f82fed32e968994192bb"
PROTOCOL = Path(__file__).parents[2]/"docs/research/2026-12-04-reference-color-direction-protocol.md"
OPPONENT = np.array([[1,-1,0],[1,1,-2]],dtype=float)/np.sqrt([2,6])[:,None]
CHUNK = 131072


@lru_cache(maxsize=16)
def tree(path, identity):
    sample = checked_rgb(path,identity)[::4,::4].reshape(-1,3).astype(float)
    return cKDTree(np.column_stack((sample@LUMA,sample@OPPONENT.T)))


def change_direction(original, predicted, reference):
    if np.array_equal(original,predicted):
        return predicted, dict(changed=0,pixels=original.shape[0]*original.shape[1],gamut_scaled=0,max_length_error=0.)
    base = original.reshape(-1,3)
    new = predicted.reshape(-1,3)
    result = new.copy()
    selected = 0
    gamut_scaled = 0
    max_error = 0.
    for start in range(0,len(base),CHUNK):
        rows=slice(start,start+CHUNK)
        light=new[rows]@LUMA
        before=base[rows]@OPPONENT.T
        after=new[rows]@OPPONENT.T
        distance_a,_=reference.query(np.column_stack((light,before)),workers=4)
        distance_b,neighbors=reference.query(np.column_stack((light,after)),workers=4)
        delta=after-before
        toward=reference.data[neighbors,1:]-before
        length2=(toward*toward).sum(axis=1)
        along=(delta*toward).sum(axis=1)
        chosen=(distance_b>distance_a+1e-9)&(length2>0)&(along<0)
        if not chosen.any():
            continue
        direction=delta[chosen]-2*(along[chosen]/length2[chosen])[:,None]*toward[chosen]
        length_error=np.abs(np.linalg.norm(direction,axis=1)-np.linalg.norm(delta[chosen],axis=1))
        if length_error.max()>1e-9:
            raise ValueError("Reflection changed the original chroma step length")
        new_chroma=(before[chosen]+direction)@OPPONENT
        new_chroma-= (new_chroma@LUMA)[:,None]
        rendered,scaled=render(new_chroma[:,[0,2]],light[chosen])
        result[rows][chosen]=rendered
        selected+=int(chosen.sum())
        gamut_scaled+=round(scaled*int(chosen.sum()))
        max_error=max(max_error,float(length_error.max()))
    return result.reshape(predicted.shape),dict(changed=int(np.any(result!=new,axis=-1).sum()),
                                               selected=selected,pixels=len(base),gamut_scaled=gamut_scaled,
                                               max_length_error=max_error)


def set_up_normal(base, frozen, out, reverse):
    archives={name:(base/folder,checked_json(base/folder/"results.json",sha)) for name,(folder,sha) in CHANNELS.items()}
    manifest=read_manifest()
    cases=input_cases(base,archives,manifest)
    archived=checked_json(frozen/"exports.json",PARENT)["13"]
    reports={}
    receipts={engine:{"targets":{},"identities":{},"outputs":{}} for engine in ("13","redirect")}
    for engine in receipts:
        (out/engine).mkdir()
    for tag,case in sorted(cases.items(),reverse=reverse):
        picture=case.target
        original=checked_rgb(picture.path,picture.sha256)
        if archived["targets"][tag]!=picture.sha256:
            raise ValueError(f"Changed normal target {tag}")
        same_name=f"identity-{picture.sha256}.png"
        same_sha=archived["identities"][picture.sha256]
        same=read_export(frozen/"13"/same_name,same_sha,original.shape)
        np.testing.assert_array_equal(same,original)
        for name,receipt in receipts.items():
            if picture.sha256 not in receipt["identities"]:
                copyfile(frozen/"13"/same_name,out/name/same_name)
                receipt["identities"][picture.sha256]=same_sha
            receipt["targets"][tag]=picture.sha256
            receipt["outputs"][tag]={}
            (out/name/"cases"/tag).mkdir(parents=True)
        reports[tag]={}
        for role,reference in case.references.items():
            row=archived["outputs"][tag][role]
            if row["reference"]!=reference.sha256:
                raise ValueError(f"Changed reference for {tag}/{role}")
            path=frozen/"13"/"cases"/tag/f"{role}.png"
            current=read_export(path,row["output"],original.shape)
            candidate,reports[tag][role]=change_direction(original,current,tree(reference.path,reference.sha256))
            copyfile(path,out/"13"/"cases"/tag/f"{role}.png")
            receipts["13"]["outputs"][tag][role]=row
            receipts["redirect"]["outputs"][tag][role]=dict(
                shape=list(original.shape),reference=reference.sha256,
                output=save(out/"redirect"/"cases"/tag/f"{role}.png",candidate),
            )
        print(tag,flush=True)
    return archives,manifest,cases,receipts,reports


def replay_snow(base, output):
    prior=base/"snow-wheel-cross-bench-a"
    expected=checked_json(prior/"results.json",SNOW_RESULTS)
    all_exports=checked_json(prior/"exports.json",SNOW_EXPORTS)["13"]
    origins={"room":base/"snow-wheel-cross-native-a","snow":base/"playraw-snow-opencl-verified-a"}
    receipt=json.loads((origins["room"]/"results.json").read_bytes())["arms"]
    identities={"room":{role:receipt[role]["sha256"] for role in ("off","on")},"snow":SNOW_PNG}
    shapes={"room":(682,1024,3),"snow":(1080,1440,3)}
    regions={"room":json.loads(TARGET_ZONES.read_bytes())["rectangles"],"snow":BOXES}
    prepared={}
    for target,donor in (("room","snow"),("snow","room")):
        folder=output/target
        folder.mkdir()
        shape=shapes[target]
        original=read_export(origins[target]/"off/render.png",identities[target]["off"],shape)
        original_sha=all_exports["targets"][target]
        same=read_export(prior/"13"/f"identity-{original_sha}.png",
                         all_exports["identities"][original_sha],shape)
        np.testing.assert_array_equal(same,original)
        frames={}
        for role,row in all_exports["outputs"][target].items():
            reference=origins[donor]/role/"render.png"
            if row["reference"]!=identities[donor][role]:
                raise ValueError("Changed cross-scene reference")
            exported=read_export(prior/"13"/"cases"/target/f"{role}.png",row["output"],shape)
            candidate,counts=change_direction(original,exported,tree(reference,row["reference"]))
            frames[role]=dict(old=exported,new=candidate,counts=counts,sha256=save(folder/f"{role}.png",candidate))
        prepared[target] = original,frames
    write_json(output/"snow-examples-exports.json",
               {target:{role:row["sha256"] for role,row in frames.items()} for target,(_,frames) in prepared.items()})
    results={}
    for target,(original,frames) in prepared.items():
        goal=read_export(prior/target/"expected.png",expected["cases"][target]["expected_sha256"],shapes[target])
        scores={name:checks(original,goal,frames["off"][name],frames["on"][name],regions[target])
                for name in ("old","new")}
        assert scores["old"]==expected["cases"][target]["scores"]["13"]
        board=panel(output/target/"comparison.png",{
            "target":{"input":original,"desired":goal},
            "13":{role:row["old"] for role,row in frames.items()},
            "redirect":{role:row["new"] for role,row in frames.items()},
        })
        results[target]=dict(scores=scores,board=board,statistics={role:row["counts"] for role,row in frames.items()})
    return results


def run(base, frozen, out, reverse):
    out.mkdir()
    inputs=set_up_normal(base,frozen,out,reverse)
    archives,manifest,cases,receipts,reports=inputs
    write_json(out/"exports.json",receipts)
    snow=replay_snow(base,out)
    scores,changes=score_cases(base,out,cases,archives,manifest,receipts)
    complete={name:{suite:sum(row["passes"][name] for tag,row in scores.items() if tag.startswith(suite+"/"))
                    for suite in CASE_COUNTS} for name in receipts}
    tracked={"room":("wanted","opposite_wall","cheek"),"snow":("sky",)}
    held_regressed=[f"{target}/{zone}/{field}" for target,areas in tracked.items()
                    for zone in areas for field in ("off_mae","on_mae")
                    if snow[target]["scores"]["new"][zone][field]>snow[target]["scores"]["old"][zone][field]+1]
    counts=changes["redirect"]
    write_json(out/"results.json",dict(protocol_sha256=digest(PROTOCOL),driver_sha256=digest(Path(__file__)),
                                       export_sha256=digest(out/"exports.json"),cases=scores,snow=snow,
                                       complete=complete,changes=counts,held_regressed=held_regressed,
                                       candidate_changed=reports))
    print(complete,counts.keys(),held_regressed,flush=True)


if __name__ == "__main__":
    driver=ArgumentParser(description=__doc__)
    for name in ("base","frozen","out"):
        driver.add_argument(name,type=Path)
    driver.add_argument("--reverse",action="store_true")
    run(**vars(driver.parse_args()))
