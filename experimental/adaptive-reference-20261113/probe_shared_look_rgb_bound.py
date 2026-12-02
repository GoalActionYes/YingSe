"""Offline exact RGB8 lower bounds for jointly replaying a reference and another scene."""
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import numpy as np

from probe_certified_library_look import PREVIOUS, checked_receipts
from probe_lutbench_shared_look_coverage import DONORS, LOOKS
from probe_paired_look_basis import LUTBENCH, LUT_RECEIPT
from probe_reference_original_library import repid_frame
from probe_repid_shared_temperature_replay import PAIRS
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial


CPU_BUDGET = 180


@dataclass
class Case:
    name: str
    source: np.ndarray
    source_effect: np.ndarray
    target: np.ndarray
    target_effect: np.ndarray
    masks: dict
    baseline: np.ndarray
    minimum_mask_pixels: int


def encode(photo):
    rgb = photo.reshape(-1, 3).astype(np.uint32)
    return (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]


def limits(codes, channel):
    value = ((codes >> (8 * (2 - channel))) & 255).astype(np.int32)
    return (value + 2) // 5, (value + 1022) // 5


def groups(codes):
    return np.unique(codes, return_inverse=True, return_counts=True)


def median_intervals(codes, desired):
    keys, _, counts = groups(codes)
    starts = np.r_[0, counts.cumsum(dtype=np.int64)[:-1]]
    values = desired.reshape(-1, 3)
    low, high = np.empty((len(keys), 3), np.uint8), np.empty((len(keys), 3), np.uint8)
    for channel in range(3):
        order = np.lexsort((values[:, channel], codes))
        line = values[order, channel]
        bottom, top = limits(keys, channel)
        low[:, channel] = np.clip(line[starts + (counts - 1) // 2], bottom, top)
        high[:, channel] = np.clip(line[starts + counts // 2], bottom, top)
    return keys, low, high


def jointly_optimal(first_codes, first_expected, second_codes, second_expected):
    values = np.concatenate((first_expected.reshape(-1, 3), second_expected.reshape(-1, 3)))
    codes = np.concatenate((first_codes, second_codes))
    weight = np.r_[np.full(len(first_codes), len(second_codes), dtype=np.int64),
                   np.full(len(second_codes), len(first_codes), dtype=np.int64)]
    keys, inv, counts = groups(codes)
    end = counts.cumsum(dtype=np.int64)
    start = np.r_[0, end[:-1]]
    realized = np.empty_like(values)
    for channel in range(3):
        order = np.lexsort((values[:, channel], codes))
        accum = np.r_[0, weight[order].cumsum(dtype=np.int64)]
        middle = accum[start] + (accum[end] - accum[start] + 1) // 2
        item = np.searchsorted(accum, middle, side="left") - 1
        bottom, top = limits(keys, channel)
        color = np.clip(values[order[item], channel], bottom, top)
        realized[:, channel] = color[inv]
    return realized[:len(first_codes)], realized[len(first_codes):]


def source_priority(source, source_expected, target, target_expected):
    a, low, high = median_intervals(source, source_expected)
    b, median, _ = median_intervals(target, target_expected)
    matched, src_idx, trg_idx = np.intersect1d(a, b, assume_unique=True, return_indices=True)
    median[trg_idx] = median[trg_idx].clip(low[src_idx], high[src_idx])
    low[src_idx] = median[trg_idx]
    return low[np.searchsorted(a, source)], median[np.searchsorted(b, target)], matched


def mae(a, b):
    return float(np.abs(np.subtract(a, b, dtype=np.int16)).mean())


def score(actual, original, expected, region):
    start, end, candidate = (image[region].astype(np.int64) for image in (original, expected, actual))
    wanted, got = end - start, candidate - start
    amount = float(np.abs(wanted).mean())
    ideal = int(np.sum(wanted * wanted))
    return {"mae": mae(candidate, end),
            "projection": float(np.sum(wanted * got) / ideal) if amount >= 1 else None,
            "pixels": int(np.count_nonzero(region))}


def direct_controls():
    rgb = np.array([[[50, 50, 50], [50, 50, 50]]], dtype=np.uint8)
    first = np.array([[[40, 40, 40], [80, 80, 80]]], dtype=np.uint8)
    second = np.array([[[70, 70, 70], [70, 70, 70]]], dtype=np.uint8)
    code = encode(rgb)
    a, b = jointly_optimal(code, first, code, second)
    assert (mae(a, first) + mae(b, second)) / 2 == 10
    p, q, _ = source_priority(code, first, code, second)
    assert np.all(p == 70) and np.all(q == 70)
    replays = np.arange(256, dtype=np.int32)
    for x in (0, 37, 128, 215, 255):
        reasons = (x + 4 * replays + 2) // 5
        bottom, top = limits(np.array([x << 16], dtype=np.uint32), 0)
        np.testing.assert_array_equal(np.unique(reasons), np.arange(bottom[0], top[0] + 1))


def checked_areas(folder, archive, label):
    areas = {}
    for name, count in archive["scores"][label]["coverage"].items():
        path = folder / f"area-{name}.png"
        region = checked_rgb(path, digest(path))[..., 0] > 0
        assert int(region.sum()) == count
        areas[name] = region
    return areas


def case_inputs(base):
    repid, receipt, warm, warm_inputs, warm_exports = checked_receipts(base)
    saved = base / "reference-original-library-a"
    archive = checked_json(saved / "results.json",
                           "e8079d89e3ac3d90a264a803bebef4fea5f3784b12a53e0c5330ed1527366a4b")
    for donor, target_id in PAIRS:
        label = f"repid-{target_id}"
        first = repid_frame(repid, receipt, donor, "original")
        second = repid_frame(repid, receipt, target_id, "original")
        ref = finish_spatial(first, repid_frame(repid, receipt, donor, "plus25"), .8)
        desired = checked_rgb(saved / label / "desired-plus25.png",
                              archive["scores"][label]["scenes"]["plus25"]["expected_sha256"])
        old = checked_rgb(saved / label / "plus25.png", archive["render"][label]["plus25"]["sha256"])
        yield Case(label, first, ref, second, desired, checked_areas(saved / label, archive, label), old, 256)
    for family in ("mit", "gros"):
        label = f"{family}-png"
        first, after = (checked_rgb(warm / "inputs" / family / "png" / f"{role}.png",
                                    warm_inputs[family]["png"][role]["input"]) for role in ("base-off", "base-on"))
        second = checked_rgb(warm / "inputs" / family / "target.png", warm_inputs[family]["target"]["input"])
        desired = checked_rgb(saved / label / "desired-base-on.png",
                              archive["scores"][label]["scenes"]["base-on"]["expected_sha256"])
        old = checked_rgb(saved / label / "base-on.png", archive["render"][label]["base-on"]["sha256"])
        yield Case(label, first, finish_spatial(first, after, .8), second, desired,
                   checked_areas(saved / label, archive, label), old, 256)

    root = base / "lutbench-published-look-run-a"
    picture = checked_json(root / "results.json", LUTBENCH)
    receipts = checked_json(root / "render-receipt.json", LUT_RECEIPT)
    for target, donor in DONORS.items():
        first, second = (checked_rgb(root / "input" / f"{name}-original.png",
                                     picture["crops"][name]["original"]) for name in (donor, target))
        for mode in LOOKS:
            source, target_score = (checked_rgb(root / "input" / f"{name}-{mode}.png",
                                                picture["crops"][name][mode]) for name in (donor, target))
            label = f"{target}-{mode}"
            baseline = checked_rgb(root / "13" / "cases" / target / f"{mode}.png",
                                   receipts["exports"]["13"]["outputs"][target][mode]["output"])
            with np.load(root / label / "regions.npz", allow_pickle=False) as masks:
                areas = {name: masks[name] for name in masks}
            yield Case(label, first, finish_spatial(first, source, .8), second,
                       finish_spatial(second, target_score, .8), areas, baseline, 64)


def summarize_case(case, out):
    a, b = encode(case.source), encode(case.target)
    jp, jt = jointly_optimal(a, case.source_effect, b, case.target_effect)
    rp, rt, shared = source_priority(a, case.source_effect, b, case.target_effect)
    overlap = np.isin(b, shared).reshape(case.target.shape[:2])
    joint, source_first = (frame.reshape(case.target.shape) for frame in (jt, rt))
    shared_checks = {}
    for label, region in case.masks.items():
        if np.count_nonzero(region) < case.minimum_mask_pixels:
            shared_checks[label] = {"available": False, "pixels": int(region.sum())}
            continue
        if label == "whole":
            bound_source, bound_target = jp, jt
        else:
            bound_source, bound_target = jointly_optimal(a, case.source_effect, b[region.ravel()],
                                                         case.target_effect[region])
        bound = (mae(bound_source, case.source_effect.reshape(-1, 3)) +
                 mae(bound_target, case.target_effect[region])) / 2
        shared_checks[label] = {
            "available": True, "equal_weight_lower_bound": bound, "can_rule_out_both": bound > 3.,
            "shared_input_fraction": float(overlap[region].mean()),
            "joint": score(joint, case.target, case.target_effect, region),
            "source_priority": score(source_first, case.target, case.target_effect, region),
            "baseline": score(case.baseline, case.target, case.target_effect, region),
        }
    folder = out / case.name
    folder.mkdir()
    frames = {"joint-source": jp.reshape(case.source.shape), "joint": joint,
              "source-priority-source": rp.reshape(case.source.shape), "source-priority": source_first}
    hashes = {label: save(folder / f"{label}.png", frame) for label, frame in frames.items()}
    hashes["comparison"] = panel(folder / "comparison.png", {case.name: {
        "target": case.target, "previous": case.baseline, "joint oracle": joint,
        "source-priority oracle": source_first, "expected": case.target_effect}})
    return {"source_mae": {"joint": mae(jp, case.source_effect.reshape(-1, 3)),
                          "source_priority": mae(rp, case.source_effect.reshape(-1, 3))},
            "source_shared_fraction": float(np.isin(a, shared).mean()), "shared_keys": len(shared),
            "regions": shared_checks, "files": hashes}


def run(base, out, reverse):
    began = monotonic()
    direct_controls()
    out.mkdir()
    cases = list(case_inputs(base))
    records = {}
    for case in reversed(cases) if reverse else cases:
        records[case.name] = summarize_case(case, out)
        if monotonic() - began > CPU_BUDGET:
            raise TimeoutError("Exceeded fixed CPU time")
    json_to(out / "results.json", {"cases": {name: records[name] for name in sorted(records)}})
    print(f"{len(cases)} directions in {monotonic()-began:.2f}s.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.out, args.reverse)
