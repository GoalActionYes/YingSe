"""Render a local originals lookup while keeping all scored answers outside the lookup."""
from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_aligned_cubic_pilot import thumbnail_pair
from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH
from probe_commons_authored_portrait_replay import measure, regions, replay
from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_published_edits import diagnose_alignment
from probe_repid_shared_temperature_replay import PAIRS
from probe_shared_warm_look_shading_bend import LOOK
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, read_export
from segment import Segmenter
from spatial_render import finish_spatial


REPID_RECEIPT = "cb00031a1ca4a3f533e4c738ef93f963b4bd59419676ba11dd9b26bd75a69c37"
SOURCES = ("mit", "gros", "beyond_rgb")
CONTROL_SOURCES = SOURCES[:2]
FORMATS = ("png", "jpeg")
BUDGET = 180


def check_structure(original, reference):
    height, width = original.shape[:2]
    rh, rw = reference.shape[:2]
    if abs((width / height) / (rw / rh) - 1) > .01:
        return False
    before, after = thumbnail_pair(original, reference)
    if min(np.std(cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)) for frame in (before, after)) < 1:
        return False
    match = diagnose_alignment(before, after)
    return match["gradient_cosine"] >= .95 and max(map(abs, match["shift"])) <= 1


def grade(target, reference, library, baseline):
    if np.array_equal(target, reference):
        return target, {"route": "same_image", "matches": []}
    matches = [
        name for name, image in library.items()
        if not np.array_equal(image, target) and check_structure(image, reference)
    ]
    matches.sort()
    if len(matches) != 1:
        return baseline, {"route": "missing" if not matches else "ambiguous", "matches": matches}
    source = library[matches[0]]
    if source.shape != reference.shape:
        return baseline, {"route": "size_mismatch", "matches": matches}
    if np.array_equal(source, reference):
        return target, {"route": "archived_original", "matches": matches}
    candidate, fit = replay(source, reference, target)
    if candidate is None:
        return baseline, {"route": "fit_rejected", "matches": matches, "fit": fit}
    return candidate, {"route": "local_replay", "matches": matches, "fit": fit}


def repid_frame(root, document, name, state):
    return checked_rgb(root / "inputs" / f"{name}-{state}.png", document["input"][name][state]["png"])


def fixed_output(root, records, name, role, reference_path, target):
    entry = records["outputs"][name][role]
    if entry["reference"] != digest(reference_path):
        raise ValueError(f"Changed reference for {name}/{role}")
    return read_export(root / "cases" / name / f"{role}.png", entry["output"], target.shape)


def extract_cases(repid, receipts, warm, warm_inputs, warm_exports):
    for donor, name in PAIRS:
        target = repid_frame(repid, receipts, name, "original")
        for role in ("original", "plus25"):
            ref_path = repid / "inputs" / f"{donor}-{role}.png"
            ref = repid_frame(repid, receipts, donor, role)
            records = receipts["workbenches"]
            old = fixed_output(repid / "13", records["13"], name, role, ref_path, target)
            stable = fixed_output(repid / "stable", records["stable"], name, role, ref_path, target)
            yield (f"repid-{name}", role, target, ref, old, stable)
    for name in CONTROL_SOURCES:
        target = checked_rgb(warm / "inputs" / name / "target.png", warm_inputs[name]["target"]["input"])
        for fmt in FORMATS:
            label = f"{name}/{fmt}"
            for role in ROLES:
                ref_path = warm / "inputs" / label / f"{role}.{fmt}"
                ref = checked_rgb(ref_path, warm_inputs[name][fmt][role]["input"])
                old = fixed_output(warm / "13", warm_exports, label, role, ref_path, target)
                yield label.replace("/", "-"), role, target, ref, old, None


def qualify_positive(metrics):
    candidate = metrics["candidate"]
    for row in candidate.values():
        if not row["available"] or row["mae"] > 3:
            return False
        if row["projection"] is not None and not .75 <= row["projection"] <= 1.25:
            return False
    return all(candidate["whole"]["mae"] <= metrics[arm]["whole"]["mae"] - .25
               for arm in ("13", "half"))


def check_controls(library, exemplar, target, reference, baseline):
    output, identity = grade(target, target, library, baseline)
    np.testing.assert_array_equal(output, target)
    withheld = {name: image for name, image in library.items() if name != exemplar}
    output, missing = grade(target, reference, withheld, baseline)
    np.testing.assert_array_equal(output, baseline)
    duplicate = {**library, "duplicate-control": library[exemplar].copy()}
    output, ambiguous = grade(target, reference, duplicate, baseline)
    np.testing.assert_array_equal(output, baseline)
    return {"identity": identity, "archive_miss": missing, "ambiguous": ambiguous}


