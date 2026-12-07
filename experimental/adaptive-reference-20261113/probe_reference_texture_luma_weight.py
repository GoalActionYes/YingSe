"""Change just reference luma histogram sampling based on local structure."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from probe_cave_face_print_matched_light import score as portrait_score
from probe_contentauth_tone_constrained_replay import LUMA
from probe_display_p3_video import CASES, REGIONS
from probe_known_base_removal import reveal
from probe_reference_toned_monochrome import CHECKPOINT, digest, panel, read, save
from region_histogram import weighted_histogram
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial
from training_checks import finite_output


PROTOCOL = Path(__file__).with_name("reference-texture-luma-weight-protocol.md")
NATIVE_BOXES = Path(__file__).with_name("playraw-shadows-highlights-pair-regions.json")
PACKS = {
    "cave": ("cave-face-print-quarter-light-20261207-a",
             "ca00381790fe058434fb8036d80ef28af0856381a416897fa24abfdebc3e9670"),
    "contrast": ("native-contrast-pivot-20261207-122702-a",
                 "d29c68c194fac3d06901557a9ec9b59531e55823bab3b2353f801efbd92358a9"),
}
STRENGTH = .8


def texture_weight(code_luma):
    box = (7, 7)
    local = cv2.blur(code_luma, box, borderType=cv2.BORDER_REFLECT_101)
    second = cv2.blur(code_luma ** 2, box, borderType=cv2.BORDER_REFLECT_101)
    dispersion = np.sqrt(np.maximum(second - local ** 2, 0))
    return .25 + .75 * np.minimum(dispersion / (local + 8) / .08, 1.)


class Compare:
    def __init__(self, engine, target):
        self.engine, self.target = engine, target
        image = engine.analysis(target)
        self.target_hist = engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](image))
        self.low = engine.api["TF"].resize(image, (64, 64), antialias=True)

    @torch.inference_mode()
    def render(self, reference):
        target, engine = self.target, self.engine
        if np.array_equal(target, reference):
            return {"13": target.copy(), "texture": target.copy()}
        color = engine.api["srgb_to_ycbcr"](engine.analysis(reference))
        plain = engine.api["batch_histogram_1D"](color)
        luma = color[0, 0].cpu().numpy().astype(np.float64) * 255
        weights = texture_weight(luma)
        weighted = plain
        if np.ptp(weights) > 1.e-4:
            w = torch.from_numpy(weights.astype(np.float32))[None, None]
            hist = weighted_histogram(color.cpu(), w).to(engine.device)
            weighted = torch.cat((hist[:, :1], plain[:, 1:]), dim=1)
        assert torch.equal(plain[:, 1:], weighted[:, 1:])
        frames = {}
        for name, reference_hist in (("13", plain), ("texture", weighted)):
            if name == "texture" and torch.equal(plain, weighted):
                frames[name] = frames["13"].copy()
                continue
            grid = engine.api["lowpass"](engine.model.apply_grid(self.low, torch.cat((self.target_hist, reference_hist), 1)))
            finite_output(grid, (1, 13, 8, 16, 16))
            rendered = PreparedSpatial(engine, grid, {}).apply(target)
            frames[name] = finish_spatial(target, rendered, STRENGTH)
        return frames


def controls(engine):
    split = np.zeros((256, 256), float)
    split[:128] = 24
    split[128:] = 170
    weights = texture_weight(split)
    np.testing.assert_allclose(weights[[40, 200], 40], .25, rtol=0, atol=2.e-7)
    assert weights[127, 40] > .25
    target = np.repeat(split[..., None].astype(np.uint8), 3, axis=-1)
    compare = Compare(engine, target)
    flat = compare.render(np.full_like(target, 120))
    np.testing.assert_array_equal(flat["13"], flat["texture"])
    identity = compare.render(target)
    np.testing.assert_array_equal(identity["texture"], target)


def load_pack(base, name):
    ledger_path = base / PACKS[name][0] / "results.json"
    if digest(ledger_path) != PACKS[name][1]:
        raise ValueError(f"Changed prior receipt: {name}")
    report = json.loads(ledger_path.read_bytes())
    return {name: read(ledger_path.parent / name, identity) for name, identity in report["png_sha256"].items()
            if name != "comparison.png"}


def luma_and_chroma(frame, original, zones):
    delta = frame.astype(float) - original
    luma = delta @ LUMA
    chroma = delta - luma[..., None]
    return {zone: {"luma_mae": float(np.abs(luma[mask]).mean()), "chroma_mae": float(np.abs(chroma[mask]).mean())}
            for zone, mask in zones.items()}


def areas(target, boxes):
    masks = {}
    for name, rectangles in boxes.items():
        mask = np.zeros(target.shape[:2], bool)
        for x0, y0, x1, y1 in rectangles:
            mask[y0:y1, x0:x1] = True
        masks[name] = mask
    return masks


def compare_cave(engine, images, reverse):
    grades, output = {}, {}
    for name in sorted(CASES, reverse=reverse):
        target = images[f"{name}-original.png"]
        ideal = images[f"{name}-digital-desired.png"]
        ref = Compare(engine, target)
        corners = CASES[name][2]
        fixed = areas(target, {zone: [rect] for zone, rect in zip(REGIONS, corners, strict=True)})
        rendered = {}
        for frame in ("full", "crop"):
            variants = {}
            for state in sorted(("D65", "A", "digital"), reverse=reverse):
                photo = images[f"reference-{state}.png"]
                variants[state] = ref.render(photo if frame == "full" else photo[216:])
                if frame == "full":
                    old = "A-relit" if state == "A" else state
                    np.testing.assert_array_equal(variants[state]["13"], images[f"{name}-{old}.png"])
            rendered[frame] = variants
        scores = {}
        for arm in ("13", "texture"):
            frames = {key: item[arm] for key, item in rendered["full"].items()}
            metrics = portrait_score(target, frames, ideal, corners)
            metrics["neutral_components"] = luma_and_chroma(frames["D65"], target, fixed)
            metrics["framing_mae"] = {
                state: float(np.abs(item[arm].astype(np.int16) - rendered["crop"][state][arm]).mean())
                for state, item in rendered["full"].items()
            }
            scores[arm] = metrics
        before, after = (scores[key]["neutral_components"] for key in ("13", "texture"))
        reduction = all(after[zone]["luma_mae"] <= .75 * old["luma_mae"]
                        and old["luma_mae"] - after[zone]["luma_mae"] >= 3
                        and after[zone]["chroma_mae"] <= old["chroma_mae"] + 1 for zone, old in before.items())
        grades[name] = {"arms": scores, "passes": reduction and scores["texture"]["passes"]}
        for frame, variants in rendered.items():
            for state, arms in variants.items():
                refs = images[f"reference-{state}.png"]
                output[f"{name} {frame} {state}"] = {"target": target, "reference": refs if frame == "full" else refs[216:], **arms}
    return grades, output


def contrast_scores(engine, images, reverse):
    if digest(NATIVE_BOXES) != "5bfa7e484b4be409e7a85eadb331c388541bf4c359d614cb8f0a88d6f9cf94ac":
        raise ValueError("Frozen author measurement regions changed")
    bounds = json.loads(NATIVE_BOXES.read_bytes())
    result, output = {}, {}
    for name in sorted(bounds, reverse=reverse):
        other = "hill" if name == "wedding" else "wedding"
        subject = images[f"{name}-off.png"]
        ideal = images[f"{name}-expected.png"]
        compare = Compare(engine, subject)
        off, on = (compare.render(images[f"{other}-{state}.png"]) for state in ("off", "on"))
        np.testing.assert_array_equal(on["13"], images[f"{name}-two-images.png"])
        masks = areas(subject, bounds[name])
        measures = {}
        for arm, frame in on.items():
            differences = {}
            for zone, mask in masks.items():
                delta = frame[mask].astype(float) - off[arm][mask]
                desired = ideal[mask].astype(float) - subject[mask]
                projection = float(np.vdot(delta, desired)/np.vdot(desired, desired)) if np.abs(desired).mean() >= 3 else None
                differences[zone] = {
                    "off_mae": float(np.abs(off[arm][mask].astype(float) - subject[mask]).mean()),
                    "on_mae": float(np.abs(frame[mask].astype(float) - ideal[mask]).mean()),
                    "projection": projection,
                }
            endpoints = reveal(subject, frame)
            passed = all(max(row["off_mae"], row["on_mae"]) <= 3
                         and (row["projection"] is None or .75 <= row["projection"] <= 1.25)
                         for row in differences.values()) and endpoints <= .01
            measures[arm] = {"zones": differences, "endpoints": endpoints, "passes": passed}
        result[name] = measures
        output[f"{name} author contrast"] = {"target": subject, "reference": images[f"{other}-on.png"], **on, "expected": ideal}
        output[f"{name} author off"] = {"target": subject, "reference": images[f"{other}-off.png"], **off}
    return result, output


def run(base, out, reverse):
    started = monotonic()
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Baseline checkpoint changed")
    controls(engine)
    out.mkdir()
    cave, boards = compare_cave(engine, load_pack(base, "cave"), reverse)
    labels, controls_boards = contrast_scores(engine, load_pack(base, "contrast"), reverse)
    boards.update(controls_boards)
    for name, views in sorted(boards.items()):
        for label, snapshot in views.items():
            if label in ("13", "texture"):
                save(out / f"{name.replace(' ', '-')}-{label}.png", snapshot)
    selected = [f"{name} {framing} {state}" for name in sorted(CASES)
                for framing in ("full", "crop") for state in ("D65", "digital")]
    panel(out / "cave-comparison.png", {label: boards[label] for label in selected}, columns=4)
    panel(out / "author-comparison.png", {k: v for k, v in sorted(controls_boards.items()) if k.endswith("contrast")})
    eligible = all(row["passes"] for row in cave.values()) and all(row["texture"]["passes"] for row in labels.values())
    document = {"protocol_sha256": digest(PROTOCOL), "input_receipts": PACKS,
                "checkpoint": CHECKPOINT, "cave": cave, "contrast": labels, "eligible": eligible,
                "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Structure-weighted luma exceeded its budget")
    (out / "results.json").write_text(json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print("Joint development pass:", eligible, f"after {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
