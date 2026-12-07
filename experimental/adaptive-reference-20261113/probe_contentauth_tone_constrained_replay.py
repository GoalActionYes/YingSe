"""Compare full-RGB and luminance-constrained replays of a recorded tonal edit."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.optimize import isotonic_regression

from probe_cl3an_real_light_global_fit import encode, linearize
from probe_commons_authored_portrait_replay import regions
from probe_known_base_removal import reveal
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from segment import Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("contentauth-tone-constrained-replay-protocol.md")
RECEIPT = "74185180a321b694f3306aa6e656ad7c0b74568190cbff651036555ddee95e98"
IDENTITIES = {
    "gros": "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2",
    "linus": "a286f13c8459c7898aad01980c4d4361e6adef0ba2f6d9752d6c0ba988763b34",
    "off": "a36f1e53a8e0e898b916ab5459e9f269744c3fbb29e22532cedb37ed70cfc606",
    "on": "586e019e05cc9d76327388fa274969e1ffd005e1bb030223209c0a1eb4331e45",
    "parent": "59c35a779deebf87571de0cd461a92bdf57a40d932eb4cb9b878a31a411be4c1",
}
LUMA = np.array((.2126, .7152, .0722))
STRENGTH = .8


def linear(rgb):
    return linearize(rgb.astype(float) / 255)


def checker(shape):
    y, x = np.indices(shape[:2])
    return ((x // 16) + (y // 16)) % 2 == 0


def fit(before, after, train):
    if before.shape != after.shape:
        raise ValueError("Expected a common, registered geometry")
    if np.array_equal(before, after):
        return np.array([0., 1.]), np.array([0., 1.])
    x = (linear(before) @ LUMA)[train]
    y = (linear(after) @ LUMA)[train]
    bins = np.minimum(63, (64 * encode(x)).astype(int))
    values = []
    for label, count in enumerate(np.bincount(bins, minlength=64)):
        if count < 16:
            continue
        mask = bins == label
        source = np.median(x[mask])
        if source > 0:
            values.append((source, np.median(y[mask]), int(count)))
    if len(values) < 2:
        raise ValueError("Insufficient supported brightness bins")
    x, y, weights = np.array(values).T
    return x, isotonic_regression(y, weights=weights).x


def render(target, curve):
    source = linear(target)
    x, values = curve
    brightness = source @ LUMA
    desired = np.interp(brightness, x, values)
    low_gain = values[0] / x[0] if x[0] else 1.
    high_gain = values[-1] / x[-1]
    desired = np.where(brightness < x[0], brightness * low_gain, desired)
    desired = np.where(brightness > x[-1], brightness * high_gain, desired)
    gain = np.divide(desired, brightness, out=np.ones_like(brightness), where=brightness > 0)
    peak = source.max(axis=-1)
    limit = np.divide(1., peak, out=np.full_like(peak, np.inf), where=peak > 0)
    limited = gain > limit
    color = np.minimum(gain, limit)[..., None] * source
    return np.rint(255 * encode(color)).astype(np.uint8), float(limited.mean())


def exposure_control():
    rng = np.random.default_rng(16291)
    before = rng.integers(20, 193, size=(160, 192, 3), dtype=np.uint8)
    intended = np.rint(255 * encode(linear(before) * 1.3)).astype(np.uint8)
    train = checker(before.shape)
    identity, _ = render(before, fit(before, before, train))
    np.testing.assert_array_equal(identity, before)
    result, _ = render(before, fit(before, intended, train))
    changed = result.astype(float)[~train] - before[~train]
    expected = intended.astype(float)[~train] - before[~train]
    error = float(np.abs(changed - expected).mean())
    response = float(np.sum(changed * expected) / np.sum(expected ** 2))
    endpoints = reveal(before, result)
    return {"rgb8_mae": error, "response": response, "new_endpoints": endpoints,
            "passed": error <= 3 and .75 <= response <= 1.25 and endpoints <= .01}


def reference_score(before, after, result, test):
    reference_y = 255 * encode(linear(after) @ LUMA)
    current_y = 255 * encode(linear(result) @ LUMA)
    baseline_y = 255 * encode(linear(before) @ LUMA)
    expected = (reference_y - baseline_y)[test]
    observed = (current_y - baseline_y)[test]
    valid = np.abs(expected) >= 3
    amplitude = float(observed[valid] @ expected[valid] / (expected[valid] @ expected[valid]))
    return {"holdout_luma_mae": float(np.abs((current_y - reference_y)[test]).mean()),
            "holdout_rgb8_mae": float(np.abs((result.astype(np.int16) - after)[test]).mean()),
            "significant_tone_pixels": int(valid.sum()), "tone_response": amplitude}


def red_blue_ratio(frame):
    pixels = linear(frame)
    total = pixels.sum(axis=-1)
    return 255 * np.divide(pixels[..., 0] - pixels[..., 2], total, out=np.zeros(total.shape), where=total > 0)


def score_pair(target, before, preview, masks):
    output = {}
    difference = np.abs(before.astype(np.int16) - preview)
    ratios = red_blue_ratio(target)
    responses = {
        key: {"luma": (frame.astype(float) - target) @ LUMA,
              "chroma": np.abs(red_blue_ratio(frame) - ratios), "new_endpoints": reveal(target, frame)}
        for key, frame in (("earlier", before), ("parent", preview))
    }
    for zone in ("whole", "face", "pale"):
        mask = masks[zone]
        if mask.sum() < 256:
            raise ValueError(f"Historical portrait zone is unavailable: {zone}")
        output[zone] = {"pixels": int(mask.sum()), "replay_mae": float(difference[mask].mean()),
                        "replay_p95": float(np.percentile(difference[mask].mean(axis=-1), 95)),
                        "arms": {key: {"luma_delta": float(np.median(row["luma"][mask])),
                                       "red_blue_ratio_mae": float(row["chroma"][mask].mean())}
                                 for key, row in responses.items()}}
    return {"zones": output, "new_endpoints": {key: row["new_endpoints"] for key, row in responses.items()}}


def run(base, out, reverse):
    started = monotonic()
    old = base / "contentauth-real-edit-20261205-checked-b"
    source = base / "contentauth-real-photo-intake-20261205"
    receipt = old / "results.json"
    if digest(receipt) != RECEIPT:
        raise ValueError("Historical C2PA evidence changed")
    history = json.loads(receipt.read_bytes())
    if not history["used_offline_preview"] or history["automatic_admission"]:
        raise ValueError("Expected the untrusted, offline-only parent comparison")
    images = {name: checked_rgb(old / "inputs" / f"{name}.png", checksum) for name, checksum in IDENTITIES.items()}
    # Use the same decoder and dimensions as the frozen full-RGB fit, not a resized output from the workbench.
    from probe_reference_signed_parent import decode
    size = tuple(history["parent_check"]["size"])
    originals = {}
    for role, name in (("earlier", "crater-lake.jpeg"), ("on", "crater-lake-cr.jpg")):
        path = source / name
        if digest(path) != history["files"][name]:
            raise ValueError(f"Unexpected published asset {name}")
        originals[role] = decode(path.read_bytes(), size)
    originals["parent"] = images["parent"]
    train = checker(originals["on"].shape)
    control = exposure_control()
    curves = {}
    reference = {}
    out.mkdir()
    for role in ("earlier", "parent")[::(-1 if reverse else 1)]:
        frame = originals[role]
        curves[role] = fit(frame, originals["on"], train)
        rendered, fraction = render(frame, curves[role])
        path = out / f"ref-{role}.png"
        rendered = checked_rgb(path, save(path, rendered))
        reference[role] = {**reference_score(frame, originals["on"], rendered, ~train), "gamut_limited": fraction}
    scores, views = {}, {}
    segmenter = Segmenter()
    try:
        for name in sorted(history["exports"], reverse=reverse):
            target = images[name]
            old_frames = {role: checked_rgb(old / f"{name}-{role}.png", history["exports"][name]["estimated"][role])
                          for role in curves}
            results, support = {}, {}
            for role, curve in curves.items():
                output, support[role] = render(target, curve)
                frame = finish_spatial(target, output, STRENGTH)
                path = out / f"{name}-{role}.png"
                results[role] = checked_rgb(path, save(path, frame))
            masks = regions(segmenter, target)
            scores[name] = {"former": score_pair(target, old_frames["earlier"], old_frames["parent"], masks),
                            "constrained": score_pair(target, results["earlier"], results["parent"], masks),
                            "gamut_limited": support}
            views[name] = {"target": target, "RGB earlier": old_frames["earlier"], "RGB preview": old_frames["parent"],
                           "tone earlier": results["earlier"], "tone preview": results["parent"]}
    finally:
        segmenter.close()
    panel(out / "compare.png", dict(sorted(views.items())))
    eligible = (control["passed"] and all(row["holdout_luma_mae"] <= 3 and .75 <= row["tone_response"] <= 1.25
                                         for row in reference.values())
                and all(row["constrained"]["zones"][zone]["replay_mae"] <= 1
                        for row in scores.values() for zone in ("face", "pale"))
                and all(max(row["constrained"]["new_endpoints"].values()) <= .01 for row in scores.values()))
    result = {"protocol_sha256": digest(PROTOCOL), "historical_receipt_sha256": RECEIPT, "qualified_consistency": eligible,
              "synthetic_control": control, "reference": reference, "targets": scores,
              "curves": {role: {"source": x.tolist(), "destination": y.tolist()} for role, (x, y) in curves.items()},
              "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Fixed constrained replay exceeded its budget")
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Consistency gate={eligible}; {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
