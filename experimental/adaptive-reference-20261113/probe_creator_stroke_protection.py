"""Compare a creator stroke with the frozen single point on actual cross-scene renders."""

from argparse import ArgumentParser
from math import ceil, dist
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from probe_creator_point_protection import quantized_uniform, weight_for
from probe_person_neutral_protection import (
    ARMS, PARENT, PARENT_SHA, checked_json, chroma, edit_weight, mask_for, protect, read_inputs, score_controls,
)
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save


PROTOCOL = Path(__file__).with_name("creator-stroke-protection-protocol.md")
PRIOR = "creator-point-protection-20261206-c"
STROKES = {
    "785-3553": ((151, 70), (149, 84), (154, 99), (159, 119)),
    "8021-8690": ((44, 177), (49, 160), (63, 154), (74, 172)),
    "872-1268": ((100, 92), (109, 100), (118, 105), (125, 110)),
    "9483-19432": ((42, 41), (43, 48), (43, 56), (44, 62)),
}
CHECK_REGIONS = {
    "785-3553": ((144, 76, 156, 88), (153, 108, 163, 123)),
    "8021-8690": ((39, 167, 50, 179), (56, 150, 69, 160)),
    "872-1268": ((98, 94, 110, 104), (112, 103, 126, 112)),
    "9483-19432": ((39, 44, 46, 51), (41, 54, 48, 61)),
}
BACKGROUND = ("local_background_direction", "local_background_error")


def stroke_points(stroke):
    if stroke is None:
        return ()
    points = [stroke[0]]
    for start, end in zip(stroke, stroke[1:]):
        count = max(1, ceil(dist(start, end) / 4))
        for step in range(1, count + 1):
            points.append(tuple(round(a + (b - a) * (step / count)) for a, b in zip(start, end, strict=True)))
    return tuple(dict.fromkeys(points))


def stroke_weight(target, stroke):
    result = np.zeros(target.shape[:2], dtype=np.float32)
    for point in stroke_points(stroke):
        np.maximum(result, weight_for(target, point), out=result)
    return result


def exports(out, inputs, reverse):
    bypasses = 0
    index, weights = {}, {}
    for key in sorted(inputs, reverse=reverse):
        row = inputs[key]
        original = row["target"]
        stroke = STROKES.get(key)
        weights[key] = stroke_weight(original, stroke)
        empty = np.zeros_like(weights[key])
        for image in protect(original, original, 255 - original, weights[key])[0].values():
            np.testing.assert_array_equal(image, original)
        index[key] = {}
        for role, reference in row["references"].items():
            enabled = role in ("base", "local") and stroke is not None
            weight = weights[key] if enabled else empty
            baseline = row["regional"][role]
            images, stats = protect(original, reference, baseline, weight)
            if not enabled:
                for image in images.values():
                    np.testing.assert_array_equal(image, baseline)
                bypasses += 1
            index[key][role] = {
                "pngs": {method: save(out / f"{key}-{role}-{method}.png", images[method]) for method in ARMS},
                "protection": stats,
            }
    return index, weights, bypasses


