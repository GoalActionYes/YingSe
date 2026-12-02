"""Certify the stored global maps with discrete L1 differences and recheck their scores."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_shared_look_rgb_bound import case_inputs, encode, jointly_optimal
from probe_paired_look_basis import LUTBENCH
from probe_target_mirror_chroma import checked_json, digest, json_to
from verify_reference_original_library import read_rgb, summary


def adjacent_costs(actual, expected, group, count):
    increasing = np.bincount(group, weights=np.where(expected <= actual, 1, -1), minlength=count)
    decreasing = np.bincount(group, weights=np.where(expected >= actual, 1, -1), minlength=count)
    return increasing, decreasing


def image_error(actual, desired):
    return float(np.abs(actual.reshape(-1, 3).astype(np.int32) - desired.reshape(-1, 3)).mean())


def verify_map(source, desired_source, target, desired_target, result_source, result_target, source_first):
    codes = np.concatenate((source, target))
    colors, first, group = np.unique(codes, return_index=True, return_inverse=True)
    source_group, target_group = group[:len(source)], group[len(source):]
    source_data, target_data = (image.reshape(-1, 3) for image in (desired_source, desired_target))
    frames = np.concatenate((result_source.reshape(-1, 3), result_target.reshape(-1, 3)))
    mapped = frames[first]
    np.testing.assert_array_equal(frames, mapped[group])
    for channel in range(3):
        raw = (colors >> (8 * (2 - channel))) & 255
        low, high = np.rint(raw * .2), np.rint(raw * .2 + 204)
        current = mapped[:, channel]
        assert np.all((low <= current) & (current <= high))
        sa = adjacent_costs(current[source_group], source_data[:, channel], source_group, len(colors))
        ta = adjacent_costs(current[target_group], target_data[:, channel], target_group, len(colors))
        allowed = current < high, current > low
        for can_move, ds, dt in zip(allowed, sa, ta, strict=True):
            if source_first:
                assert np.all(ds[can_move] >= 0)
                assert np.all(dt[can_move & (ds == 0)] >= 0)
            else:
                assert np.all(len(target) * ds[can_move] + len(source) * dt[can_move] >= 0)
    return 3 * len(colors)


def verify(base, first, second, out):
    paths = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    assert paths == sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    for path in paths:
        if digest(first / path) != digest(second / path):
            raise ValueError(f"Inconsistent run artifact: {path}")
    report = json.loads((first / "results.json").read_bytes())
    checks, numbers = 0, 0
    floors = {}
    gallery = base / "lutbench-published-look-run-a"
    published = checked_json(gallery / "results.json", LUTBENCH)
    for case in case_inputs(base):
        row = report["cases"][case.name]
        frames = {name: read_rgb(first / case.name / f"{name}.png", checksum)
                  for name, checksum in row["files"].items() if name != "comparison"}
        source, target = encode(case.source), encode(case.target)
        overlap = np.isin(target, np.unique(source)).reshape(case.target.shape[:2])
        comparison = {"baseline": case.baseline}
        if case.name in published["scores"]:
            single = published["fits"][case.name]["single"]
            if single["accepted"]:
                comparison["cubic"] = read_rgb(gallery / f"{case.name}-single.png", single["sha256"])
        floors[case.name] = {}
        for route in ("joint", "source-priority"):
            checks += verify_map(source, case.source_effect, target, case.target_effect,
                                 frames[f"{route}-source"], frames[route], route == "source-priority")
        for name, mask in case.masks.items():
            stats = row["regions"][name]
            if not stats["available"]:
                assert int(mask.sum()) < case.minimum_mask_pixels
                continue
            np.testing.assert_allclose(overlap[mask].mean(), stats["shared_input_fraction"], rtol=0, atol=1e-12)
            for route, frame in [("joint", frames["joint"]), ("source_priority", frames["source-priority"]),
                                 ("baseline", case.baseline)]:
                error, response = summary(frame, case.target, case.target_effect, mask)
                field = stats[route]
                np.testing.assert_allclose(error, field["mae"], rtol=0, atol=1e-12)
                if response is None:
                    assert field["projection"] is None
                else:
                    np.testing.assert_allclose(response, field["projection"], rtol=0, atol=1e-12)
                numbers += 1
            ea, eb = jointly_optimal(source, case.source_effect, target[mask.ravel()], case.target_effect[mask])
            checks += verify_map(source, case.source_effect, target[mask.ravel()], case.target_effect[mask],
                                 ea, eb, False)
            error = .5 * (image_error(ea, case.source_effect) + image_error(eb, case.target_effect[mask]))
            np.testing.assert_allclose(error, stats["equal_weight_lower_bound"], rtol=0, atol=1e-12)
            assert stats["can_rule_out_both"] == (error > 3.)
            # Grant a perfect edit on every shared pixel while keeping the old frame elsewhere.
            frozen = mask & ~overlap
            expected = case.target_effect[frozen].astype(np.int16)
            floors[case.name][name] = {
                route: float(np.abs(frame[frozen].astype(np.int16) - expected).sum() / (3 * mask.sum()))
                for route, frame in comparison.items()
            }
    evidence = {"reproduced_artifacts": len(paths), "color_channel_optimality_checks": checks,
                "picture_region_scores": numbers, "results_sha256": digest(first / "results.json"),
                "shared_pixels_only_error_floors": floors}
    json_to(out, evidence)
    print(json.dumps(evidence))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second, args.output)
