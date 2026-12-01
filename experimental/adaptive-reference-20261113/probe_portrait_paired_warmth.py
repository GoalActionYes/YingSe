"""Replay registered whole-image warm edits with frozen two-image controls."""
from argparse import ArgumentParser
from itertools import permutations
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from probe_beyond_rgb_matched_cast import compare
from probe_global_warm_light_look_overlap import cohorts
from probe_gros_portrait_light_transfer import GROUPS, masks
from probe_gros_screen_chroma import ARCHIVE
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_portrait_published_edits import LUMA, diagnose_alignment, source_areas
from probe_portrait_white_balance_choice import (
    aligned, common_interior, endpoint_measurement, fit_rgb_gain, sources,
)
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


HERE = Path(__file__).resolve().parent
AUTHOR_EXPORTS = "96efebcc6fb0cdeda458d7e5bee4d8045f101da134d199ba1efdaf249b90b420"
PHONE_RESULTS = "5ab5183f6174c6a90ef12d4055cc48f1428edbe60636ee6ad4581900b218222b"
ROLES = ("cold", "warm", "matched")
BUDGET = 180


def paired(target, before, after, fallback):
    if np.array_equal(before, after):
        return target, {"status": "identity"}
    geometry = diagnose_alignment(before, after)
    if not aligned(geometry):
        return fallback, {"status": "geometry", "geometry": geometry}
    receipt = {"geometry": geometry}
    interior = common_interior(before, after)
    receipt["coverage"] = float(interior.mean())
    if receipt["coverage"] < .5:
        return fallback, {"status": "samples", **receipt}
    _, endpoint = endpoint_measurement(before, after)
    receipt["signed_rb"] = endpoint["chroma"]["signed_red_blue"]
    if receipt["signed_rb"] is None or receipt["signed_rb"] < .005:
        return fallback, {"status": "warmth", **receipt}
    gain, fit = fit_rgb_gain(before, after, interior)
    receipt["fit"] = fit
    if not fit["admitted"]:
        return fallback, {"status": "gain_fit", **receipt}
    result = finish_spatial(target, encode(linear_rgb(target) * gain), STRENGTH)
    return result, {"status": "replayed", **receipt}


def attenuate(target, frames):
    return {name: finish_spatial(target, frame, .5) for name, frame in frames.items()}


def stress_change(target, result):
    if result is None:
        return None
    delta = np.subtract(result, target, dtype=np.int16)
    return dict(rgb_mae=float(np.abs(delta).mean()),
                luma_mae=float(np.abs(delta @ LUMA).mean()),
                warm_rb=float((delta[..., 0] - delta[..., 2]).mean()))


def persist(folder, target, refs, arms, extra=None):
    folder.mkdir()
    files = {}
    rows = {"inputs": {"target": target, **refs}}
    for mode, frames in arms.items():
        files[mode] = {role: save(folder / f"{mode}-{role}.png", img) for role, img in frames.items()}
        rows[mode] = frames
    if extra:
        files["stress"] = {role: save(folder / f"stress-{role}.png", img)
                           for role, img in extra.items() if img is not None}
    return {"files": files, "board": panel(folder / "comparison.png", rows)}