def evaluate_case(key, row, out, prior, old_index, index, weight):
    original = row["target"]
    baseline = row["regional"]["local"]
    filename = f"{key}-local-local-protect.png"
    stroke = checked_rgb(out / filename, index[key]["local"]["pngs"]["local-protect"])
    point = checked_rgb(prior / filename, old_index[key]["local"]["pngs"]["local-protect"])
    uniform, uniform_strength, stroke_amount, uniform_amount = quantized_uniform(original, baseline, stroke)
    uniform_sha = save(out / f"{key}-quantized-uniform.png", uniform)
    colors = {name: chroma(frame)[1] for name, frame in
              {"regional": baseline, "point": point, "stroke": stroke, "same_amount": uniform}.items()}
    source_colors = chroma(original)[1]
    regions = []
    for x1, y1, x2, y2 in CHECK_REGIONS[key]:
        bounds = np.s_[y1:y2, x1:x2]
        errors = {name: float(np.abs(frame[bounds] - source_colors[bounds]).mean()) for name, frame in colors.items()}
        regions.append({"box": (x1, y1, x2, y2), "error_rgb8": errors,
                        "point_passed": errors["point"] <= min(1.5, .5 * errors["regional"]),
                        "stroke_passed": errors["stroke"] <= min(1.5, .5 * errors["regional"])})
    shade = np.repeat(np.rint(weight[..., None] * 255).astype(np.uint8), 3, axis=2)
    shade_sha = save(out / f"{key}-stroke-weight.png", shade)
    marked = Image.fromarray(original)
    ImageDraw.Draw(marked).line(STROKES[key], fill=(255, 223, 70), width=2, joint="curve")
    return {
        "stroke": STROKES[key],
        "sampled_points": stroke_points(STROKES[key]),
        "nonzero_support_pixels": int(np.count_nonzero(weight)),
        "material_chroma": regions,
        "uniform": {"amount": stroke_amount, "matched_amount": uniform_amount,
                    "strength": uniform_strength, "sha256": uniform_sha},
        "weight_sha256": shade_sha,
    }, {"stroke placement": np.asarray(marked), "regional": baseline, "single point": point,
        "one stroke": stroke, "selection": shade, "equal amount": uniform}


def run(base, out, reverse):
    cv2.setNumThreads(1)
    inputs, fixtures, folders = read_inputs(base)
    prior = base / PRIOR
    expected = "4134ae2f23c88cf2d6c23263addf0c46327d5f663f9e676da7d5071af3af9b45"
    old_index = checked_json(prior / "predictions.json", expected)
    out.mkdir(parents=True, exist_ok=False)
    index, weights, bypasses = exports(out, inputs, reverse)
    known, background_board = score_controls(out, inputs, index, fixtures, folders)
    parent = {row["pair"]: row for row in checked_json(PARENT / "results.json", PARENT_SHA)["cases"]}
    report, images = {}, {}
    for key in sorted(STROKES):
        detail, columns = evaluate_case(key, inputs[key], out, prior, old_index, index, weights[key])
        images[key] = columns
        old, result = known[key]["regional"], known[key]["local-protect"]
        mask = mask_for(parent[key], key.split("-")[0])
        core = edit_weight(mask, 1)[0] == 1
        spill = float((weights[key][core] > 0).mean())
        stats = index[key]["local"]["protection"]["local-protect"]
        detail.update(
            baseline_background=old["gates"]["checks"],
            stroke_background=result["gates"]["checks"],
            local_background_metrics={method: block["metrics"]["local"] for method, block in
                                      (("regional", old), ("stroke", result))},
            baseline_background_passed=all(old["gates"]["checks"][check] for check in BACKGROUND),
            stroke_background_passed=all(result["gates"]["checks"][check] for check in BACKGROUND),
            halo_background_core_fraction=spill,
            max_luma_error=stats["maximum_luma_error"],
            outside_unchanged=stats["zero_weight_pixels_unchanged"],
        )
        detail["passed"] = (detail["baseline_background_passed"] and detail["stroke_background_passed"]
                            and all(row["stroke_passed"] for row in detail["material_chroma"])
                            and spill <= .005 and detail["max_luma_error"] <= .50001 and detail["outside_unchanged"])
        report[key] = detail
    joint = sum(detail["passed"] for detail in report.values())
    accepted = joint == 2 and all(detail["halo_background_core_fraction"] <= .005 for detail in report.values())
    result = {"protocol_sha256": digest(PROTOCOL), "cases": report, "joint_count": joint,
              "stroke_eligible_for_candidate": accepted, "bypass_count": bypasses,
              "preview_sha256": panel(out / "creator-stroke-comparison.png", images),
              "control_panel_sha256": background_board}
    json_to(out / "predictions.json", index)
    json_to(out / "evidence.json", result)
    print(joint, bypasses, accepted)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
