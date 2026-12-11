"""Frozen development photo regressions for the neutral-anchor candidate."""

from collections import Counter
import json
from pathlib import Path
from shutil import copyfile
import sys
from time import monotonic

import numpy as np
import torch
from PIL import Image

from background_intervention import target_regions
from person_segmenter import PersonSegmenter
from probe_global_warm_light_look_overlap import cohorts, mae, score
from probe_local_tint_postprocess import LUMA, digest, rgb
from probe_neutral_chroma_transfer import anchored_chroma, fixed_controls
from probe_portrait_published_edits import source_areas
from probe_reference_crop_chroma_median import REAL, SHIRT, STATES, cases_for, chart, dump
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, MANIFEST_SHA, checked_json, input_cases, read_export, read_manifest, score_cases,
)


def hashed_picture(path, expected, shape):
    return read_export(path, expected, shape)


def predict_case(target, references, baselines, person, out):
    out.mkdir(parents=True)
    result = {}
    for role, ref in references.items():
        candidate, diagnostics = anchored_chroma(target, ref, baselines[role], person, .8, supported_luma=True)
        for reference in (target, ref):
            assert reference.dtype == np.uint8
        Image.fromarray(candidate).save(out / f"{role}.png")
        result[role] = dict(hash=digest(out / f"{role}.png"), diagnostics=diagnostics)
    return result


