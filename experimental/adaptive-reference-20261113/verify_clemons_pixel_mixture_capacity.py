"""Verify saved Clemons mixture PNGs and compute exact projection exclusions."""

from argparse import ArgumentParser
from fractions import Fraction
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from probe_clemons_render_selection_bound import ARMS, REGIONS_REPORT, archives, load_target
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, digest, project_color, rgb, strength_mix


SAMPLES = ((.19, .31), (.52, .50), (.63, .47), (.74, .74), (.88, .59))


def exact_limit(before, expected, arms):
    """Exact bound for arbitrary local mixtures with the before image as off."""
    difference = (expected - before).astype(np.int64)
    wanted = 10000 * difference[..., (0, 2)] - (difference @ WEIGHTS)[..., None]
    if int(np.abs(wanted).sum()) < 10000 * wanted.size:
        return None
    coef = -wanted.sum(axis=-1, keepdims=True) * WEIGHTS
    coef[..., (0, 2)] += 10000 * wanted
    # The larger artificial multiplier safely covers all summed terms below.
    samples = wanted.shape[0] * wanted.shape[1]
    limit = int(np.iinfo(np.int64).max)
    if max(int(np.abs(coef).max()) * samples * 1530,
           int(np.abs(wanted).max()) ** 2 * samples * 4) > limit:
        raise OverflowError("Exact certificate exceeds signed 64-bit budget")
    best = np.maximum.reduce([((arm - before) * coef).sum(axis=-1) for arm in arms])
    upper = 2 * int(best.sum()) + int(np.abs(coef).sum())
    scale = 2 * int(np.square(wanted).sum())
    return Fraction(upper, scale)


def fit_sample(points, wanted):
    def objective(weights):
        residual = weights @ points - wanted
        return .5 * float(residual @ residual), points @ residual

    optimum = minimize(
        objective, np.full(4, .25), jac=True, method="SLSQP", bounds=[(0., 1.)] * 4,
        constraints={"type": "eq", "fun": lambda weights: weights.sum() - 1.,
                     "jac": lambda weights: np.ones_like(weights)},
        options={"ftol": 1e-14, "maxiter": 200},
    )
    if not optimum.success:
        raise ValueError(optimum.message)
    return optimum.x @ points


def compare_files(first, second):
    a = {item.relative_to(first) for item in first.rglob("*") if item.is_file()}
    b = {item.relative_to(second) for item in second.rglob("*") if item.is_file()}
    if a != b or len(a) != 25 or any(digest(first / item) != digest(second / item) for item in a):
        raise ValueError("Expected the same 25 output files in both runs")


def verify(base, first, second):
    compare_files(first, second)
    report = json.loads((first / "report.json").read_text(encoding="utf-8"))
    bounds = json_from(BOUNDS, REGIONS_REPORT)
    capture, factor, old, exports, new, _ = archives(base)
    failures = []
    sample_count = region_count = frame_count = 0
    max_rounding = 0.
    for target, groups in report["targets"].items():
        for group, summary in groups.items():
            registered = {key: old["inputs"][key] for key in summary["cases"]}
            before, _, images = load_target(base, capture, factor, exports, new, registered, target)
            wanted = strength_mix(before)
            height, width = before.shape[:2]
            valid = {name: np.ones(crop(before, target, name, bounds).shape[:2], dtype=bool)
                     for name in summary["common_coverage"]}
            all_passed = True
            for key, case in summary["cases"].items():
                saved = rgb(first / target / group / f"{key}-on.png", case["oracle_png_sha256"])
                arms = [images[f"{key}-on"][arm] for arm in ARMS]
                score = case["methods"]["oracle"]
                whole = float(np.abs(wanted - saved).mean())
                np.testing.assert_allclose(whole, score["whole_on_rgb8_mae"], atol=1e-12, rtol=0)
                passed = whole <= 3.
                for name, metrics in score["zones"].items():
                    a, b, c = (crop(image, target, name, bounds) for image in (before, wanted, saved))
                    required, actual = project_color(b - a), project_color(c - a)
                    area = [crop(image, target, name, bounds) for image in arms]
                    limit = exact_limit(a, b, area)
                    projection = None if limit is None else float(np.sum(actual * required) / np.sum(required ** 2))
                    rgb_mae = float(np.abs(b - c).mean())
                    chroma_mae = float(np.abs(required - actual).mean())
                    np.testing.assert_allclose([rgb_mae, chroma_mae],
                        [metrics["on_rgb8_mae"], metrics["chroma_response_mae"]], atol=1e-10, rtol=0)
                    if limit is not None:
                        np.testing.assert_allclose(float(limit), case["projection_upper_bound"][name],
                                                   atol=1e-10, rtol=0)
                        np.testing.assert_allclose(projection, metrics["projection"], atol=1e-10, rtol=0)
                        if limit < Fraction(3, 4):
                            failures.append([target, key, name, str(limit)])
                    passed &= (projection is not None and .75 <= projection <= 1.25
                               and max(rgb_mae, chroma_mae) <= 3.)
                    for frame in (a, c):
                        valid[name] &= ((frame >= 16) & (frame <= 239)).all(axis=-1)
                    region_count += 1
                all_passed &= passed
                if passed != summary["oracle_case_passes"][key]:
                    raise ValueError(f"Wrong recorded gate for {target}/{key}")
                for x_frac, y_frac in SAMPLES:
                    y, x = round(height * y_frac), round(width * x_frac)
                    vertices = np.stack([item[y, x] for item in arms]) / 255.
                    fitted = fit_sample(vertices, wanted[y, x] / 255.) * 255.
                    max_rounding = max(max_rounding, float(np.abs(fitted - saved[y, x]).max()))
                    sample_count += 1
                frame_count += 1
            common = {name: float(mask.mean()) for name, mask in valid.items()}
            if common != summary["common_coverage"]:
                raise ValueError(f"Wrong common region coverage for {target}/{group}")
            if (all_passed and min(common.values()) >= .5) != summary["whole_group_pass"]:
                raise ValueError(f"Wrong group gate for {target}/{group}")
            del images
    if (frame_count, region_count, sample_count) != (20, 50, 100) or max_rounding > .501:
        raise ValueError("Unexpected verification scope or rounding discrepancy")
    print(json.dumps(dict(frames=frame_count, regions=region_count, solver_samples=sample_count,
                          maximum_channel_difference=max_rounding, exact_misses=failures)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second)