def authored_score(target, arms, areas, trace):
    result = {}
    checked = [key for key in areas if key.startswith(("cheek", "screen"))]
    for mode, frames in arms.items():
        before, after = (frames[key] for key in ("base", "warm"))
        fresh_clip = np.any((after == 255) & (target < 255), axis=2)
        rows = {}
        for name, mask in areas.items():
            response = after[mask].astype(np.float64) - before[mask]
            change = after[mask].astype(np.float64) - target[mask]
            rows[name] = {
                "warm_rb": float((response[:, 0] - response[:, 2]).mean()),
                "luma_mae": float(np.abs(change @ LUMA).mean()),
                "luma_signed": float((change @ LUMA).mean()),
                "new_clip_fraction": float(fresh_clip[mask].mean()),
            }
        result[mode] = rows
    pair = result["paired"]
    before, after = (arms["paired"][role] for role in ("base", "warm"))
    common = common_interior(before, after)
    for name, mask in areas.items():
        use = common & mask
        pair[name]["interior_coverage"] = float(common[mask].mean())
        if not use.any():
            pair[name]["interior_linear_rb"] = None
            continue
        a, b = (linear_rgb(rgb[use]) for rgb in (before, after))
        share = b / b.sum(axis=1, keepdims=True) - a / a.sum(axis=1, keepdims=True)
        pair[name]["interior_linear_rb"] = float(np.median(share[:, 0] - share[:, 2]))
    gate = bool(checked) and trace["status"] == "replayed" and all(
        row["warm_rb"] >= 1.
        and all(row["luma_mae"] < result[mode][key]["luma_mae"] for mode in ("13", "half"))
        for key, row in pair.items() if key in checked
    ) and pair["whole"]["new_clip_fraction"] <= .01
    return {"regions": result, "passed": gate}


def authored(base, out):
    root = base / "portrait-white-balance-choice-a"
    frozen = checked_json(root / "exports.json", AUTHOR_EXPORTS)["13"]
    refs, sources_used = sources(base / "portrait-white-balance-choice-source")
    cases = {}
    for family in ("gros", "linus"):
        outputs = frozen["outputs"][family]
        shape = tuple(outputs["wall"]["shape"])
        original_sha = frozen["targets"][family]
        target = read_export(root / "inputs" / f"{family}.png", original_sha, shape)
        full = {key: read_export(root / "13" / "cases" / family / f"{role}.png",
                                 outputs[role]["output"], shape)
                for key, role in (("base", "window"), ("warm", "wall"))}
        rendered, trace = paired(target, refs["window"], refs["wall"], full["warm"])
        arms = {"13": full, "half": attenuate(target, full), "paired": {"base": target, "warm": rendered}}
        saved = persist(out / family, target, {"base": refs["window"], "warm": refs["wall"]}, arms)
        areas = cohorts(base)["gros"][3] if family == "gros" else source_areas(target)
        cases[family] = authored_score(target, arms, areas, trace) | saved | {
            "trace": trace, "target_sha": original_sha, "inputs": outputs,
        }
    return {"cases": cases, "sources": sources_used}


def controlled_score(target, expected, frames, areas):
    rows = {zone: compare(target, expected, *(frames[key] for key in ROLES), mask)
            for zone, mask in areas.items()}
    return {"regions": rows, "passed": all(row["style"]["passed"]
        and row["style"]["off_matches_original_mae"] <= 3
        and row["style"]["on_matches_authored_mae"] <= 3 for row in rows.values())}


def controlled(base, out):
    root = base / "gros-portrait-light-transfer-v1"
    ledger = checked_json(root / "results.json", ARCHIVE)
    region_path = HERE / "gros-portrait-light-regions.json"
    guides = {person: {role: checked_rgb(root / "guides" / f"{person}-{role}.png", identity)
                      for role, identity in ledger["admission"][person]["guide_sha256"].items()}
              for person in GROUPS}
    cases = {}
    for recipient, donor in permutations(GROUPS, 2):
        name = f"{recipient}-from-{donor}"
        original = guides[recipient]["cold"]
        refs = guides[donor]
        record = ledger["results"][name]
        hashes = record["layers"]["spatial13"]["hashes"]
        full = {role: read_export(root / name / f"spatial13-{role}.png", hashes[role], original.shape)
                for role in ROLES}
        frames, traces = {}, {}
        for role in ROLES:
            before = refs["cold"] if role == "matched" else refs[role]
            frames[role], traces[role] = paired(original, before, refs[role], full[role])
        wrong = next(person for person in GROUPS if person not in (recipient, donor))
        other = f"{recipient}-from-{wrong}"
        fallback_sha = ledger["results"][other]["layers"]["spatial13"]["hashes"]["cold"]
        fallback = read_export(root / other / "spatial13-cold.png", fallback_sha, original.shape)
        mismatch, wrong_trace = paired(original, refs["cold"], guides[wrong]["cold"], fallback)
        relight, relight_trace = paired(original, refs["cold"], refs["warm"], full["warm"])
        arms = {"13": full, "half": attenuate(original, full), "paired": frames}
        saved = persist(out / name, original, refs, arms, {"wrong": mismatch, "relight": relight})
        expected = read_export(root / name / "expected.png", record["expected_sha256"], original.shape)
        coords = checked_json(region_path, ledger["regions_sha256"])
        areas = masks(coords[recipient]["cold"], coords["screen"], original.shape[:2])
        results = {mode: controlled_score(original, expected, frames, areas) for mode, frames in arms.items()}
        identity = all(np.array_equal(frames[role], original) for role in ("cold", "warm"))
        wrong_rejected = wrong_trace["status"] == "geometry" and np.array_equal(mismatch, fallback)
        passed = record["reference_qualified"] and results["paired"]["passed"] and identity and (
            traces["matched"]["status"] == "replayed"
        )
        cases[name] = dict(
            passed=passed, scores=results, inputs={"baseline": hashes, "truth": record["expected_sha256"]},
            traces=traces, identity=identity, wrong_rejected=wrong_rejected,
            wrong={"person": wrong, "trace": wrong_trace, "fallback_sha": fallback_sha},
            relight=relight_trace, relight_output_vs_target=stress_change(original, relight), **saved,
        )
    return cases


