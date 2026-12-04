"""Check the offline renderer proof and held-out ratings independently."""

from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path

import numpy as np

from probe_authored_portrait_axis_limits import cohort
from probe_continuous_grade_brightness_bound import BLOCK, render
from verify_sony_profile_capture_cross import measure
from verify_target_lamp_crossed_look import digest, load, read_png


def verify_bounds(original, expected, zones, dimensions, arm):
    rgb = original.astype(np.float64)
    goal = expected.astype(np.float64)
    luma = (rgb * np.array((.2126, .7152, .0722), np.float32)).sum(axis=-1, keepdims=True)
    delta = (np.broadcast_to(np.array((.065, 0, -.065), np.float32) * np.float64(255), rgb.shape),
             (rgb - luma) * .35, np.broadcast_to((luma - 127.5) * .24, rgb.shape), np.full(rgb.shape, 32))
    axes = delta[:dimensions]
    span = sum(np.abs(axis) for axis in axes)
    lo, hi = rgb - span - .01, rgb + span + .01
    interval_lo = np.rint(.2 * rgb + .8 * np.rint(lo.clip(0, 255)) - .01)
    interval_hi = np.rint(.2 * rgb + .8 * np.rint(hi.clip(0, 255)) + .01)
    interval_dist = np.maximum(interval_lo - goal, 0) + np.maximum(goal - interval_hi, 0)
    interior = (lo >= 0) & (hi <= 255)

    # Check the rounded interval at every corner on fixed, evenly spaced pixels.
    index = np.linspace(0, original.shape[0] * original.shape[1] - 1, 64, dtype=int)
    sample = original.reshape(-1, 3)[index][None]
    low, high = (x.reshape(-1, 3)[index] for x in (interval_lo, interval_hi))
    for p in product((-1, 1), repeat=dimensions):
        pixels = render(sample, p)[0]
        if ((pixels < low) | (pixels > high)).any():
            raise ValueError("A rounded corner escaped the certified bounds")

    raw = rgb - goal
    planes = []
    for row in arm["fits"].values():
        move = sum(axis * p for axis, p in zip(axes, row["parameters"], strict=True))
        sign = np.sign(raw + .8 * move) * interior
        planes.append((sign * raw, tuple(sign * axis for axis in axes)))
    for name, mask in zones.items():
        cert = arm["bounds"][name]
        count = int(interior[mask].sum())
        by_channel = interval_dist[mask].mean()
        remainder = interval_dist[mask][~interior[mask]].sum()
        estimates = [by_channel]
        for bias, slopes in planes:
            support = bias[mask].sum() - .8 * sum(abs(slope[mask].sum()) for slope in slopes)
            estimates.append((support + remainder - .91 * count) / (3 * mask.sum()))
        np.testing.assert_allclose([cert["interval"], cert["lower"]], [by_channel, max(estimates)], atol=1e-9, rtol=0)
        if cert["interior_channels"] != count:
            raise ValueError("Interior count differed")


def verify(base, run, receipt, check_proofs):
    count = 0
    read_png(run / "compare.png", receipt["board"])
    for name, original, edited, _, zones, _ in cohort(base):
        data = receipt["cases"][name]
        expected = read_png(run / name / "expected.png", data["expected"])
        src = original.astype(np.float64)
        np.testing.assert_array_equal(expected, np.rint(.2 * src + .8 * edited))
        rr, cc = np.ogrid[:src.shape[0], :src.shape[1]]
        for dimensions, arm in data["arms"].items():
            if check_proofs:
                verify_bounds(original, expected, zones, int(dimensions), arm)
            passed = []
            for tag, identity in arm["pngs"].items():
                frame = read_png(run / name / f"grade-{dimensions}-{tag}.png", identity).astype(np.float64)
                hold = (rr // BLOCK + cc // BLOCK) % 2 != int(tag)
                for region, mask in zones.items():
                    values = arm["metrics"][tag][region]
                    passed.append(measure(values, frame, expected.astype(np.float64), src, src, mask & hold,
                                          f"{name}/{dimensions}/{tag}/{region}"))
                    full_error = np.abs(frame - expected)[mask].mean()
                    if full_error + 1e-9 < arm["bounds"][region]["lower"]:
                        raise ValueError("An observed image beat the claimed lower bound")
                    count += 1
            if all(passed) != arm["passed"]:
                raise ValueError("Different held-out gate")
    return count


def audit(base, first, second, evidence):
    pr = load(first / "results.json")
    if pr != load(second / "results.json"):
        raise ValueError("Saved results changed with order")
    paths = [p.relative_to(first) for p in first.rglob("*.png")]
    if set(paths) != {p.relative_to(second) for p in second.rglob("*.png")} or any(
            digest(first/p) != digest(second/p) for p in paths):
        raise ValueError("A saved image changed with order")
    count = verify(base, first, pr, True) + verify(base, second, pr, False)
    verification = {"identical_pngs": len(paths), "zone_checks": count, "corner_controls": 4 * (8+16) * 64}
    if evidence:
        pr["verification"] = verification
        with evidence.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(pr, handle, separators=(",", ":"), sort_keys=True)
            handle.write("\n")
    print(verification)


if __name__ == "__main__":
    args = ArgumentParser(description=__doc__)
    for field in ("base", "first", "second"):
        args.add_argument(field, type=Path)
    args.add_argument("--evidence", type=Path)
    cli = args.parse_args()
    audit(cli.base, cli.first, cli.second, cli.evidence)
