"""Measure an author's published highlight treatment on two distinct photographs."""

from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, measure, pixels, replay
from probe_portrait_published_edits import diagnose_alignment
from probe_target_mirror_chroma import digest, panel
from probe_warmth_development_workbench import (
    CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, export_cases, read_export,
    record_routes, research13, serving, stable,
)
from spatial_render import finish_spatial


PAIR = {"wall": "sky", "sky": "wall"}
STATES = ("before", "after")
FACTORIES = {"stable": stable, "13": research13}
GEOMETRY = {
    "wall": ((375, 500), {
        "highlight": [(151, 145, 160, 158), (197, 144, 210, 156), (160, 160, 168, 198)],
        "shadow": [(302, 212, 340, 248)],
    }),
    "sky": ((640, 480), {
        "highlight": [(416, 198, 455, 218)],
        "shadow": [(109, 268, 246, 306)],
    }),
}


def canonical_json(path, value):
    path.write_text(json.dumps(value, allow_nan=False, sort_keys=True, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def prepare(source, output):
    intake = json.loads((source / "intake.json").read_bytes())
    photos = {}
    output.mkdir()
    for name in PAIR:
        photos[name] = {}
        for role in STATES:
            key = f"{name}-{role}"
            path = source / f"{key}.jpg"
            published = intake["files"][key]
            if sha1(path.read_bytes()).hexdigest() != published["sha1"] or digest(path) != published["sha256"]:
                raise ValueError(f"Changed published JPEG: {key}")
            with Image.open(path) as photo:
                if (photo.format != "JPEG" or photo.size != tuple(published["shape"])
                        or photo.info.get("icc_profile") or photo.getexif().get(274, 1) != 1):
                    raise ValueError(f"Changed decode or color assumption: {key}")
                decoded = photo.convert("RGB")
            png = output / f"{key}.png"
            decoded.save(png)
            photos[name][role] = Picture(png, digest(png))
    return photos


def masks(name, shape):
    height, width = shape[:2]
    (thumb_w, thumb_h), boxes = GEOMETRY[name]
    result = {"whole": np.ones((height, width), bool)}
    for region, positions in boxes.items():
        area = np.zeros((height, width), bool)
        for left, top, right, bottom in positions:
            area[round(top * height / thumb_h):round(bottom * height / thumb_h),
                 round(left * width / thumb_w):round(right * width / thumb_w)] = True
        result[region] = area
    return result


def acceptable(rows, check_projection):
    return all(row["available"] and row["mae"] <= 3 and (
        not check_projection or row["projection"] is None or .75 <= row["projection"] <= 1.25
    ) for row in rows.values())


def measure_direction(target, donor, photos, output, reverse):
    path = output / target
    path.mkdir()
    original = pixels(photos[target]["before"])
    frames, receipts = {}, {}
    order = tuple(FACTORIES)
    for label in reversed(order) if reverse else order:
        directory = path / label
        # Each workbench has only this target and the other scene's two reference files.
        with serving(FACTORIES[label](directory)) as server:
            cases = {target: Case(photos[target]["before"], photos[donor], {})}
            receipt = export_cases(server, directory, cases)
        record_routes(directory, receipt)
        checksum = photos[target]["before"].sha256
        identity = read_export(directory / f"identity-{checksum}.png", receipt["identities"][checksum], original.shape)
        np.testing.assert_array_equal(identity, original)
        frames[label] = {
            role: read_export(directory / "cases" / target / f"{role}.png", row["output"], original.shape)
            for role, row in receipt["outputs"][target].items()
        }
        receipts[label] = receipt

    frames["half"] = {role: finish_spatial(original, frame, .5) for role, frame in frames["13"].items()}
    known, fit = replay(*(pixels(photos[donor][state]) for state in STATES), original)
    if known is not None:
        frames["replay"] = {"before": original, "after": known}
    canonical_json(path / "exports.json", {"workbenches": receipts, "replay_fit": fit})

    expected = finish_spatial(original, pixels(photos[target]["after"]), STRENGTH)
    zones = masks(target, original.shape)
    scores = {}
    for label, versions in frames.items():
        scores[label] = {}
        for label_check, picture, truth, base in (
            ("off", versions["before"], original, None),
            ("on", versions["after"], expected, None),
            ("increment", versions["after"], expected, versions["before"]),
        ):
            scores[label][label_check] = {
                zone: measure(picture, original, truth, area, base) for zone, area in zones.items()
            }
        branch = scores[label]
        branch["joint_pass"] = (branch["on"]["whole"]["expected_mae"] >= 1
                                and acceptable(branch["off"], check_projection=False)
                                and acceptable(branch["on"], check_projection=True)
                                and acceptable(branch["increment"], check_projection=True))
    for filename, frame in (
        ("expected", expected), ("half-off", frames["half"]["before"]), ("half-on", frames["half"]["after"]),
        *((("replay-on", known),) if known is not None else ()),
    ):
        Image.fromarray(frame).save(path / f"{filename}.png")
    board = {
        "original and reference": {"target": original, **{state: pixels(photos[donor][state]) for state in STATES}},
        "ordinary two images": {"expected": expected, "1.3": frames["stable"]["after"],
                                "13": frames["13"]["after"], "half": frames["half"]["after"]},
        "reference change": {"13 off": frames["13"]["before"], "13 on": frames["13"]["after"],
                             **({"offline replay": known} if known is not None else {}), "expected": expected},
    }
    return {"reference": donor, "scores": scores, "replay_fit": fit,
            "display_panel_sha256": panel(path / "compare.png", board)}


def run(source, output, reverse):
    started = monotonic()
    torch.set_num_threads(2)
    output.mkdir()
    photos = prepare(source, output / "inputs")
    alignment = {key: admit(*(pixels(photos[key][role]) for role in STATES)) for key in PAIR}
    mismatch = diagnose_alignment(*(pixels(photos[key]["before"]) for key in PAIR))
    if mismatch["same_coordinates"]:
        raise ValueError("Cross-scene mismatched originals were admitted")
    order = tuple(PAIR)
    directions = {}
    for target in reversed(order) if reverse else order:
        donor = PAIR[target]
        if not (alignment[target][1] and alignment[donor][1]):
            directions[target] = {"status": "pair_geometry_rejected", "reference": donor}
            continue
        directions[target] = measure_direction(target, donor, photos, output, reverse)
    canonical_json(output / "results.json", {
        "alignment": alignment, "wrong_scene": mismatch, "directions": directions,
        "models": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
        "input_sha256": {key: {state: shot.sha256 for state, shot in states.items()} for key, states in photos.items()},
        "source_receipt_sha256": digest(source / "intake.json"),
        "protocol_sha256": digest(Path(__file__).with_name("agx-authored-highlights-protocol.md")),
    })
    print(f"{len(directions)} cases in {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.output, args.reverse)
