"""Compare color-only residuals with and without an external model's self reconstruction."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch
from torch.nn import functional as F

from dense_anchors import guided_upsample
from probe_ordinary_local_response import (
    MANIFEST_SHA, PRESERVATION, REPID, REPID_MASKS, STRENGTH, admit, checked_json, checked_record,
    checked_rgb, digest, finish_spatial, inputs, json_to, panel, passed_image, regions, save,
)
from score_dgpst_author_portrait import CASES, NEGATIVE, native_source, relative_grade
from segment import Segmenter


PROTOCOL = Path(__file__).with_name("dgpst-self-calibrated-color-protocol.md")
ARCHIVE = "dgpst-author-preflight-20261206"
ACTUAL_SCORE = Path(__file__).resolve().parents[2] / "docs/research/2026-12-06-dgpst-portrait-screen-evidence.json"
SELF_CASES = {"gallery/298": "same-298", "gallery/401": "self-401",
              "repid/0804": "self-repid-0804", "repid/1831": "self-repid-1831"}
METHODS = ("direct_delta", "self_subtracted")
GRID = (24, 24)


def from_rgb(image):
    return torch.from_numpy(image.copy()).permute(2, 0, 1)[None].float() / 255


def native_original(original, native_shape):
    image = Image.fromarray(original)
    width, height = image.size
    scale = 512 / min(width, height)
    image = image.resize((round(width * scale), round(height * scale)), Image.Resampling.BICUBIC)
    stride_shape = tuple(round(size / 16) * 16 for size in image.size)
    if stride_shape != image.size:
        image = image.resize(stride_shape, Image.Resampling.BICUBIC)
    result = np.array(image)
    if result.shape != native_shape:
        raise ValueError("Native reconstruction and author input have different dimensions")
    return result


@torch.inference_mode()
def render(original, crossed, support):
    if crossed.shape != support.shape:
        raise ValueError("Native reference and counterfactual must have same shape")
    original_tensor = from_rgb(original)
    difference = from_rgb(crossed) - from_rgb(support)
    grid = F.adaptive_avg_pool2d(difference, GRID)
    delta = guided_upsample(original_tensor, grid)
    pixels = original_tensor + STRENGTH * delta
    clipped = float(((pixels < 0) | (pixels > 1)).float().mean())
    output = np.rint(pixels.clamp(0, 1)[0].permute(1, 2, 0).numpy() * 255).astype(np.uint8)
    return output, {"clipped_fraction": clipped, "coarse_average_abs_rgb8": float(grid.abs().mean() * 255)}


def scene_key(key):
    return key if key.startswith("gallery/") else "/".join(key.split("/")[:2])


def generate(base, archive, out, frozen_receipts, order):
    saved, self_tests = {}, {}
    for key, original, old, proofs in inputs(base, order):
        identity = proofs["original"]
        paired, pair_receipt = native_source(archive / CASES[key], identity, proofs["reference"])
        if frozen_receipts[key] != pair_receipt:
            raise ValueError(f"Previous candidate identity changed: {key}")
        self_native, receipt = native_source(archive / SELF_CASES[scene_key(key)], identity, identity)
        if receipt["asset_sha256"] != pair_receipt["asset_sha256"]:
            raise ValueError(f"The two generators disagree: {key}")
        control = native_original(original, paired.shape)
        if paired.shape != self_native.shape:
            raise ValueError(f"Self reconstruction dimension differs: {key}")
        if scene_key(key) not in self_tests:
            same, _ = render(original, self_native, self_native)
            np.testing.assert_array_equal(same, original)
            diagnostic, _ = render(original, self_native, control)
            folder = out / "identity" / scene_key(key)
            folder.mkdir(parents=True)
            self_tests[scene_key(key)] = {
                "source": identity, "native": receipt["native_sha256"],
                "self_subtracted_sha256": save(folder / "self-subtracted.png", same),
                "direct_delta_sha256": save(folder / "direct-delta.png", diagnostic),
                "direct_delta_mae": float(np.abs(diagnostic.astype(np.int16) - original).mean()),
            }
        result = {name: render(original, paired, anchor)
                  for name, anchor in zip(METHODS, (control, self_native), strict=True)}
        folder = out / key
        folder.mkdir(parents=True)
        frames = {name: version["on"] for name, version in old.items()}
        frames.update({name: version[0] for name, version in result.items()})
        saved[key] = {"facts": proofs, "cross_sha256": pair_receipt["native_sha256"],
                      "self_sha256": receipt["native_sha256"], "original": save(folder / "original.png", original),
                      "outputs": {name: save(folder / f"{name}.png", data) for name, data in frames.items()},
                      "diagnostics": {name: measures for name, (_, measures) in result.items()}}
    json_to(out / "predictions.json", {"cases": dict(sorted(saved.items())), "identity": dict(sorted(self_tests.items()))})
    return saved, self_tests


def evaluate(base, out, records, old_report):
    gallery = base / "sage-gallery-source-20261205"
    manifest = {row["file"]: row["sha256"] for row in checked_json(gallery / "manifest.json", MANIFEST_SHA)}
    repid = checked_record(base, "repid_report")["pairs"]
    segmenter = Segmenter()
    scores, figures = {}, {}
    try:
        for key, record in sorted(records.items()):
            folder = out / key
            original = checked_rgb(folder / "original.png", record["original"])
            photos = {name: checked_rgb(folder / f"{name}.png", sha) for name, sha in record["outputs"].items()}
            group, case = key.split("/", 1)
            masks, wanted = reference_for_score(base, gallery, manifest, repid, segmenter, group, case, original)
            results = {name: relative_grade(image, original, wanted, masks, group == "gallery")
                       for name, image in photos.items()}
            for name in ("stable", "13"):
                if results[name] != old_report["cases"][key]["scores"][name]:
                    raise ValueError(f"Expected the same archived baseline scores: {key}")
            geometry = {}
            for name in METHODS:
                report, accepted = admit(original, photos[name])
                geometry[name] = {**report, "accepted": accepted}
            existing, candidate = (results[name]["regions"] for name in ("13", "self_subtracted"))
            lost = sorted(zone for zone, score in existing.items() if passed_image({zone: score})
                          and not passed_image({zone: candidate[zone]}))
            regressions = {zone: candidate[zone]["mae"] - existing[zone]["mae"] for zone in sorted(PRESERVATION & existing.keys())
                           if existing[zone]["available"] and candidate[zone]["mae"] - existing[zone]["mae"] >= 1}
            scores[key] = {"scores": results, "geometry": geometry, "lost": lost, "regressed": regressions}
            figures[key] = {"original": original, "13": photos["13"],
                            "direct delta": photos["direct_delta"], "subtract same-image": photos["self_subtracted"],
                            "author target": wanted}
    finally:
        segmenter.close()
    picture_sha = panel(out / "compare.png", figures)
    return scores, picture_sha


def reference_for_score(base, gallery, manifest, repid, segmenter, group, case, original):
    if group == "gallery":
        filename = f"{case}_result.jpg"
        grade = checked_rgb(gallery / filename, manifest[filename])
        if not admit(original, grade)[1]:
            raise ValueError(f"The frozen gallery truth is unaligned: {case}")
        masks = {zone: value for zone, value in regions(segmenter, original).items() if zone in ("whole", "face", "pale")}
        return masks, finish_spatial(original, grade, STRENGTH)
    subject, phase = case.split("/")
    folder = base / REPID / subject
    wanted = original if phase == "original" else checked_rgb(folder / "desired.png", repid[subject]["files"]["desired"])
    mask_file = folder / "areas.npz"
    if digest(mask_file) != REPID_MASKS[subject]:
        raise ValueError(f"Scoring regions changed: {case}")
    with np.load(mask_file, allow_pickle=False) as data:
        masks = dict(data)
    return masks, wanted


def run(base, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    archive = base / ARCHIVE
    stored = json.loads(ACTUAL_SCORE.read_bytes())
    archived = checked_json(archive / "final-score-a" / "scores.json", stored["verification"]["registered_score_sha256"])
    out.mkdir()
    order = sorted(CASES, reverse=reverse)
    frozen_receipts = {key: row["native"] for key, row in archived["cases"].items() if key in CASES}
    predictions, identities = generate(base, archive, out, frozen_receipts, order)
    records, board = evaluate(base, out, predictions, archived)
    passed = {name: [key for key, row in records.items() if row["scores"][name]["joint"]
                     and (name not in METHODS or row["geometry"][name]["accepted"])]
              for name in ("stable", "13", *METHODS)}
    novel = sorted(set(passed["self_subtracted"]).difference(passed["13"], passed["direct_delta"]))
    issues = [name for name, row in records.items() if row["lost"] or row["regressed"]]
    eligible = (len(novel) >= 2 and any(key.startswith("repid/") and key not in NEGATIVE for key in novel)
                and not issues and all(key in passed["self_subtracted"] for key in NEGATIVE))
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError("Synthesis exceeded the frozen budget")
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "driver": digest(Path(__file__)),
                                    "input_report": stored["verification"]["registered_score_sha256"],
                                    "predictions": digest(out / "predictions.json"),
                                    "identity": dict(sorted(identities.items())), "cases": records, "passes": passed,
                                    "advance": eligible, "new_cases": novel, "issues": issues, "board": board})
    print(passed, novel, issues, eligible, round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
