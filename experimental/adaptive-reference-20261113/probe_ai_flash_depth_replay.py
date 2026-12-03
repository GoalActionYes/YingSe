"""Measure transfer of a paired flash-look edit with global, position and depth fits."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_lutbench_shared_look_coverage import measure
from probe_multilum_depth_lateral_cue import CODE_REV, WEIGHT_SHA, load_model
from probe_signature_portrait_opposed_grades import passed_image
from probe_fuji_classic_chrome import areas
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


INTAKE_SHA = "6a00cec72017461a9bcd8de9882eec66e0a697355ebb90ce8d373eba79668310"
EXPORT_SHA = "ae3f7f0c8072062dfaf4458336c89a92c7ec27f644e24490f58100cc7af858d2"
PRIOR_SHA = "320022fc33066230ecbcf15468e365f1b4fc768933cc3131ed59b3fa1e76f6b9"
PROTOCOL = Path(__file__).with_name("ai-flash-depth-replay-protocol.md")
ARMS = ("global", "position", "depth")
DIRECTIONS = {
    "0001": "0120", "0120": "0001", "0240": "0360", "0360": "0240", "0480": "0600", "0600": "0480",
}
REGIONS = ("face_skin", "bright_neutral")


def normalize(field):
    low, high = np.quantile(field, (.10, .90))
    if not np.isfinite(field).all() or high <= low:
        raise ValueError("Nonfinite or constant spatial cue")
    return np.clip((field.astype(np.float64) - low) / (high - low), 0, 1) - .5


def position(shape):
    height, width = shape[:2]
    y, x = np.ogrid[:height, :width]
    return normalize(-np.hypot((x + .5) * 2 / width - 1, (y + .5) * 2 / height - 1))


def design(rgb, field):
    basis = np.concatenate((np.ones((*rgb.shape[:-1], 1)), rgb / 255.), axis=-1)
    return basis if field is None else np.concatenate((basis, basis * field[..., None]), axis=-1)


def fit(before, after, field):
    y, x = np.mgrid[:before.shape[0]:4, :before.shape[1]:4]
    keep = (y // 16 + x // 16) % 2 == 0
    cue = None if field is None else field[y, x]
    basis = design(before[y, x], cue)
    change = after[y, x].astype(float) - before[y, x]
    coefficients, _, rank, singular = np.linalg.lstsq(basis[keep], change[keep], rcond=None)
    condition = float(singular[0] / singular[-1]) if singular[-1] > 0 else None
    report = {"fit_pixels": int(keep.sum()), "held_pixels": int((~keep).sum()), "rank": int(rank),
              "condition": condition, "held_rgb8_mae": None, "coefficients": None}
    if rank != basis.shape[-1] or condition is None or condition > 1e5:
        return None, report
    report["held_rgb8_mae"] = float(np.abs(basis[~keep] @ coefficients - change[~keep]).mean())
    report["coefficients"] = coefficients.tolist()
    return coefficients, report


def apply(rgb, field, coefficients):
    if coefficients is None:
        return rgb.copy()
    change = design(rgb, field) @ coefficients
    adjusted = np.rint(rgb + change).clip(0, 255).astype(np.uint8)
    return finish_spatial(rgb, adjusted, STRENGTH)


def analytic_check():
    rng = np.random.default_rng(20261204)
    picture = rng.integers(32, 210, size=(128, 144, 3), dtype=np.uint8)
    field = np.broadcast_to(np.linspace(-.5, .5, 144), picture.shape[:2])
    authored = picture + np.rint((field + .5) * 30 + 4).astype(np.uint8)[..., None]
    tests = {}
    for name, desired in (("identity", picture), ("global", picture + 11), ("depth", authored)):
        expected = finish_spatial(picture, desired, STRENGTH)
        arms = {}
        for key, cue in (("global", None), ("depth", field)):
            coefficients, report = fit(picture, desired, cue)
            if report["coefficients"] is None:
                raise AssertionError("Analytic fixture must be full rank")
            result = apply(picture, cue, coefficients)
            arms[key] = float(np.abs(result.astype(float) - expected).mean())
            if name != "depth":
                np.testing.assert_array_equal(result, expected)
        if name == "depth" and (arms["depth"] > .35 or arms["global"] < 3):
            raise AssertionError("Analytic depth cue control failed")
        tests[name] = arms
    return tests


@torch.inference_mode()
def cues(model, out, frames):
    fields = {}
    files = {}
    for name, original in sorted(frames.items()):
        raw = model.infer_image(np.ascontiguousarray(original[..., ::-1]), input_size=392)
        if raw.shape != original.shape[:2]:
            raise ValueError(f"Incorrect depth shape for {name}")
        depth = normalize(raw)
        fields[name] = {"global": None, "position": position(original.shape), "depth": depth}
        image = Image.fromarray(np.rint((depth + .5) * 65535).astype(np.uint16))
        path = out / f"{name}-geometry.png"
        image.save(path)
        files[name] = digest(path)
        print("depth", name, flush=True)
    return fields, files


def outputs(source, out, frames, fields, inputs, exports, reverse):
    receipt = {}
    identities = {}
    order = sorted(DIRECTIONS, reverse=reverse)
    for name in order:
        reference = DIRECTIONS[name]
        target = frames[name]
        before = frames[reference]
        after = checked_rgb(source / f"{reference}-on.jpg", inputs["photos"][reference]["on"]["sha256"])
        ids, fits = {}, {}
        for arm in ARMS:
            ref_field, target_field = fields[reference][arm], fields[name][arm]
            zero, _ = fit(before, before, ref_field)
            same, _ = fit(target, target, target_field)
            zero_output = apply(target, target_field, zero)
            same_output = apply(target, target_field, same)
            np.testing.assert_array_equal(zero_output, target)
            np.testing.assert_array_equal(same_output, target)
            ids[arm + "_off"] = save(out / f"{name}-{arm}-off.png", zero_output)
            coeff, fits[arm] = fit(before, after, ref_field)
            ids[arm] = save(out / f"{name}-{arm}.png", apply(target, target_field, coeff))
        identities[name] = exports["13"]["targets"][name]
        receipt[name] = {"reference": reference, "files": ids, "fit": fits}
    json_to(out / "renders.json", dict(sorted(receipt.items())))
    return receipt, identities


def score_outputs(archive, out, frames, renders, identities, exports, prior):
    results = {}
    for name, row in sorted(renders.items()):
        original = frames[name]
        identity = identities[name]
        baseline = exports["13"]["outputs"][name]["on"]
        previous = read_export(archive / "13" / "cases" / name / "on.png", baseline["output"], original.shape)
        expected = read_export(archive / f"{name}-expected-80.png",
                               prior["results"][name]["scores"]["expected_80_sha256"], original.shape)
        masks = areas(original, "portrait")
        for zone, mask in masks.items():
            if int(mask.sum()) != prior["pair_registration"][name]["mask_pixels"][zone]:
                raise ValueError(f"Expected archived measurement area: {name}/{zone}")
        decoded = {arm: read_export(out / f"{name}-{arm}.png", row["files"][arm], original.shape) for arm in ARMS}
        for arm in ARMS:
            off = read_export(out / f"{name}-{arm}-off.png", row["files"][arm + "_off"], original.shape)
            np.testing.assert_array_equal(off, original)
        all_arms = {**decoded, "13": previous}
        scores = {arm: {zone: measure(output, original, expected, mask) for zone, mask in masks.items()}
                  for arm, output in all_arms.items()}
        passed = {arm: passed_image(scores[arm]) and row["fit"][arm]["coefficients"] is not None for arm in ARMS}
        board = panel(out / f"{name}-compare.png", {
            "reference": {"target": original, "13": previous, "global": decoded["global"], "position": decoded["position"],
                          "depth": decoded["depth"]},
            "expected": {"80% authored": expected},
        })
        results[name] = {"before_sha256": identity, "scores": scores, "passed": passed, "board": board}
    return results


def run(base, assets, out, reverse):
    start = monotonic()
    torch.set_num_threads(2)
    test = analytic_check()
    source = base / "ai-flash-portrait-source-v1"
    archive = base / "ai-flash-portrait-a"
    intake = checked_json(source / "intake.json", INTAKE_SHA)
    exports = checked_json(archive / "exports.json", EXPORT_SHA)
    prior = checked_json(archive / "results.json", PRIOR_SHA)
    if set(prior["results"]) != set(DIRECTIONS) or prior["strength"] != STRENGTH:
        raise ValueError("Unexpected prior execution identity")
    frames = {name: checked_rgb(archive / "inputs" / f"{name}-off.png", exports["13"]["targets"][name])
              for name in sorted(DIRECTIONS)}
    out.mkdir()
    model = load_model(assets)
    fields, depth_sha = cues(model, out, frames)
    del model
    torch.cuda.empty_cache()
    rendered, identities = outputs(source, out, frames, fields, intake, exports, reverse)
    scored = score_outputs(archive, out, frames, rendered, identities, exports, prior)
    passes = {arm: sum(row["passed"][arm] for row in scored.values()) for arm in ARMS}
    benefits = {
        control: {zone: [item["scores"][control][zone]["mae"] - item["scores"]["depth"][zone]["mae"]
                         for item in scored.values()] for zone in REGIONS}
        for control in ("global", "position")
    }
    advance = (passes["depth"] >= 4 and all(np.mean(values) >= .5 for result in benefits.values()
                                          for values in result.values())
               and min(value for values in benefits["global"].values() for value in values) >= -1)
    if monotonic() - start > 180:
        raise TimeoutError("One comparison pass exceeded its fixed 180-second budget")
    json_to(out / "results.json", {"controls": test, "protocol_sha256": digest(PROTOCOL),
                                  "driver_sha256": digest(Path(__file__)), "prior": PRIOR_SHA,
                                  "depth": {"revision": CODE_REV, "weights": WEIGHT_SHA, "preview_sha256": depth_sha},
                                  "passes": passes, "improvements_rgb8": benefits, "advance": advance, "cases": scored})
    print("passes", passes, "advance", advance, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.assets.absolute(), args.output.absolute(), args.reverse)