def exposure(base, out):
    root = base / "phone-exposure-bracket-a"
    checks = checked_json(root / "results.json", PHONE_RESULTS)
    subject = checked_json(base / "gros-portrait-light-transfer-v1" / "results.json", ARCHIVE)
    target = checked_rgb(base / "gros-portrait-light-transfer-v1" / "guides" / "01-cold.png",
                         subject["admission"]["01"]["guide_sha256"]["cold"])
    result = {}
    for scene, record in checks.items():
        files = {}
        for role in ("base", "optical"):
            files[role] = checked_rgb(root / scene / f"{role}.png", record["exports"][role])
        changed, trace = paired(target, files["base"], files["optical"], None)
        output = save(out / f"{scene}.png", changed) if changed is not None else None
        result[scene] = {"trace": trace, "output": output, "output_vs_target": stress_change(target, changed),
                         "inputs": {role: record["exports"][role] for role in files}}
    return result


def run(base, out):
    started = monotonic()
    cv2.setNumThreads(1)
    if STRENGTH != .8:
        raise ValueError("The frozen study uses 80 percent")
    out.mkdir()
    families = {}
    for label, evaluate in (("authored", authored), ("controlled", controlled), ("exposure", exposure)):
        folder = out / label
        folder.mkdir()
        families[label] = evaluate(base, folder)
    controls = families["controlled"].values()
    real = families["authored"]["cases"].values()
    counts = dict(
        real=sum(row["passed"] for row in real),
        controlled=sum(row["passed"] for row in controls),
        wrong_rejected=sum(row["wrong_rejected"] for row in controls),
        identity=sum(row["identity"] for row in controls),
        lost_old=sum(row["scores"]["13"]["passed"] and not row["passed"] for row in controls),
        relight_replayed=sum(row["relight"]["status"] == "replayed" for row in controls),
        exposure_replayed=sum(row["trace"]["status"] == "replayed" for row in families["exposure"].values()),
    )
    continuation = (counts["real"] == 2 and counts["controlled"] >= 5 and counts["lost_old"] == 0
                    and counts["wrong_rejected"] == counts["identity"] == len(controls))
    if monotonic() - started > BUDGET:
        raise TimeoutError("Warmth replay exceeded the local compute budget")
    json_to(out / "results.json", dict(strength=STRENGTH, fraction=.5, inputs={
        "author_exports": AUTHOR_EXPORTS, "gros": ARCHIVE, "phone_preview": PHONE_RESULTS,
        "script": digest(Path(__file__)), "protocol": digest(HERE / "portrait-paired-warmth-protocol.md"),
    }, counts=counts, continue_route=continuation, **families))
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
