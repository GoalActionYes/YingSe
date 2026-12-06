"""Check creator-selected colour protection with only a point on the target."""
from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np

from probe_authored_split_components import reconstruct
from probe_person_neutral_protection import ARMS, chroma, protect, read_inputs, score_controls
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save


# Coordinates were chosen from original targets, before looking at candidate renders.
POINTS = {"785-3553": (158, 91), "8021-8690": (53, 178), "872-1268": (112, 109), "9483-19432": (43, 57)}


def weight_for(source, point):
    if point is None:
        return np.zeros(source.shape[:2], dtype=np.float32)
    x, y = point
    height, width = source.shape[:2]
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("Protection point is outside the target")
    lab = cv2.cvtColor(source.astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    ax = np.arange(width) - x
    ay = np.arange(height) - y
    radial = ax[None, :]**2 + ay[:, None]**2 <= (.2 * min(height, width))**2
    color = ((lab - lab[y, x]) / [28, 10, 10])**2
    accepted = np.ascontiguousarray(radial & (color.sum(axis=2) <= 1), dtype=np.uint8)
    _, labels = cv2.connectedComponents(accepted, connectivity=4)
    material = (labels == labels[y, x]).astype(np.uint8)
    distance = cv2.distanceTransform(np.pad(material, 1), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)[1:-1, 1:-1]
    return np.minimum(distance / 4, 1)


def predict(inputs, out, reverse):
    predicted, marked, bypass_count = {}, {}, 0
    for key in sorted(inputs, reverse=reverse):
        row = inputs[key]
        target = row["target"]
        point = POINTS.get(key)
        weight = weight_for(target, point)
        same, _ = protect(target, target, 255 - target, weight)
        for image in same.values():
            np.testing.assert_array_equal(image, target)
        predicted[key] = {}
        for role, reference in row["references"].items():
            enabled = role in ("base", "local") and point is not None
            active = weight if enabled else weight_for(target, None)
            baseline = row["regional"][role]
            frames, record = protect(target, reference, baseline, active)
            if not enabled:
                for result in frames.values():
                    np.testing.assert_array_equal(result, baseline)
                bypass_count += 1
            predicted[key][role] = {"pngs": {
                method: save(out / f"{key}-{role}-{method}.png", frames[method]) for method in ARMS
            }, "protection": record}
        if point is not None:
            marked[key] = {"point": point, "support": int(np.count_nonzero(weight)),
                           "weight_png": save(out / f"{key}-weight.png",
                                              np.repeat(np.rint(255 * weight).astype(np.uint8)[..., None], 3, axis=2))}
    return predicted, marked, bypass_count


def quantized_uniform(original, baseline, local):
    light, output_color = chroma(baseline)
    move = chroma(original)[1] - output_color
    reference = baseline.astype(np.int16)
    required = int(np.abs(local.astype(np.int16) - reference).sum())
    low, high = 0., 1.
    if not required:
        return baseline, 0., 0., 0.
    for _ in range(22):
        fraction = (low + high) / 2
        current, _ = reconstruct(light, output_color + move * fraction)
        amount = int(np.abs(current.astype(np.int16) - reference).sum())
        if amount >= required:
            high = fraction
        else:
            low = fraction
    current, _ = reconstruct(light, output_color + move * high)
    return current, high, required / reference.size, float(np.abs(current.astype(np.int16) - reference).mean())

def compare_points(inputs, out, predicted):
    cases, boards = {}, {}
    for key, (x, y) in POINTS.items():
        row = inputs[key]
        original = row["target"]
        source_patch = np.s_[y - 3:y + 4, x - 3:x + 4]
        _, source_color = chroma(original)
        prior_color = {"13": row["13"]["local"], "regional": row["regional"]["local"]}
        outputs = {method: checked_rgb(out / f"{key}-local-{method}.png", predicted[key]["local"]["pngs"][method])
                   for method in ARMS}
        uniform, strength, local_amount, uniform_amount = quantized_uniform(
            original, prior_color["regional"], outputs["local-protect"],
        )
        control_file = save(out / f"{key}-quantized-uniform.png", uniform)
        frames = {**prior_color, **outputs, "quantized-uniform": uniform}
        errors = {name: float(np.abs(chroma(image)[1][source_patch] - source_color[source_patch]).mean())
                  for name, image in frames.items()}
        protection = predicted[key]["local"]["protection"]["local-protect"]
        cases[key] = {"original_color_errors_rgb8": errors,
                      "quantized_match": {"local_rgb8_change": local_amount, "uniform_rgb8_change": uniform_amount,
                                          "strength": strength, "png_sha256": control_file},
                      "point_passed": errors["local-protect"] <= 1.5
                      and errors["local-protect"] <= .5 * errors["regional"],
                      "outside_unchanged": protection["zero_weight_pixels_unchanged"],
                      "maximum_luma_error": protection["maximum_luma_error"]}
        boards[key] = {"target": original, "regional": prior_color["regional"], "marked": outputs["local-protect"],
                       "equal amount": uniform}
    return cases, panel(out / "creator-point-comparison.png", boards)


def main():
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    args.out.mkdir(parents=True, exist_ok=False)
    inputs, fixtures, folders = read_inputs(args.base)
    predictions, marks, bypass = predict(inputs, args.out, args.reverse)
    json_to(args.out / "predictions.json", predictions)
    points, preview = compare_points(inputs, args.out, predictions)
    known, control_board = score_controls(args.out, inputs, predictions, fixtures, folders)
    sections = {}
    for key, detail in points.items():
        old = known[key]["regional"]["gates"]["checks"]
        new = known[key]["local-protect"]["gates"]["checks"]
        hold = ("local_background_direction", "local_background_error")
        sections[key] = {**detail, "region_gates_before": old, "region_gates_after": new,
                         "preserved_background_and_point": all(old[name] and new[name] for name in hold)
                         and detail["point_passed"] and detail["outside_unchanged"]
                         and detail["maximum_luma_error"] <= .50001,
                         "dataset_point": marks[key]}
    result = {"cases": sections, "whole_no_point_count": bypass,
              "joint_count": sum(row["preserved_background_and_point"] for row in sections.values()),
              "creator_board_sha256": preview, "control_board_sha256": control_board}
    json_to(args.out / "evidence.json", result)
    print(result["joint_count"], bypass)


if __name__ == "__main__":
    main()
