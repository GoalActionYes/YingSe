"""Measure what a bounded global grade can express with the answer supplied."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import least_squares

from probe_authored_portrait_axis_limits import cohort
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial
from train_real_capture_continuous_grade import COLOR, LUMA, TEST_GRADES, sources


PROTOCOL = Path(__file__).with_name("continuous-grade-brightness-bound-protocol.md")
PARENT_SHA = "ca83bd894485daf577791befe84b4820e9f7282c870ae6004f1f639d76998cf6"
BLOCK = 16
# RGB8 code values. Allow more than the floating-point error in each stage.
ROUNDING_GUARD = .01


def coefficients(original):
    rgb = original.astype(np.float64)
    y = rgb @ LUMA.astype(np.float64)
    return np.stack((np.broadcast_to(COLOR.astype(np.float64) * 255, rgb.shape),
                     (rgb - y[..., None]) * .35,
                     np.broadcast_to((y[..., None] - 127.5) * .24, rgb.shape),
                     np.full(rgb.shape, 32)), axis=-1)


def render(original, params):
    w, s, c, b = np.asarray([*params, 0] if len(params) == 3 else params, dtype=np.float32)
    rgb = original.astype(np.float32) / 255
    y = rgb @ LUMA
    out = .5 + (y[..., None] - .5) * (1 + .24 * c)
    out = out + (rgb - y[..., None]) * (1 + .35 * s) + COLOR * w
    out += np.float32(32 / 255) * b
    return finish_spatial(original, np.rint(out.clip(0, 1) * 255).astype(np.uint8), STRENGTH)


def fit(original, target, design, zones, fit_mask):
    samples = []
    for _, region in sorted(zones.items()):
        candidates = np.flatnonzero(region & fit_mask)
        if len(candidates) < 64:
            raise ValueError("Not enough pixels in a frozen region")
        indices = candidates[np.arange(min(2048, len(candidates))) * len(candidates) // min(2048, len(candidates))]
        samples.append(indices)
    indices = np.concatenate(samples)
    x = original.reshape(-1, 3)[indices].ravel().astype(np.float64)
    y = target.reshape(-1, 3)[indices].ravel().astype(np.float64)
    a = design.reshape(-1, 3, design.shape[-1])[indices].reshape(len(x), -1)

    def residual(p):
        return (1 - STRENGTH) * x + STRENGTH * np.clip(x + a @ p, 0, 255) - y

    solved = least_squares(residual, np.zeros(a.shape[-1]), bounds=(-1, 1), loss="soft_l1",
                           f_scale=2, max_nfev=80)
    if not solved.success or not np.isfinite(solved.x).all():
        raise ValueError(f"Offline fit did not converge: {solved.message}")
    return solved.x, len(indices)


def box_bounds(original, truth, design, witnesses, zones):
    amplitude = np.abs(design).sum(axis=-1)
    low, high = original - amplitude - ROUNDING_GUARD, original + amplitude + ROUNDING_GUARD
    stable = (low >= 0) & (high <= 255)
    old = (1 - STRENGTH) * original
    lower = np.rint(old + STRENGTH * np.rint(low.clip(0, 255)) - ROUNDING_GUARD)
    upper = np.rint(old + STRENGTH * np.rint(high.clip(0, 255)) + ROUNDING_GUARD)
    distance = np.maximum(0, np.maximum(lower - truth, truth - upper))
    error = np.subtract(original, truth, dtype=np.float64)
    # Any fixed minus/zero/plus vector is a global supporting plane of L1.
    signs = [np.sign(error + STRENGTH * (design @ p)) * stable for p in witnesses]
    result = {}
    for name, mask in zones.items():
        interval = float(distance[mask].mean())
        low_all = distance[mask][~stable[mask]].sum()
        count = int(stable[mask].sum())
        matrix = design[mask].reshape(-1, design.shape[-1])
        residual = error[mask].ravel()
        plane_bounds = []
        for sign in signs:
            z = sign[mask].ravel()
            plane = z @ residual - STRENGTH * np.abs(z @ matrix).sum()
            plane_bounds.append((low_all + plane - (.5 + .5 * STRENGTH + ROUNDING_GUARD) * count) / len(z))
        result[name] = {"interval": interval, "lower": max(interval, *plane_bounds), "interior_channels": count}
    return result


def control_renders(base):
    _, _, targets = sources(base)
    archive = base / "real-cap-grade-b"
    receipt = checked_json(archive / "results.json", PARENT_SHA)["controlled"]
    controls = {}
    for name, family in (("portrait", "mit"), ("room", "gros")):
        pic = targets[name]
        original = checked_rgb(pic.path, pic.sha256)
        for state, params in TEST_GRADES.items():
            path = archive / family / f"expected-{state}.png"
            sha = receipt[family]["expected"][state]
            truth = checked_rgb(path, sha)
            np.testing.assert_array_equal(render(original, params), truth)
            np.testing.assert_array_equal(render(original, (*params, 0)), truth)
            controls[f"{name}-{state}"] = sha
    return controls


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    controls = control_renders(base)
    results, strips = {}, {}
    cases = list(cohort(base))
    for name, original, edited, old, zones, paired in reversed(cases) if reverse else cases:
        folder = out / name
        folder.mkdir()
        expected = finish_spatial(original, edited, STRENGTH)
        design = coefficients(original)
        rr, cc = np.ogrid[:original.shape[0], :original.shape[1]]
        chess = (rr // BLOCK + cc // BLOCK) % 2 == 0
        record = {"expected": save(folder / "expected.png", expected), "arms": {}}
        baseline = {"13": old["authored"], "paired": paired}
        record["baselines"] = {key: {area: measure(frame, original, expected, mask)
                                      for area, mask in zones.items()} for key, frame in baseline.items()}
        strips[name] = {"original": original, "13": old["authored"]}
        for dimensions in (3, 4):
            x = design[..., :dimensions]
            fitted, pngs, metrics = {}, {}, {}
            for block in (1, 0) if reverse else (0, 1):
                select = chess if block == 0 else ~chess
                params, count = fit(original, expected, x, zones, select)
                frame = render(original, params)
                pngs[str(block)] = save(folder / f"grade-{dimensions}-{block}.png", frame)
                fitted[str(block)] = {"parameters": params.tolist(), "samples": count}
                metrics[str(block)] = {area: measure(frame, original, expected, mask & ~select)
                                       for area, mask in zones.items()}
            bounds = box_bounds(original, expected, x, [np.array(v["parameters"]) for v in fitted.values()], zones)
            record["arms"][str(dimensions)] = {"pngs": pngs, "fits": fitted, "metrics": metrics,
                                                "bounds": bounds, "passed": all(passed_image(r) for r in metrics.values())}
            strips[name][f"fit-{dimensions}"] = render(original, fitted["0"]["parameters"])
        strips[name]["authored"] = expected
        results[name] = record
        print(name, {a: r["passed"] for a, r in record["arms"].items()}, flush=True)
    board = panel(out / "compare.png", dict(sorted(strips.items())))
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "controlled": controls, "cases": results, "board": board})
    elapsed = monotonic() - start
    print(f"wall seconds: {elapsed:.2f}", flush=True)
    if elapsed > 240:
        raise TimeoutError("Run exceeded the recorded four-minute budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
