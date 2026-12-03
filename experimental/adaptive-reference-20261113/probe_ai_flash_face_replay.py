"""Test automatic face weighting when replaying the observed edit of a reference portrait."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_ai_flash_depth_replay import DIRECTIONS, EXPORT_SHA, INTAKE_SHA, PRIOR_SHA, REGIONS, apply, fit
from probe_fuji_classic_chrome import areas
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from segment import LABELS, SHA256, Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("ai-flash-face-replay-protocol.md")
OLD_RESULTS = "13ee1bca01d6e55673611194c0bec05fb9f18961e4acce14b128633d56888f0a"
OLD_OUTPUTS = "b54ef5b0e4547099076cfd4f76ba85c7c80549fc14d13a7073867a51c3e58298"
LIGHTING_RESULT = "dc6627ba8394fa88df394802dbde2d528bb72d84fe5668ee77573595ae337a61"
SCENES = ("0", "29", "49")
LIGHTING_TARGETS = ("0001", "0360", "0480")
ARMS = ("global", "position", "depth")
MIN_FACE_PIXELS = 128


def face_fields(photos, out):
    segmenter = Segmenter()
    fields, records = {}, {}
    try:
        for name, photo in sorted(photos.items()):
            scores, _ = segmenter.predict(photo)
            face = scores[..., LABELS.index("face_skin")]
            pixels = int((face >= .70).sum())
            fields[name] = (face.astype(np.float64) - .5, pixels)
            path = out / f"{name}-face-probability.png"
            Image.fromarray(np.rint(face * 65535).astype(np.uint16)).save(path)
            records[name] = {"face_pixels": pixels, "sha256": digest(path)}
    finally:
        segmenter.close()
    return fields, records


def replay(before, after, target, reference, recipient):
    field, face_pixels = reference
    target_field, target_pixels = recipient
    reason = None
    if face_pixels < MIN_FACE_PIXELS or target_pixels < MIN_FACE_PIXELS:
        reason = "insufficient_face_support"
        coefficients, report = None, None
    else:
        coefficients, report = fit(before, after, field)
        if coefficients is None:
            reason = "ill_conditioned"
    global_coefficients, global_report = fit(before, after, None)
    global_render = apply(target, None, global_coefficients)
    face_render = global_render.copy() if reason else apply(target, target_field, coefficients)
    evidence = {"face_applied": reason is None, "fallback_reason": reason, "fit": report,
                "global_fit": global_report, "reference_face_pixels": face_pixels, "target_face_pixels": target_pixels}
    return face_render, global_render, evidence


def analytic_controls():
    rng = np.random.default_rng(20261204)
    photo = rng.integers(32, 210, size=(128, 144, 3), dtype=np.uint8)
    field = np.broadcast_to(np.linspace(-.5, .5, photo.shape[1]), photo.shape[:2])
    face = (field, int((field + .5 >= .70).sum()))
    empty = (np.full(photo.shape[:2], -.5), 0)
    local_change = np.rint((field + .5) * 30.).astype(np.uint8)
    outcomes = {}
    for role, edited in (("identity", photo), ("uniform", photo + 11), ("face_weighted", photo + local_change[..., None])):
        result, plain, row = replay(photo, edited, photo, face, face)
        expected = finish_spatial(photo, edited, STRENGTH)
        if not row["face_applied"]:
            raise ValueError("Expected synthetic face support")
        outcome = {"face_mae": float(np.abs(result.astype(float) - expected).mean()),
                   "global_mae": float(np.abs(plain.astype(float) - expected).mean())}
        if role == "face_weighted":
            if outcome["face_mae"] > .35 or outcome["global_mae"] < 3:
                raise ValueError("Synthetic face-dependent behavior failed")
        else:
            np.testing.assert_array_equal(result, expected)
            np.testing.assert_array_equal(plain, expected)
        outcomes[role] = outcome
    for name, reference, recipient in (("no_face_reference", empty, face), ("no_face_target", face, empty)):
        result, plain, row = replay(photo, photo + 11, photo, reference, recipient)
        np.testing.assert_array_equal(result, plain)
        if row["fallback_reason"] != "insufficient_face_support":
            raise ValueError("Expected an automatic global fallback")
        outcomes[name] = {"identical_to_global": True}
    return outcomes


def load_subjects(base):
    archive = base / "ai-flash-portrait-a"
    source = base / "ai-flash-portrait-source-v1"
    original = checked_json(archive / "results.json", PRIOR_SHA)
    exports = checked_json(archive / "exports.json", EXPORT_SHA)
    intake = checked_json(source / "intake.json", INTAKE_SHA)
    if original["strength"] != STRENGTH or set(original["results"]) != set(DIRECTIONS):
        raise ValueError("Prior portrait cohort changed")
    before = {name: checked_rgb(archive / "inputs" / f"{name}-off.png", exports["13"]["targets"][name])
              for name in sorted(DIRECTIONS)}
    after = {name: checked_rgb(source / f"{name}-on.jpg", intake["photos"][name]["on"]["sha256"])
             for name in before}
    return archive, original, exports, before, after


def load_lights(base):
    source = base / "ambient6k-source-v1"
    archive = base / "ambient6k-landmarks-a"
    study = checked_json(archive / "results.json", LIGHTING_RESULT)
    intake_file = (source / "source.json")
    if tuple(study["admitted"]) != SCENES or digest(intake_file) != study["source_manifest"]:
        raise ValueError("Prior physical-light cohort changed")
    intake = json.loads(intake_file.read_bytes())["files"]
    return {
        scene: {state: checked_rgb(source / f"{scene}_{suffix}.png", intake[f"{scene}_{suffix}.png"]["sha256"])
                for state, suffix in (("studio", "gt"), ("ambient", "in"))}
        for scene in SCENES
    }


def new_outputs(out, originals, edited, lighting, fields, reverse):
    author_receipt, lighting_receipt = {}, {}
    for name in sorted(DIRECTIONS, reverse=reverse):
        donor = DIRECTIONS[name]
        original, target_field = originals[name], fields[name]
        before, after = originals[donor], edited[donor]
        identity, _, _ = replay(before, before, original, fields[donor], target_field)
        same, _, _ = replay(original, original, original, target_field, target_field)
        np.testing.assert_array_equal(identity, original)
        np.testing.assert_array_equal(same, original)
        candidate, global_result, evidence = replay(before, after, original, fields[donor], target_field)
        files = {"face": save(out / f"{name}-face.png", candidate),
                 "global": save(out / f"{name}-global.png", global_result),
                 "off": save(out / f"{name}-face-off.png", identity),
                 "same": save(out / f"{name}-face-same.png", same)}
        author_receipt[name] = {"reference": donor, "files": files, **evidence}
        print("authored", name, evidence["fallback_reason"], flush=True)
    for scene in sorted(SCENES, reverse=reverse):
        reference = lighting[scene]
        rows = {}
        for name in sorted(LIGHTING_TARGETS, reverse=reverse):
            result, control, evidence = replay(reference["studio"], reference["ambient"], originals[name],
                                                fields[f"ambient6k-{scene}-studio"], fields[name])
            files = {"face": save(out / f"ambient6k-{scene}-{name}-face.png", result),
                     "global": save(out / f"ambient6k-{scene}-{name}-global.png", control)}
            rows[name] = {"files": files, **evidence}
        lighting_receipt[scene] = dict(sorted(rows.items()))
    author_receipt = dict(sorted(author_receipt.items()))
    lighting_receipt = dict(sorted(lighting_receipt.items()))
    json_to(out / "renders.json", {"authored": author_receipt, "physical": lighting_receipt})
    return author_receipt, lighting_receipt


def score_author(out, base, archive, prior, exports, frames, author, masks):
    old = base / "ai-flash-depth-replay-c"
    old_results = checked_json(old / "results.json", OLD_RESULTS)
    old_png = checked_json(old / "renders.json", OLD_OUTPUTS)
    results = {}
    for name, record in sorted(author.items()):
        original = frames[name]
        wanted_hash = prior["results"][name]["scores"]["expected_80_sha256"]
        wanted = read_export(archive / f"{name}-expected-80.png", wanted_hash, original.shape)
        base_hash = exports["13"]["outputs"][name]["on"]["output"]
        baseline = read_export(archive / "13" / "cases" / name / "on.png", base_hash, original.shape)
        others = {arm: read_export(old / f"{name}-{arm}.png", old_png[name]["files"][arm], original.shape)
                  for arm in ARMS}
        if old_png[name]["reference"] != record["reference"] or record["files"]["global"] != old_png[name]["files"]["global"]:
            raise ValueError("Replayed global control did not match its previous output")
        for mode in ("off", "same"):
            export = read_export(out / f"{name}-face-{mode}.png", record["files"][mode], original.shape)
            np.testing.assert_array_equal(export, original)
        face = read_export(out / f"{name}-face.png", record["files"]["face"], original.shape)
        derived = {"13": baseline, **others, "face": face}
        scores = {arm: {zone: measure(image, original, wanted, mask) for zone, mask in masks[name].items()}
                  for arm, image in derived.items()}
        for arm in ARMS:
            if scores[arm] != old_results["cases"][name]["scores"][arm]:
                raise ValueError(f"Scoring changed for {name}/{arm}")
        board = panel(out / f"{name}-compare.png",
                      {"target": {"original": original, "expected 80%": wanted}, "results": derived})
        results[name] = {"scores": scores, "passed": {arm: passed_image(item) and
                         (record["face_applied"] if arm == "face" else True) for arm, item in scores.items()},
                         "board_sha256": board}
    return results


def score_lights(out, receipts, originals, lights, masks):
    results = {}
    for scene, rows in receipts.items():
        results[scene] = {}
        for name, row in rows.items():
            original = originals[name]
            images = {arm: read_export(out / f"ambient6k-{scene}-{name}-{arm}.png", file, original.shape)
                      for arm, file in row["files"].items()}
            drift = {arm: {zone: float(np.abs(np.subtract(rgb[mask], original[mask], dtype=np.int16)).mean())
                           for zone, mask in masks[name].items()} for arm, rgb in images.items()}
            board = panel(out / f"ambient6k-{scene}-{name}-compare.png",
                          {"physical reference": lights[scene], "target": {"original": original, **images}})
            results[scene][name] = {"drift_rgb8": drift, "face_applied": row["face_applied"], "board_sha256": board}
    return results


def run(base, out, reverse):
    start = monotonic()
    checks = analytic_controls()
    archive, prior, exports, originals, edited = load_subjects(base)
    lighting = load_lights(base)
    photos = {**originals, **{f"ambient6k-{scene}-studio": row["studio"] for scene, row in lighting.items()}}
    out.mkdir()
    fields, feature_records = face_fields(photos, out)
    authors, physical = new_outputs(out, originals, edited, lighting, fields, reverse)
    masks = {name: areas(photo, "portrait") for name, photo in originals.items()}
    for name, group in masks.items():
        if {zone: int(mask.sum()) for zone, mask in group.items()} != prior["pair_registration"][name]["mask_pixels"]:
            raise ValueError(f"Prior measurement mask changed: {name}")
    scored = score_author(out, base, archive, prior, exports, originals, authors, masks)
    physical_scores = score_lights(out, physical, originals, lighting, masks)
    passes = {arm: sum(row["passed"][arm] for row in scored.values()) for arm in (*ARMS, "face", "13")}
    benefits = {arm: {zone: [row["scores"][arm][zone]["mae"] - row["scores"]["face"][zone]["mae"]
                            for row in scored.values()] for zone in REGIONS} for arm in ARMS}
    advance = (passes["face"] >= 4 and all(np.mean(values) >= .5 for arm in ("global", "position")
                                          for values in benefits[arm].values())
               and min(x for values in benefits["global"].values() for x in values) >= -1)
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "driver": digest(Path(__file__)),
                                  "prior": PRIOR_SHA, "depth_results": OLD_RESULTS, "physical_cohort": LIGHTING_RESULT,
                                  "model_sha256": SHA256, "features": feature_records, "controls": checks,
                                  "cases": scored, "physical": physical_scores, "pass_counts": passes,
                                  "benefits_rgb8": benefits, "advance": advance})
    print("passes", passes, "advance", advance, f"{monotonic() - start:.2f}s", flush=True)
    if monotonic() - start > 180:
        raise TimeoutError("One comparison pass exceeded its fixed 180-second budget")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base.absolute(), args.out.absolute(), args.reverse)
