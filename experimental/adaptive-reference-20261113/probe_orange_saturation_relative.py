"""Compare absolute and relative orange saturation on fixed real-photo edits."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_commons_authored_portrait_replay import fit_replay, pixels, render_replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from reference_color_app.adjustments import _hsl
from spatial_render import finish_spatial


PREPARED = "signature-portrait-opposed-grades-prepared-a"
SOURCES = "e0d3da9da8811562ad273d2bb9ed540d9dda8425c1c411bb7aff729c84210baa"
REGIONS = "48a9d9b5c186dcfce71160615d53eca959a8a815e9cfe643638043b4092de340"
REGION_PATH = Path(__file__).with_name("signature-portrait-opposed-grades-regions.json")
PHASES = {"off": 0, "less": -50, "more": 50}
ARMS = ("absolute", "relative", "known-pair")


def edit(frame, saturation):
    return finish_spatial(frame, frame, 0, {"hsl": {"orange": [0, saturation, 0]}})


def scan(frame):
    hue, sat, light = _hsl(frame.astype(np.float32) / 255)
    hue *= 360
    usable = (light >= .15) & (light <= .85) & (sat >= .12)
    orange = usable & (np.abs(hue - 30) <= 10)
    adjacent = usable & ((hue <= 10) | (hue >= 350) | (np.abs(hue - 60) <= 10))
    return {
        "orange_count": int(orange.sum()), "adjacent_count": int(adjacent.sum()),
        "orange": float(np.median(sat[orange])) if orange.sum() >= 64 else None,
        "adjacent": float(np.median(sat[adjacent])) if adjacent.sum() >= 64 else None,
    }


def choose(target, reference, arm):
    keys = ("orange", "adjacent") if arm == "relative" else ("orange",)
    if any(record[key] is None for record in (target, reference) for key in keys):
        return 0., False
    ratios = [reference[key] / target[key] for key in keys]
    return float(np.clip(100 * (ratios[0] / np.prod(ratios[1:]) - 1), -100, 100)), True


def prepare(base, output, reverse, *, reuse=False):
    archive = base / PREPARED
    source = checked_json(archive / "sources.json", SOURCES)
    pictures, frames = {}, {}
    for name in sorted(source["images"], reverse=reverse):
        previous = source["images"][name]["images"]["off"]["sha256"]
        original = checked_rgb(archive / f"{name}-off.png", previous)
        frames[name] = {phase: edit(original, value) for phase, value in PHASES.items()}
        np.testing.assert_array_equal(frames[name]["off"], original)
        pictures[name] = {}
        for phase, frame in frames[name].items():
            path = output / f"input-{name}-{phase}.png"
            if reuse:
                checksum = digest(path)
                np.testing.assert_array_equal(checked_rgb(path, checksum), frame)
            else:
                checksum = save(path, frame)
            pictures[name][phase] = Picture(path, checksum)
    return pictures, frames


def predict(output, cases, receipt_frames):
    computed = {}
    scores = {tag: {state: scan(frame) for state, frame in variants.items()}
              for tag, variants in receipt_frames.items()}
    pairs = {}
    for source, variants in receipt_frames.items():
        pairs[source] = {state: fit_replay(variants["off"], variants[state]) for state in PHASES if state != "off"}
    for name, case in cases.items():
        target = pixels(case.target)
        computed[name] = {}
        for label in case.references:
            donor, state = label.split("-")
            row = {}
            for arm in ("absolute", "relative"):
                strength, supported = choose(scores[name]["off"], scores[donor][state], arm)
                frame = finish_spatial(target, edit(target, strength), STRENGTH)
                row[arm] = {"hsl_saturation": strength, "supported": supported,
                            "png": save(output / f"{name}-{label}-{arm}.png", frame)}
            mapping, info = pairs[donor][state] if state != "off" else (None, {"accepted": True, "identity": True})
            paired = render_replay(target, mapping) if mapping is not None else target
            row["known-pair"] = {"reference_fit": info, "png": save(output / f"{name}-{label}-known-pair.png", paired)}
            computed[name][label] = row
    return scores, computed


def score(out, cases, receipt, predictions, sources, summaries):
    bounds = checked_json(REGION_PATH, REGIONS)
    results, boards = {}, {}
    for name, case in cases.items():
        original = pixels(case.target)
        areas = areas_for(original, bounds[name])
        expected = {state: finish_spatial(original, frame, STRENGTH) for state, frame in sources[name].items()}
        for ver, ver_data in receipt.items():
            identity = read_export(out / ver / f"identity-{case.target.sha256}.png",
                                   ver_data["identities"][case.target.sha256], original.shape)
            np.testing.assert_array_equal(identity, original)
        results[name] = {}
        for donor in sorted(set(label.split("-")[0] for label in case.references)):
            renders = {}
            for state in PHASES:
                label = f"{donor}-{state}"
                base_renders = {ver: read_export(out / ver / "cases" / name / f"{label}.png",
                                                record["outputs"][name][label]["output"], original.shape)
                                for ver, record in receipt.items()}
                experiment = {arm: checked_rgb(out / f"{name}-{label}-{arm}.png", row["png"])
                              for arm, row in predictions[name][label].items()}
                renders[state] = {**base_renders, **experiment}
                if state != "off":
                    boards[f"{name} from {donor} / {state}"] = {
                        **{arm: renders[state][arm] for arm in ("13", *ARMS)}, "desired": expected[state],
                    }
            result = {}
            for arm in renders["off"]:
                off = renders["off"][arm]
                readings = {}
                for state, versions in renders.items():
                    frame = versions[arm]
                    readings[state] = {area: measure(frame, original, expected[state], mask)
                                       for area, mask in areas.items()}
                    if state != "off":
                        readings[f"change-{state}"] = {area: measure(frame, original, expected[state], mask, off)
                                                       for area, mask in areas.items()}
                passed = {state: passed_image(value) for state, value in readings.items()}
                for state in PHASES:
                    if arm == "known-pair":
                        passed[state] &= predictions[name][f"{donor}-{state}"][arm]["reference_fit"]["accepted"]
                    if arm in ("absolute", "relative") and state != "off":
                        passed[state] &= predictions[name][f"{donor}-{state}"][arm]["supported"]
                result[arm] = {"passed": {**passed, "joint": all(passed.values())}, "scores": readings}
            results[name][donor] = result
        print(name, {donor: {arm: value["passed"]["joint"] for arm, value in reads.items()}
                     for donor, reads in results[name].items()}, flush=True)
    json_to(out / "evidence.json", {
        "versions": {"1.3": STABLE_SHA, "13": CHECKPOINT}, "sources_sha256": SOURCES, "regions_sha256": REGIONS,
        "strength": STRENGTH, "hsl_values": PHASES, "observations": summaries,
        "predictions": predictions, "cases": results,
        "comparison_sha256": panel(out / "compare.png", dict(sorted(boards.items()))),
    })


def run(base, out, reverse, *, rescore=False):
    started = monotonic()
    torch.set_num_threads(4)
    if not rescore:
        out.mkdir()
    pictures, frames = prepare(base, out, reverse, reuse=rescore)
    cases = {name: Case(variants["off"], {f"{donor}-{state}": image for donor, refs in pictures.items()
                                         if donor != name for state, image in refs.items()}, {})
             for name, variants in pictures.items()}
    if rescore:
        receipt, predictions = (json.loads((out / f"{name}.json").read_bytes())
                                for name in ("exports", "predictions"))
        observations = {tag: {state: scan(frame) for state, frame in variants.items()}
                        for tag, variants in frames.items()}
    else:
        receipt = imported_exports(out, cases)
        observations, predictions = predict(out, cases, frames)
        json_to(out / "exports.json", receipt)
        json_to(out / "predictions.json", predictions)
    score(out, cases, receipt, predictions, frames, observations)
    if monotonic() - started > 360:
        raise TimeoutError("Exceeded the fixed run budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--score-existing", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse, rescore=args.score_existing)
