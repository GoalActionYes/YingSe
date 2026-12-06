"""Screen reciprocal neutral-tile shading matches on ordinary RGB inputs."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_authored_portrait_axis_limits import cohort
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_luma_chroma_decouple import LUMA, encoded, linear
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial


STRENGTH = .8
TILE = 16
ARMS = ("neutral-median", "shape-matches")
PROTOCOL = Path(__file__).with_name("neutral-tile-shape-protocol.md")


def profile(image):
    thumbnail = Image.fromarray(image)
    thumbnail.thumbnail((384, 384), Image.Resampling.LANCZOS)
    frame = np.asarray(thumbnail)
    rows, columns = (length // TILE for length in frame.shape[:2])
    tiles = (frame[:rows*TILE, :columns*TILE].reshape(rows, TILE, columns, TILE, 3)
             .transpose(0, 2, 1, 3, 4).reshape(rows*columns, TILE, TILE, 3))
    light = tiles @ LUMA
    valid = (np.ptp(tiles, axis=-1) <= 24) & (light >= 40) & (light <= 220)
    keep = valid.mean(axis=(1, 2)) >= .8
    pooled = light[keep].reshape(-1, 4, 4, 4, 4).mean(axis=(2, 4)).reshape(-1, 16)
    centered = pooled - pooled.mean(axis=1, keepdims=True)
    length = np.linalg.norm(centered, axis=1)
    textured = length >= 8
    indices = np.flatnonzero(keep)[textured]
    samples = [np.median(linear(tiles[i][valid[i]]), axis=0) for i in indices]
    signatures = centered[textured] / length[textured, None]
    return signatures, np.asarray(samples, dtype=float).reshape(-1, 3)


def gains(source, reference):
    shape_a, color_a = source
    shape_b, color_b = reference
    receipt = {"tiles": [len(color_a), len(color_b)], "matches": 0}
    if min(len(color_a), len(color_b)) < 4:
        return dict.fromkeys(ARMS), receipt
    log_a, log_b = (np.log(np.maximum(color, 1e-6)) for color in (color_a, color_b))
    marginal = np.median(log_b, axis=0) - np.median(log_a, axis=0)
    distance2 = np.maximum(2 - 2 * shape_a @ shape_b.T, 0)
    row, col = np.arange(len(shape_a)), np.argmin(distance2, axis=1)
    valid = (np.argmin(distance2, axis=0)[col] == row) & (distance2[row, col] <= .4 ** 2)
    count = int(valid.sum())
    receipt["matches"] = count
    receipt["median_match_distance"] = float(np.median(np.sqrt(distance2[row[valid], col[valid]]))) if count else None
    delta = np.median(log_b[col[valid]] - log_a[row[valid]], axis=0) if count >= 4 else None
    return dict(zip(ARMS, (marginal, delta), strict=True)), receipt


def render(target, reference, baseline, target_info):
    if np.array_equal(target, reference):
        return dict.fromkeys(ARMS, target.copy()), {"route": "identity"}
    estimates, receipt = gains(target_info, profile(reference))
    result, trace = {}, {}
    for name, log_gain in estimates.items():
        if log_gain is None:
            result[name], trace[name] = baseline, None
        else:
            factors = np.clip(np.exp(log_gain), .75, 1.33)
            adjusted = np.rint(encoded(linear(target) * factors)).astype(np.uint8)
            result[name] = finish_spatial(target, adjusted, STRENGTH)
            trace[name] = factors.tolist()
    return result, {**receipt, "gain": trace}


def synthetic():
    rng = np.random.default_rng(604)
    values = rng.integers(62, 158, size=(6, 6, 4, 4))
    values = values.transpose(0, 2, 1, 3).reshape(24, 24).repeat(4, 0).repeat(4, 1)
    pixels = np.repeat(values[..., None], 3, axis=2).astype(np.uint8)
    applied = np.array([1.10, 1.02, .93])
    reference = np.rint(encoded(linear(pixels)*applied)).astype(np.uint8)
    frames, estimates = render(pixels, reference, pixels, profile(pixels))
    assert estimates["matches"] >= 16
    np.testing.assert_allclose(estimates["gain"]["shape-matches"], applied, atol=.02)
    expected = finish_spatial(pixels, reference, STRENGTH)
    errors = {name: float(np.abs(frame.astype(np.int16)-expected).mean()) for name, frame in frames.items()}
    assert errors["shape-matches"] <= 1
    return {"true_gain": applied.tolist(), "observations": estimates, "errors": errors}


def run(base, out, reverse):
    start = monotonic()
    control = synthetic()
    frozen = checked_json(base / BASELINE / "results.json", BASELINE_SHA)
    all_cases, states = build_inputs(base, frozen)
    cases = {name: row for name, row in all_cases.items() if row["kind"] in ("author", "capture")}
    assert len(cases) == 6
    out.mkdir()
    predictions = {}
    for name in sorted(cases, reverse=reverse):
        row = cases[name]
        target = row["target"]
        values = profile(target)
        identity, _ = render(target, target, 255-target, values)
        for frame in identity.values():
            np.testing.assert_array_equal(frame, target)
        predictions[name] = {}
        for phase, reference in row["states"].items():
            frames, info = render(target, reference, row["baseline"][phase], values)
            predictions[name][phase] = {"analysis": info, "sha256": {
                arm: save(out / f"{name}-{phase}-{arm}.png", frame) for arm, frame in frames.items()}}
    json_to(out / "predictions.json", dict(sorted(predictions.items())))
    authors = {name: (original, edited, masks) for name, original, edited, _, masks, _ in cohort(base)}
    reports, boards = {}, {}
    for name, row in sorted(cases.items()):
        target = row["target"]
        expected, masks = truth(base, states, row, authors)
        frames = {"13": row["baseline"]}
        for arm in ARMS:
            frames[arm] = {phase: checked_rgb(out / f"{name}-{phase}-{arm}.png",
                                              predictions[name][phase]["sha256"][arm]) for phase in ("off", "on")}
        scores = {arm: output_metrics(target, expected, pair, masks) for arm,pair in frames.items()}
        losses = {arm: [[phase, zone] for phase, regions in scores["13"]["results"].items()
                        for zone, metrics in regions.items()
                        if passed_image({zone: metrics}) and not passed_image({zone: scores[arm]["results"][phase][zone]})]
                  for arm in ARMS}
        reports[name] = {"kind": row["kind"], "scores": scores, "lost_13_checks": losses}
        boards[name] = {"target": target, **{arm: pair["on"] for arm, pair in frames.items()}, "expected": expected}
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL), "baseline_sha256": BASELINE_SHA,
                                   "predictions_sha256": digest(out / "predictions.json"), "synthetic": control,
                                   "cases": reports, "board_sha256": panel(out / "compare.png", boards)})
    print(f"{monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