def run(base, output, reverse_library):
    began = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    repid = base / "repid-replay-c"
    warm = base / "shared-warm-look-shading-bend-a"
    receipts = checked_json(repid / "render-receipt.json", REPID_RECEIPT)
    warm_inputs = checked_json(warm / "inputs.json", INPUT_HASH)
    warm_exports = checked_json(warm / "exports.json", EXPORT_HASH)
    library = {name: repid_frame(repid, receipts, name, "original") for name, _ in PAIRS}
    for name in SOURCES:
        library[name] = checked_rgb(warm / "inputs" / name / "png/base-off.png",
                                    warm_inputs[name]["png"]["base-off"]["input"])
    if reverse_library:
        library = dict(reversed(list(library.items())))
    output.mkdir()
    written, controls = {}, None
    for label, role, target, ref, old, stable in extract_cases(repid, receipts, warm, warm_inputs, warm_exports):
        frame, result = grade(target, ref, library, old)
        folder = output / label
        folder.mkdir(exist_ok=True)
        path = folder / f"{role}.png"
        row = {"sha256": save(path, frame), "decision": result,
               "change_from_13": float(np.abs(np.subtract(frame, old, dtype=np.int16)).mean())}
        written.setdefault(label, {})[role] = row
        if label == "repid-0804" and role == "plus25":
            controls = check_controls(library, "1831", target, ref, old)
        if monotonic() - began > BUDGET:
            raise TimeoutError("Rendering exceeded the fixed CPU run budget")
    json_to(output / "render-receipt.json", {"candidates": written, "controls": controls})

    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    fixtures = cohorts(base)
    scored, masks = {}, {}
    with closing(Segmenter()) as segmenter:
        for label, role, target, ref, old, stable in extract_cases(repid, receipts, warm, warm_inputs, warm_exports):
            repid_case = label.startswith("repid-")
            on = role == "plus25" or role.endswith("-on")
            name = label.split("-")[1] if repid_case else label.split("-")[0]
            folder = output / label
            if label not in scored:
                if repid_case:
                    measured = regions(segmenter, target)
                    areas = {zone: measured[zone] for zone in ("whole", "face", "pale")}
                else:
                    areas = fixtures[name][3]
                scored[label] = {"coverage": {k: int(v.sum()) for k,v in areas.items()}, "scenes": {}}
                masks[label] = areas
                for zone, area in areas.items():
                    save(folder / f"area-{zone}.png", area.astype(np.uint8) * 255)
            areas = masks[label]
            if on:
                authored = repid_frame(repid, receipts, name, "plus25") if repid_case else apply_table(target, tables[LOOK])
                desired = finish_spatial(target, authored, STRENGTH)
            else:
                desired = target
            record = written[label][role]
            frame = checked_rgb(folder / f"{role}.png", record["sha256"])
            arms = {"13": old, "half": finish_spatial(target, old, .5), "candidate": frame}
            if stable is not None:
                arms["1.3"] = stable
            metrics = {key: {zone: measure(image, target, desired, area) for zone, area in areas.items()}
                       for key, image in arms.items()}
            passed = qualify_positive(metrics) if on else None
            scored[label]["scenes"][role] = {"metrics": metrics, "picture_pass": passed,
                                               "expected_sha256": save(folder / f"desired-{role}.png", desired)}
            panel(folder / f"compare-{role}.png", {
                role: {"reference": ref, "target": target, "13": old, "candidate": frame, "expected": desired}})
            if monotonic() - began > BUDGET:
                raise TimeoutError("Scoring exceeded the fixed CPU run budget")

    positive = [(label, role) for label, group in scored.items()
                for role, row in group["scenes"].items() if role in ("plus25", "base-on")]
    light = [(label, "captured-off") for label in scored if not label.startswith("repid-")]
    result = {
        "strength": STRENGTH, "archive_entries": sorted(library), "render": written, "scores": scored,
        "controls": controls,
        "positive_passes": sum(scored[label]["scenes"][role]["picture_pass"] for label, role in positive),
        "positives": len(positive),
        "false_relights": sum(written[label][role]["decision"]["route"] == "local_replay" for label, role in light),
        "relights": len(light),
    }
    result["passed"] = (result["positive_passes"] == result["positives"] and result["false_relights"] == 0
                        and controls["identity"]["route"] == "same_image"
                        and controls["archive_miss"]["route"] == "missing"
                        and controls["ambiguous"]["route"] == "ambiguous")
    json_to(output / "results.json", result)
    print(f"Elapsed {monotonic() - began:.2f}s, passes {result['positive_passes']}/{result['positives']}, "
          f"false relight matches {result['false_relights']}/{result['relights']}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse-library", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse_library)
