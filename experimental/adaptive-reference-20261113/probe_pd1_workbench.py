"""Score normal stable and research-13 exports against a known shared CAM16 edit."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_pd1_render_stage import read_png16
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, STABLE_SHA, export_cases, read_export, research13, stable,
)
from spatial_render import finish_spatial


DIRECTIONS = (("dance", "horse"), ("horse", "dance"))
PROTOCOL = Path(__file__).with_name("pd1-workbench-protocol.md")


def load_inputs(source, output):
    report = json.loads((source / "result.json").read_text(encoding="utf-8"))
    frames, files, masks = {}, {}, {}
    for name, entry in report["cases"].items():
        if not (entry["close_control"]["passed"] and entry["author_anchor"]["within_3_rgb8"] and
                all(area.get("within_limits") for area in entry["regions"].values())):
            raise ValueError(f"Expected admitted render-stage comparison: {name}")
        frames[name], files[name] = {}, {}
        for key in ("off", "on"):
            pixels, icc = read_png16(source / name / f"native-{key}.png")
            if (sha256(pixels).hexdigest() != entry["rgb16_hashes"][f"native_{key}"] or
                    sha256(icc).hexdigest() != entry["icc_sha256"]):
                raise ValueError(f"Changed render-stage input: {name}/{key}")
            if key == "off":
                luma = cv2.transform(pixels, np.array([[.2126, .7152, .0722]], np.float32))
                maximum = pixels.max(axis=-1)
                masks[name] = {
                    "whole": np.ones(pixels.shape[:2], dtype=bool),
                    "bright_neutral": ((luma >= 140 * 257) & (maximum <= 250 * 257) &
                                       ((maximum - pixels.min(axis=-1)) <= 12 * 257)),
                }
                if int(masks[name]["bright_neutral"].sum()) != entry["regions"]["bright_neutral"]["pixels"]:
                    raise ValueError(f"Changed measurement area: {name}")
            frame = ((pixels.astype(np.uint32) + 128) // 257).astype(np.uint8)
            path = output / f"{name}-{key}.png"
            files[name][key] = Picture(path, save(path, frame))
            frames[name][key] = frame
    return frames, files, masks


def score(target, reference, frames, area, receipts, out):
    original = frames[target]["off"]
    expected = finish_spatial(original, frames[target]["on"], STRENGTH)
    scores = {"expected_80_sha256": save(out / f"{target}-expected-80.png", expected)}
    comparisons = {"edit on": {"target": original, "reference": frames[reference]["on"]},
                   "edit off": {"target": original, "reference": frames[reference]["off"]}}
    for version, receipt in receipts.items():
        target_hash = receipt["targets"][target]
        same = read_export(out / version / f"identity-{target_hash}.png",
                           receipt["identities"][target_hash], original.shape)
        np.testing.assert_array_equal(same, original)
        exports = {}
        for state in ("off", "on"):
            info = receipt["outputs"][target][state]
            exports[state] = read_export(out / version / "cases" / target / f"{state}.png",
                                         info["output"], original.shape)
        evaluations = (
            (version, exports["off"], exports["on"]),
            ("13 half", finish_spatial(original, exports["off"], .5),
             finish_spatial(original, exports["on"], .5)),
        ) if version == "13" else ((version, exports["off"], exports["on"]),)
        for label, off, on in evaluations:
            off_scores = {key: measure(off, original, original, mask) for key, mask in area.items()}
            on_scores = {key: measure(on, original, expected, mask) for key, mask in area.items()}
            increment = {key: measure(on, original, expected, mask, before=off)
                         for key, mask in area.items()}
            scores[label] = {
                "off": off_scores, "on": on_scores, "increment": increment,
                "negative_passed": passed_image(off_scores), "positive_passed": passed_image(on_scores),
            }
            if label != "13 half":
                comparisons["edit off"][label], comparisons["edit on"][label] = off, on
            else:
                scores[label]["outputs"] = {
                    "off": save(out / f"{target}-half-off.png", off),
                    "on": save(out / f"{target}-half-on.png", on),
                }
    comparisons["edit on"]["desired 80%"] = expected
    scores["board"] = panel(out / f"{target}-compare.png", comparisons)
    return scores


def run(source, out, reverse):
    torch.set_num_threads(2)
    out.mkdir(exist_ok=False)
    inputs = out / "inputs"
    inputs.mkdir()
    frames, files, masks = load_inputs(source, inputs)
    directions = reversed(DIRECTIONS) if reverse else DIRECTIONS
    cases = {target: Case(files[target]["off"], files[reference], {}) for target, reference in directions}
    receipt = {}
    for version, factory in (("1.3", stable), ("13", research13)):
        root = out / version
        root.mkdir()
        with serving(factory(root)) as server:
            receipt[version] = export_cases(server, root, cases)
    json_to(out / "exports.json", receipt)
    report = {
        "protocol_sha256": digest(PROTOCOL), "render_stage_sha256": digest(source / "result.json"),
        "strength": STRENGTH, "stable_fingerprint": STABLE_SHA, "checkpoint": CHECKPOINT,
        "cases": {},
    }
    for target, reference in DIRECTIONS:
        report["cases"][target] = score(target, reference, frames, masks[target], receipt, out)
    json_to(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
