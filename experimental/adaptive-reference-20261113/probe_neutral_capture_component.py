"""Blend only the light or color from a frozen capture-aware two-image result."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import cohort
from probe_authored_split_components import reconstruct
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_lutbench_shared_look_coverage import LUMA
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save


SOURCE = "capture-delta-base-supervision-20261206-a"
EVIDENCE_SHA = "33c1e85adf6f91ecb9df721c1b35752df7eda4d810e91bccffe067892b9820e3"
PROTOCOL = Path(__file__).with_name("neutral-capture-component-protocol.md")
METHODS = ("local-light", "local-color", "local-both", "uniform-both")


def neutral_weight(target):
    chroma = np.clip((26. - np.ptp(target, axis=-1)) / 4., 0., 1.)
    bright = np.clip(((target @ LUMA) - 57.) / 8., 0., 1.)
    return chroma * bright


def uniform_match(old, delta, actual):
    baseline = old.astype(np.int16)
    movement = int(np.abs(actual.astype(np.int16) - baseline).sum())
    if movement == 0:
        return old.copy(), 0., 0
    limit = float(np.abs(delta).sum())
    if movement >= limit:
        return np.rint(old + delta).astype(np.uint8), 1., int(limit) - movement

    def render(fraction):
        return np.rint(old + fraction * delta).astype(np.uint8)

    def summarize(image):
        return int(np.abs(image.astype(np.int16) - baseline).sum())

    low, high = 0., 1.
    for _ in range(21):
        mid = (low + high) / 2
        if summarize(render(mid)) >= movement:
            high = mid
        else:
            low = mid
    fraction, frame, error = min(((x, render(x), summarize(render(x)) - movement) for x in (low, high)),
                                 key=lambda row: abs(row[2]))
    return frame, fraction, error


def blend(old, donor, weight):
    if np.array_equal(old, donor):
        return {arm: old.copy() for arm in METHODS}, {"eligible_mean": float(weight.mean()), "equal_inputs": True}
    rgb = old.astype(np.float32)
    delta = donor.astype(np.float32) - rgb
    luma = rgb @ LUMA
    light = delta @ LUMA
    chroma = rgb - luma[..., None]
    color = delta - light[..., None]
    luminance, luma_clips = reconstruct(luma + light * weight, chroma)
    chrominance, color_clips = reconstruct(luma, chroma + color * weight[..., None])
    both = np.rint(rgb + delta * weight[..., None]).astype(np.uint8)
    uniform, fraction, balance = uniform_match(old, delta, both)
    for frame in (luminance, chrominance, both):
        np.testing.assert_array_equal(frame[weight == 0], old[weight == 0])
    return dict(zip(METHODS, (luminance, chrominance, both, uniform), strict=True)), {
        "eligible_mean": float(weight.mean()), "old_exact_fraction": float((weight == 0).mean()),
        "gamut_reduction_luma": luma_clips, "gamut_reduction_chroma": color_clips,
        "uniform_fraction": fraction, "uniform_movement_delta_codes": balance}


def controls():
    target = np.array([[[120, 120, 120], [120, 120, 120], [150, 120, 100], [20, 20, 20]]], dtype=np.uint8)
    new = np.array([[[130, 130, 130], [135, 126, 117], [180, 160, 90], [30, 30, 30]]], dtype=np.uint8)
    weight = neutral_weight(target)
    np.testing.assert_array_equal(weight, [[1., 1., 0., 0.]])
    out, _ = blend(target, new, weight)
    np.testing.assert_array_equal(out["local-light"][0, 0], [130, 130, 130])
    np.testing.assert_array_equal(out["local-color"][0, 0], target[0, 0])
    for frame in blend(target, target, weight)[0].values():
        np.testing.assert_array_equal(frame, target)


def read_base(base):
    root = base / SOURCE
    docket = checked_json(root / "evidence.json", EVIDENCE_SHA)
    return root, checked_json(root / "predictions.json", docket["predictions_sha256"])


def run(base, out, reverse):
    start = monotonic()
    controls()
    root, reference = read_base(base)
    data, states = build_inputs(base, checked_json(base / BASELINE / "results.json", BASELINE_SHA))
    out.mkdir()
    estimates = {}
    donors = {}
    for tag in sorted(reference, reverse=reverse):
        item = data[tag]
        weight = neutral_weight(item["target"])
        estimates[tag] = {}
        donors[tag] = {}
        for phase in ("off", "on"):
            row = reference[tag]["capture-delta"][phase]
            donor = checked_rgb(root / f"{tag}-{phase}-capture-delta.png", row["sha256"])
            donors[tag][phase] = donor
            old = item["baseline"][phase]
            if np.array_equal(item["target"], item["states"][phase]):
                if not np.array_equal(old, item["target"]) or not np.array_equal(donor, old):
                    raise ValueError("Archive did not honor the same-image path")
            methods, notes = blend(old, donor, weight)
            estimates[tag][phase] = {"notes": notes,
                                     "outputs": {key: save(out / f"{tag}-{phase}-{key}.png", frame)
                                                 for key, frame in methods.items()}}
    json_to(out / "predictions.json", dict(sorted(estimates.items())))
    authors = {name: (before, after, masks) for name, before, after, _, masks, _ in cohort(base)}
    result, panels = {}, {}
    for tag, items in sorted(estimates.items()):
        info = data[tag]
        expected, masks = truth(base, states, info, authors)
        variants = {"13": info["baseline"], "capture-delta": donors[tag]}
        for name in METHODS:
            variants[name] = {phase: checked_rgb(out / f"{tag}-{phase}-{name}.png", row["outputs"][name])
                              for phase, row in items.items()}
        stats = {name: output_metrics(info["target"], expected, frames, masks)
                 for name, frames in variants.items()}
        original = stats["13"]["results"]
        lost = {arm: [(phase, zone) for phase, areas in original.items() for zone, row in areas.items()
                       if passed_image({zone: row}) and not passed_image({zone: stats[arm]["results"][phase][zone]})]
                for arm in METHODS}
        result[tag] = {"scores": stats, "lost": lost}
        panels[tag] = {name: variants[name]["on"] for name in ("13", "local-light", "local-color", "local-both")}
        panels[tag]["expected"] = expected
    json_to(out / "evidence.json", {"wall_source_sha256": EVIDENCE_SHA, "cases": result,
                                  "predictions_sha256": digest(out / "predictions.json"),
                                  "protocol_sha256": digest(PROTOCOL), "board_sha256": panel(out / "compare.png", panels)})
    elapsed = monotonic() - start
    print(f"Rendered {len(estimates)} directions in {elapsed:.2f}s", flush=True)
    if elapsed > 120:
        raise TimeoutError("Trial exceeded two minutes")


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("base", type=Path)
    arg.add_argument("out", type=Path)
    arg.add_argument("--reverse", action="store_true")
    run(**vars(arg.parse_args()))