def standard_cases(base, out, segmenter):
    history = base / "warmth-development-workbench-a"
    archives = {name: (base / folder, checked_json(base / folder / "results.json", checksum))
                for name, (folder, checksum) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    frozen = json.loads((history / "exports.json").read_bytes())["13"]
    assert set(frozen["outputs"]) == set(cases)
    candidate = {"outputs": {}, "identities": {}, "targets": frozen["targets"]}
    predictions = {}
    (out / "anchored").mkdir(parents=True)
    for name, case in cases.items():
        source = rgb(case.target.path)
        target_sha = case.target.sha256
        fmt = source.shape
        assert digest(case.target.path) == target_sha
        identity = history / "13" / f"identity-{target_sha}.png"
        identity_sha = frozen["identities"][target_sha]
        np.testing.assert_array_equal(hashed_picture(identity, identity_sha, fmt), source)
        old_area = out / "13" / "cases" / name
        old_area.mkdir(parents=True)
        new_area = out / "anchored" / "cases" / name
        same = out / "anchored" / identity.name
        if not same.exists():
            copyfile(identity, same)
        baseline_same = out / "13" / identity.name
        if not baseline_same.exists():
            copyfile(identity, baseline_same)
        candidate["identities"][target_sha] = identity_sha
        chosen = {}
        refs = {}
        for role, picture in case.references.items():
            row = frozen["outputs"][name][role]
            assert digest(picture.path) == picture.sha256 == row["reference"]
            baseline = history / "13" / "cases" / name / f"{role}.png"
            chosen[role] = hashed_picture(baseline, row["output"], fmt)
            copyfile(baseline, old_area / f"{role}.png")
            refs[role] = rgb(picture.path)
        person, _ = segmenter.predict(source)
        run = predict_case(source, refs, chosen, person, new_area)
        predictions[name] = run
        candidate["outputs"][name] = {role: dict(before, output=run[role]["hash"])
                                      for role,before in frozen["outputs"][name].items()}
    receipts = {"13": frozen, "anchored": candidate}
    dump(out / "render-receipt.json", dict(receipts=receipts, predictions=predictions))
    evaluated, changes = score_cases(base, out, cases, archives, manifest, receipts)
    passes = {arm: {suite: sum(result["passes"][arm] for name,result in evaluated.items() if name.startswith(suite+"/"))
                    for suite in CASE_COUNTS} for arm in receipts}
    losses = Counter()
    gains = Counter()
    for name,row in changes["anchored"].items():
        losses[name.split("/")[0]] += len(row["lost"])
        gains[name.split("/")[0]] += len(row["gained"])
    return {"complete": passes, "lost_checks": dict(losses), "gained_checks": dict(gains),
            "manifest": MANIFEST_SHA, "cases": evaluated, "changes": changes}


def stress_cases(base, out, segmenter):
    archive = base / "global-warm-light-look-overlap-a"
    old_root = base.parent / "2026-12-11-映色白球服与实拍换灯复核" / "run-b"
    fixed = json.loads((old_root / "exports-before-scoring.json").read_bytes())["13"]
    shirt = base / "background-intervention-20261116-v2" / "872-1268"
    cases = cases_for(archive, shirt)
    authored = base / "portrait-author-tonal-a"
    tonal_receipt = json.loads((authored / "results.json").read_bytes())["exports"]["13"]
    expected_cases = {}
    for name, case in cases.items():
        original = rgb(case.target.path)
        if digest(case.target.path) != fixed["targets"][name]:
            raise ValueError(f"Changed baseline target {name}")
        frames = {}
        references = {}
        for role, picture in case.references.items():
            row = fixed["outputs"][name][role]
            assert row["reference"] == picture.sha256
            references[role] = rgb(picture.path)
            frames[role] = hashed_picture(old_root / "13/cases" / name / f"{role}.png", row["output"], original.shape)
        expected_cases[name] = (original, references, frames)
    for name in ("gros", "linus"):
        target = authored / f"inputs/{name}.png"
        assert digest(target) == tonal_receipt["targets"][name]
        source = rgb(target)
        frames = {}
        references = {}
        for role in ("first", "second"):
            row = tonal_receipt["outputs"][name][role]
            path = authored / f"inputs/{role}.png"
            assert digest(path) == row["reference"]
            references[role] = rgb(path)
            frames[role] = hashed_picture(authored / "13/cases" / name / f"{role}.png", row["output"], source.shape)
        expected_cases["tonal-"+name] = (source, references, frames)
    out.mkdir()
    index = {}
    for name, (target, references, baseline) in expected_cases.items():
        person, _ = segmenter.predict(target)
        index[name] = predict_case(target, references, baseline, person, out / name)
    dump(out / "render-receipt.json", index)

    def outputs(name):
        target, references, baseline = expected_cases[name]
        candidate = {key: hashed_picture(out / name / f"{key}.png", role["hash"], target.shape)
                     for key,role in index[name].items()}
        return target, references, {"13": baseline, "anchored": candidate}

    known = cohorts(base)
    real = {}
    for name in REAL:
        target, refs, arms = outputs(name)
        expected = rgb(archive / "analysis" / name / "expected.png")
        areas = known[name][3]
        measurements = {arm: score(target, expected, frames, areas) for arm,frames in arms.items()}
        real[name] = {"scores": measurements,
                      "complete": {arm: all(v["passed"] for v in value.values())
                                   for arm,value in measurements.items()}}
        chart(out/f"{name}-stress.png", "实拍换灯和有意加暖回归", [
            [("不同输入", refs[role]), ("目标预期", expected if role.endswith("-on") else target),
             ("13 号", arms["13"][role]), ("候选", arms["anchored"][role])] for role in STATES
        ])

    target, _, arms = outputs("shirt")
    with Image.open(base / "independent-coco/872-human-mask.png") as mask:
        labels = np.array(mask.convert("L").resize(target.shape[:2][::-1], Image.Resampling.NEAREST)) > 0
    areas = target_regions(target, labels)
    shirt = {}
    for role in SHIRT[1:]:
        shirt[role] = {zone: {name: mae(frames[role][areas[zone]],frames["identity"][areas[zone]])
                              for name,frames in arms.items()}
                       for zone in ("person","neutral_proxy")}
    shirt_pass = all(row["neutral_proxy"]["anchored"] <= .85*row["neutral_proxy"]["13"]
                     and row["person"]["anchored"] <= row["person"]["13"] + .3 for row in shirt.values())

    tonal = {}
    for person in ("gros","linus"):
        target, refs, arms = outputs("tonal-"+person)
        areas = known["gros"][3] if person == "gros" else source_areas(target)
        tonal[person] = {}
        for label, mask in areas.items():
            values = {arm: float(np.median((frames["second"][mask].astype(float)
                                           - frames["first"][mask]) @ LUMA))
                      for arm, frames in arms.items()}
            base_darker = values["13"] < -1
            tonal[person][label] = dict(values, retained=(not base_darker or
                                                         .75 <= values["anchored"]/values["13"] <= 1.25))
    return {"real": real, "shirt": shirt, "shirt_pass": shirt_pass, "tonal": tonal}


def run(base, out):
    start = monotonic()
    out.mkdir()
    fixed_controls()
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.set_num_threads(4)
    segmenter = PersonSegmenter("cuda" if torch.cuda.is_available() else "cpu")
    stress = stress_cases(base, out / "stress", segmenter)
    dump(out / "stress-summary.json", stress)
    print("stress", stress["shirt_pass"], {key: v["complete"] for key,v in stress["real"].items()}, flush=True)
    standard = standard_cases(base, out / "workbench", segmenter)
    dump(out / "workbench-summary.json", standard)
    result = {"standard": standard["complete"], "lost_checks": standard["lost_checks"],
              "gained_checks": standard["gained_checks"], "shirt_pass": stress["shirt_pass"],
              "real": {key: v["complete"] for key,v in stress["real"].items()}, "tonal": stress["tonal"]}
    dump(out / "summary.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"Elapsed: {monotonic()-start:.2f}s")


if __name__ == "__main__":
    run(*(Path(value).resolve() for value in sys.argv[1:]))
