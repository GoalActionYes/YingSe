"""Compare a real camera preview and a correctly rendered small reference original."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms, ImageOps
import rawpy

from probe_aligned_cubic_pilot import thumbnail_pair
from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_authored_reference_original_axes import PHASES, originals
from probe_authored_sparse_correspondence import fit
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate
from probe_portrait_published_edits import diagnose_alignment
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


RAW_SOURCE = "pixls-creator-gold200-source-a"
RAW_RECEIPT = "6f9553bddc6b1d066281ac7f70990acd50fc686b3984f97592b8452893dbb1cf"
DONORS = {"gold-home": "statue", "gold-statue": "home"}
BUDGET = 120


def camera_previews(base):
    if rawpy.__version__ != "0.28.0" or rawpy.libraw_version != (0, 22, 2):
        raise ValueError("Changed RAW thumbnail decoder")
    source = base / RAW_SOURCE
    manifest = checked_json(source / "sources.json", RAW_RECEIPT)
    previews, identities = {}, {}
    for entry in manifest:
        name = entry["key"]
        if name not in DONORS.values():
            continue
        path = source / entry["file"]
        if path.stat().st_size != entry["bytes"] or digest(path) != entry["sha256"]:
            raise ValueError("Changed RAW input")
        with rawpy.imread(str(path)) as raw:
            thumbnail = raw.extract_thumb()
        if thumbnail.format != rawpy.ThumbFormat.JPEG:
            raise ValueError("Expected a camera-generated JPEG preview")
        with Image.open(BytesIO(thumbnail.data)) as image:
            icc = image.info.get("icc_profile")
            orientation = image.getexif().get(274)
            oriented = ImageOps.exif_transpose(image).convert("RGB")
            if icc:
                profile = ImageCms.ImageCmsProfile(BytesIO(icc))
                oriented = ImageCms.profileToProfile(oriented, profile, ImageCms.createProfile("sRGB"))
            frame = np.asarray(oriented)
        previews[name] = frame
        identities[name] = {
            "raw_sha256": entry["sha256"], "jpeg_sha256": sha256(thumbnail.data).hexdigest(),
            "size": list(oriented.size), "orientation": orientation, "embedded_icc": icc is not None,
        }
    return previews, identities


def predict(base, out, reverse, deadline):
    references, targets = dict(reference_pairs(base)), originals(base)
    camera, identities = camera_previews(base)
    predictions = {}
    for name in sorted(targets, reverse=reverse):
        before = references[name]["unchanged"]
        sources = {"matched-preview": before}
        if name in DONORS:
            sources["camera-preview"] = camera[DONORS[name]]
        predictions[name] = {}
        for phase in PHASES[::(-1 if reverse else 1)]:
            current = references[name][phase]
            predictions[name][phase] = {}
            for arm, source in sources.items():
                if monotonic() >= deadline:
                    raise TimeoutError("Reached the fixed preview comparison budget")
                aspect = abs((source.shape[1] / source.shape[0]) / (current.shape[1] / current.shape[0]) - 1)
                small_after, small_before = thumbnail_pair(current, source)
                geometry = diagnose_alignment(small_before, small_after)
                yy, xx = np.indices(small_after.shape[:2])
                train = (xx // 16 + yy // 16) % 2 == 0
                frame, information = fit(small_before, small_after, train, None, targets[name])
                accepted = (aspect <= .01 and geometry["gradient_cosine"] >= .95
                            and max(map(abs, geometry["shift"])) <= 1)
                record = predictions[name][phase][arm] = {
                    "reference_fit": information, "geometry": geometry, "geometry_accepted": accepted,
                    "aspect_ratio_delta": aspect,
                    "output": save(out / f"{name}-{phase}-{arm}.png", frame),
                }
                if phase == "unchanged":
                    record["change_from_original"] = float(np.abs(frame.astype(np.int16) - targets[name]).mean())
        print(name, "saved", flush=True)
    json_to(out / "predictions.json", predictions)
    return predictions, identities


def score(base, out, predictions, identities):
    cases, pictures = {}, {}
    for name, original, edited, baseline, masks, paired in cohort(base):
        expected = finish_spatial(original, edited, STRENGTH)
        frames = {"13": baseline, "full": dict(unchanged=original, authored=paired)}
        arms = predictions[name]["authored"]
        for arm in arms:
            frames[arm] = {
                phase: checked_rgb(out / f"{name}-{phase}-{arm}.png", predictions[name][phase][arm]["output"])
                for phase in PHASES
            }
        np.testing.assert_array_equal(frames["matched-preview"]["unchanged"], original)
        cases[name] = {}
        for arm, outputs in frames.items():
            metrics = evaluate(name, original, expected, outputs, masks)["regions"]
            passed = {phase: passed_image(score) for phase, score in metrics.items()}
            if arm in arms:
                for phase, state in (("off", "unchanged"), ("on", "authored")):
                    information = predictions[name][state][arm]
                    passed[phase] &= information["geometry_accepted"] and information["reference_fit"]["accepted"]
            cases[name][arm] = {"scores": metrics, "passed": {**passed, "joint": all(passed.values())}}

        full = cases[name]["full"]
        if not full["passed"]["joint"]:
            raise ValueError("The archived full-reference control failed")
        for arm in arms:
            candidate = cases[name][arm]
            difference = max(row["mae"] - full["scores"][phase][label]["mae"]
                             for phase, zones in candidate["scores"].items() for label, row in zones.items())
            candidate["worst_increase_from_full_mae"] = difference
            candidate["matches_full_quality"] = candidate["passed"]["joint"] and difference <= .5
        for phase in PHASES:
            desired = original if phase == "unchanged" else expected
            pictures[f"{name} / {phase}"] = {
                **{arm: outputs[phase] for arm, outputs in frames.items()}, "desired": desired,
            }
        print(name, {arm: row["passed"] for arm, row in cases[name].items()}, flush=True)

    json_to(out / "evidence.json", {
        "strength": STRENGTH, "manifests": MANIFESTS, "raw_manifest_sha256": RAW_RECEIPT,
        "camera_previews": identities, "predictions": predictions, "cases": cases,
        "board_sha256": panel(out / "compare.png", pictures),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    args.output.mkdir()
    deadline = monotonic() + BUDGET
    score(args.base, args.output, *predict(args.base, args.output, args.reverse, deadline))
    if monotonic() > deadline:
        raise TimeoutError("Scoring finished past the fixed comparison budget")
