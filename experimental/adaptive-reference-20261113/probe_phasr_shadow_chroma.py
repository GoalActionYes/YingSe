"""Measure how PhaSR's chromatic residual varies across its local brightening."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_intrinsic_prior import digest, to_linear
from probe_intrinsic_warm_edit_separation import ENCODINGS, GROUPS, STATES, calibrate, log_rb


RECEIPT_SHA = "c47015e20fd7111044d4f514f397b5d9399f37fe79d8ede6a198ccaf29b3cfb3"
PROTOCOL = Path(__file__).with_name("phasr-shadow-chroma-protocol.md")
METHOD = "shadow_chroma"
LUMA = np.array([.2126, .7152, .0722])
BINS = np.array([.03125, .0625, .125, .25, .5])


def measure(pixels, restored):
    if pixels.shape != restored.shape or not np.isfinite(restored).all():
        raise ValueError("Restored RGB must match the source dimensions and be finite")
    normal = ((pixels >= 16) & (pixels <= 239)).all(axis=-1)
    valid = normal & ((restored >= 16 / 255) & (restored <= 239 / 255)).all(axis=-1)
    count = int(valid.sum())
    total = int(normal.sum())
    coverage = count / total if total else 0.
    source_linear = to_linear(pixels[valid].astype(np.float64) / 255)
    restored_linear = to_linear(restored[valid].astype(np.float64))
    restored_luma = restored_linear @ LUMA
    gain = restored_luma / (source_linear @ LUMA)
    frozen_bins = np.digitize(restored_luma, BINS)
    high = gain >= 1.25
    low = (gain >= 1 / 1.1) & (gain <= 1.1)
    residual = log_rb(source_linear) - log_rb(restored_linear)
    evaluated = []
    for band in range(len(BINS) + 1):
        high_band = (frozen_bins == band) & high
        low_band = (frozen_bins == band) & low
        n_high = int(high_band.sum())
        n_low = int(low_band.sum())
        difference = None
        if min(n_high, n_low) >= 64:
            difference = float(np.median(residual[low_band]) - np.median(residual[high_band]))
        evaluated.append({"high": n_high, "low": n_low, "difference": difference})
    differences = [row["difference"] for row in evaluated if row["difference"] is not None]
    score = float(np.median(differences)) if count >= 256 and coverage >= .5 and len(differences) >= 2 else None

    marks = np.zeros_like(pixels)
    marked = np.zeros((count, 3), dtype=np.uint8)
    marked[high] = [230, 165, 64]
    marked[low] = [77, 189, 231]
    marks[valid] = marked
    return {"scores": {METHOD: score}, "valid_pixels": count, "coverage": coverage, "bands": evaluated}, marks


def classification(records):
    held_results = {}
    for held, training in zip(GROUPS, GROUPS[::-1], strict=True):
        setup = calibrate(records[training]["png"], METHOD)
        threshold = setup["threshold"]
        found = {}
        for encoding in ENCODINGS:
            found[encoding] = {}
            for state in STATES:
                score = records[held][encoding][state]["scores"][METHOD]
                edited = None if threshold is None or score is None else score >= threshold
                found[encoding][state] = {"predicted_edit": edited, "correct": edited == state.endswith("-on")}
        held_results[held] = {**setup, "evaluation": found}
    decisions = [row for split in held_results.values() for enc in split["evaluation"].values() for row in enc.values()]
    return {"split": held_results, "correct": sum(row["correct"] for row in decisions),
            "classified": sum(row["predicted_edit"] is not None for row in decisions), "tested": len(decisions)}


def run(prior, output, reverse):
    start = monotonic()
    receipt = prior / "results.json"
    if digest(receipt) != RECEIPT_SHA:
        raise ValueError("The prior receipt has changed")
    previous = json.loads(receipt.read_bytes())
    output.mkdir()
    rows = {group: {encoding: {} for encoding in ENCODINGS} for group in GROUPS}
    tasks = [(group, encoding, state) for group in GROUPS for encoding in ENCODINGS for state in STATES]
    if reverse:
        tasks.reverse()
    for group, encoding, state in tasks:
        source = prior / group / encoding / state
        old = previous["outputs"][group][encoding][state]
        hashes = {name: digest(source / name) for name in ("source.png", "restored.npy")}
        if hashes != {name: old["sha256"][name] for name in hashes}:
            raise ValueError(f"Invalid prior file in {source}")
        with Image.open(source / "source.png") as image:
            if image.mode != "RGB":
                raise ValueError("Expected RGB source")
            pixels = np.array(image)
        restored = np.load(source / "restored.npy", allow_pickle=False)
        current, marks = measure(pixels, restored)
        path = output / f"{group}-{encoding}-{state}.png"
        Image.fromarray(np.concatenate((pixels, np.rint(restored * 255).astype(np.uint8), marks), axis=1)).save(path)
        rows[group][encoding][state] = {**current, "old_scores": old["scores"],
                                       "input_sha256": hashes, "panel_sha256": digest(path)}
        if monotonic() - start > 30:
            raise TimeoutError("Fixed analysis time budget exceeded")
    decisions = classification(rows)
    previous_correct = previous["classification"]["restored"]["correct"]
    report = {
        "protocol_sha256": digest(PROTOCOL),
        "script_sha256": digest(Path(__file__)),
        "prior_sha256": RECEIPT_SHA,
        "results": rows,
        "classification": decisions,
        "prior_correct": previous_correct,
        "admit_to_color_transfer_test": decisions["correct"] == decisions["tested"] > previous_correct,
    }
    (output / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    print(f"{monotonic() - start:.2f}s; {decisions['correct']}/{decisions['tested']} correct; "
          f"{decisions['classified']} classified")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
