"""Check whether a local response bound reins in low-chroma over-enhancement."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np

from probe_author_contrast_filmic_admission import POSITIVE_SHA
from probe_author_contrast_resolution import CASES, PHASES
from probe_darktable_embedded_history_replay import pixels
from probe_darktable_info_balance import output_metrics, passed_image
from probe_equalizer_hue_replay import regions_for
from probe_lutbench_shared_look_coverage import LUMA
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-local-response-protocol.md")
FILMIC_SHA = "fb000db9e334694b49f8597264fbfdbaab8ee2ab7d5585bd817d507fc8a41ec4"
CURVES = ("default", "soft", "filmic")
GAIN_LIMIT = 1.125
MIN_RESPONSE = 3.


def response_blend(direct, inverse):
    base, direct_on = (direct[p].astype(np.float32) for p in PHASES)
    inverse_off, inverse_on = (inverse[p].astype(np.float32) for p in PHASES)
    room = np.clip((26 - np.ptp(base, axis=-1)) / 4, 0, 1)
    brightness = np.clip(((base @ LUMA) - 57) / 8, 0, 1).astype(np.float32)
    eligible = room * brightness
    direct_response = direct_on - base
    inverse_response = inverse_on - inverse_off

    direct_square = np.mean(direct_response ** 2, axis=-1)
    projection = np.mean(direct_response * inverse_response, axis=-1)
    local_energy = cv2.GaussianBlur(direct_square, (0, 0), 2)
    local_projection = cv2.GaussianBlur(projection, (0, 0), 2)
    excess = np.maximum(local_projection - GAIN_LIMIT * local_energy, 0)
    relative = np.maximum(local_projection - local_energy, 1e-8)
    weight = np.where(local_energy >= MIN_RESPONSE ** 2, eligible * np.clip(excess / relative, 0, 1), 0)
    separation = direct_response - inverse_response
    per_pixel = np.abs(separation).sum(axis=-1)
    denom = float(per_pixel.sum())
    global_weight = float((per_pixel * weight).sum()) / denom if denom else 0.

    local = np.rint(np.clip(inverse_on + separation * weight[..., None], 0, 255)).astype(np.uint8)
    continuous_uniform = np.rint(np.clip(inverse_on + separation * global_weight, 0, 255)).astype(np.uint8)
    inverse_input = inverse["on"].astype(np.int16)

    # A floating uniform blend may vanish when every small change is rounded to RGB8.
    desired = int(np.abs(local.astype(np.int16) - inverse_input).sum())
    if desired:
        low, high = 0., 1.
        for _ in range(22):
            mid = (low + high) / 2
            rounded = np.rint(np.clip(inverse_on + separation * mid, 0, 255)).astype(np.int16)
            movement = int(np.abs(rounded - inverse_input).sum())
            if movement >= desired:
                high = mid
            else:
                low = mid
        uniform = np.rint(np.clip(inverse_on + separation * high, 0, 255)).astype(np.uint8)
    else:
        high, uniform = 0., inverse["on"].copy()
    changed = (local != inverse["on"]).any(axis=-1)
    if (changed & (eligible == 0)).any():
        raise ValueError("Output was altered beyond the protected domain")
    note = {"coverage": float(changed.mean()), "eligible": float((eligible > 0).mean()),
            "uniform_weight": high, "prequantization_weight": global_weight,
            "prequantization_control_raster_change": float(np.abs(continuous_uniform.astype(np.int16) - inverse_input).mean()),
            "local_change": float(np.abs(local.astype(np.int16) - inverse_input).mean()),
            "uniform_change": float(np.abs(uniform.astype(np.int16) - inverse_input).mean())}
    return local, uniform, note


def controls():
    rgb = np.random.default_rng(20261206).integers(0, 90, (40, 60, 3), dtype=np.uint8)
    original = {"off": rgb, "on": rgb.copy()}
    replacement = {"off": rgb, "on": (rgb + 48).astype(np.uint8)}
    unchanged = (("identity", original, original), ("same-response", replacement, replacement))
    cases = {}
    for key, direct, inverse in unchanged:
        local, uniform, proof = response_blend(direct, inverse)
        np.testing.assert_array_equal(local, inverse["on"])
        np.testing.assert_array_equal(uniform, inverse["on"])
        cases[key] = proof
    color = {"off": np.full((40, 60, 3), [40, 110, 175], dtype=np.uint8)}
    direct = {**color, "on": (color["off"] + 12).astype(np.uint8)}
    inverse = {**color, "on": (color["off"] + 24).astype(np.uint8)}
    local, uniform, cases["saturated"] = response_blend(direct, inverse)
    np.testing.assert_array_equal(local, inverse["on"])
    np.testing.assert_array_equal(uniform, inverse["on"])
    return cases


def choose(inputs, variant, name):
    if variant == "filmic":
        root = inputs[variant] / name
        return root, "inverse"
    root = inputs["jpeg"] / name / variant
    arm = "matched" if variant == "default" else "default-guess"
    return root, arm


def raw_results(filmic, jpeg, parent, out, reverse):
    variants = tuple(reversed(CURVES)) if reverse else CURVES
    names = tuple(reversed(CASES)) if reverse else CASES
    inputs = {"filmic": filmic, "jpeg": jpeg}
    controls_result = controls()
    scored, figures, pictures = {}, {}, {}

    # Only the normal JPEG output paths are opened while constructing alternatives.
    for variant in variants:
        for name in names:
            root, arm = choose(inputs, variant, name)
            arms = {label: {p: pixels(root / path / p / "native.png") for p in PHASES}
                    for label, path in (("direct", "direct"), ("inverse", arm))}
            local, uniform, note = response_blend(arms["direct"], arms["inverse"])
            arms["local"] = {"off": arms["inverse"]["off"], "on": local}
            arms["uniform"] = {"off": arms["inverse"]["off"], "on": uniform}
            pictures[variant, name] = arms, note
    parent_scores = checked_json(filmic / "results.json", FILMIC_SHA)["cases"]
    jpeg_scores = checked_json(jpeg / "results.json", POSITIVE_SHA)["cases"]
    for (variant, name), (arms, note) in pictures.items():
        root, key = choose(inputs, variant, name)
        if variant == "filmic":
            frozen = parent_scores[name]["arms"]
            raw_sha = parent_scores[name]["provenance"]["reference"]
            original, actual = [checked_rgb(root / f"raw-{p}/native.png", raw_sha[p]) for p in PHASES]
        else:
            frozen_curve = jpeg_scores[name][variant]
            frozen = frozen_curve["arms"]
            raw = parent / name / "raw" if variant == "default" else root / "raw-truth"
            proof = frozen_curve["reference_raw"]
            original, actual = [checked_rgb(raw / f"{p}.png", proof[p]["pixels_sha256"]) for p in PHASES]
        expected = finish_spatial(original, actual, STRENGTH)
        masks = regions_for(name, original, expected)
        final = {arm: {phase: finish_spatial(original, image, STRENGTH) for phase, image in frames.items()}
                 for arm, frames in arms.items()}
        for arm in ("direct", "inverse"):
            ref_arm = key if arm == "inverse" else arm
            for phase in PHASES:
                np.testing.assert_array_equal(final[arm][phase],
                    checked_rgb(root / f"{ref_arm}-{phase}.png", frozen[ref_arm]["hashes"][phase]))
        scores = {arm: output_metrics(original, expected, frames, masks) for arm, frames in final.items()}
        if scores["inverse"] != frozen[key]["scores"]:
            raise ValueError(f"Old inverse metrics did not reproduce for {variant}/{name}")
        losses = {arm: [[phase, mask] for phase, rows in scores["inverse"]["results"].items()
                        for mask in scores["inverse"]["passing_regions"] if passed_image({mask: rows[mask]})
                        and not passed_image({mask: trial["results"][phase][mask]})] for arm, trial in scores.items()}
        hashes = {kind: save(out / f"{variant}-{name}-{kind}.png", final[kind]["on"])
                  for kind in ("local", "uniform")}
        detail = {kind: scores[kind]["results"]["response"]["neutral"] for kind in scores}
        print(variant, name, "new losses", losses["local"], "neutral",
              {key: round(row["projection"], 4) for key, row in detail.items() if row.get("projection") is not None},
              "edited area", round(note["coverage"], 4), flush=True)
        full = {arm: bool(row["joint"] and row["results"]["off"]["whole"]["mae"] <= .5)
                for arm, row in scores.items()}
        scored[f"{variant}/{name}"] = {"receipt": note, "scores": scores, "hashes": hashes,
                                      "new_failed_regions": losses, "full_pass": full}
        figures[f"{variant}/{name}"] = {"direct": final["direct"]["on"], "assumed curve": final["inverse"]["on"],
                                        "matched global blend": final["uniform"]["on"], "local bound": final["local"]["on"],
                                        "RAW answer": expected}
    return scored, controls_result, figures


def run(filmic, jpeg, parent, out, reverse):
    start = monotonic()
    out.mkdir()
    scored, controls_result, figures = raw_results(filmic, jpeg, parent, out, reverse)
    evidence = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "filmic": FILMIC_SHA,
                "jpeg": POSITIVE_SHA, "controls": controls_result,
                "cases": scored, "board": panel(out / "compare.png", dict(sorted(figures.items())))}
    elapsed = monotonic() - start
    if elapsed > 120:
        raise TimeoutError("Exceeded the proposed two-minute compute budget")
    (out / "results.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("filmic", "jpeg", "parent", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
