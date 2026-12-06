"""Measure paired-reference replay when known RGB pairs cover limited material colors."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import originals
from probe_authored_sparse_correspondence import fit
from probe_canon_authored_cross_scene import reference_pairs
from probe_darktable_info_balance import output_metrics
from probe_lutbench_shared_look_coverage import LUMA
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from spatial_render import finish_spatial


STRENGTH = .8
ARMS = ("neutral", "colored", "mixed")
PROTOCOL = Path(__file__).with_name("authored-neutral-anchor-ablation-protocol.md")


def choose_pixels(after, train):
    visible = after.astype(np.int16)
    luma = visible @ LUMA
    chroma = np.ptp(visible, axis=2)
    sets = (chroma <= 24, chroma >= 38, np.ones_like(train))
    points, density = {arm: [] for arm in ARMS}, {}
    for low in range(40, 221, 16):
        in_band = train & (luma >= low) & (luma < min(low+16, 221))
        available = [np.flatnonzero(in_band & eligible) for eligible in sets]
        count = min(1024, *(len(arr) for arr in available))
        density[low] = {"available": dict(zip(ARMS, map(len, available), strict=True)), "selected": count}
        if count:
            for arm, arr in zip(ARMS, available, strict=True):
                slots = np.arange(count, dtype=np.int64) * len(arr) // count
                points[arm].append(arr[slots])
    samples = {arm: np.concatenate(parts) if parts else np.empty(0, dtype=np.int64) for arm, parts in points.items()}
    return samples, density


def predictions(base, out, reverse):
    sources = originals(base)
    report = {}
    for name, refs in sorted(reference_pairs(base), reverse=reverse):
        original = sources[name]
        before = refs["unchanged"]
        yy, xx = np.indices(before.shape[:2])
        training = (xx // 16 + yy // 16) % 2 == 0
        report[name] = {}
        for phase, after in sorted(refs.items(), reverse=reverse):
            points, bins = choose_pixels(after, training)
            results = {}
            for arm, selection in points.items():
                if not training.ravel()[selection].all() or selection.size != np.unique(selection).size:
                    raise ValueError("Invalid training pixels")
                if selection.size < 20:
                    frame, stats = original, {"accepted": False, "reason": "support", "sample_count": int(selection.size)}
                else:
                    frame, stats = fit(before, after, training, selection, original)
                results[arm] = {"fit": stats, "image_sha256": save(out / f"{name}-{phase}-{arm}.png", frame)}
            report[name][phase] = {"methods": results, "matched_bins": bins}
    return {name: dict(sorted(entries.items())) for name, entries in sorted(report.items())}


def score(base, out, predictions):
    reports, boards = {}, {}
    for name, original, edited, baseline, masks, paired in cohort(base):
        wanted = finish_spatial(original, edited, STRENGTH)
        frames = {"13": {"off": baseline["unchanged"], "on": baseline["authored"]},
                  "full": {"off": original, "on": paired}}
        gates = {}
        for arm in ARMS:
            records = predictions[name]
            frames[arm] = {condition: checked_rgb(out / f"{name}-{tag}-{arm}.png",
                                                  records[tag]["methods"][arm]["image_sha256"])
                           for condition, tag in (("off", "unchanged"), ("on", "authored"))}
            np.testing.assert_array_equal(frames[arm]["off"], original)
            gates[arm] = all(record["methods"][arm]["fit"]["accepted"] for record in records.values())
        summaries = {arm: output_metrics(original, wanted, pair, masks) for arm, pair in frames.items()}
        assert summaries["full"]["joint"]
        reports[name] = {arm: {"target": metrics, "reference_fit": gates.get(arm),
                               "joint": metrics["joint"] and gates.get(arm, True)}
                         for arm, metrics in summaries.items()}
        boards[name] = {"13": frames["13"]["on"], **{arm: frames[arm]["on"] for arm in ARMS}, "expected": wanted}
    return reports, panel(out / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    frames = predictions(base, out, reverse)
    json_to(out / "predictions.json", frames)
    results, fingerprint = score(base, out, frames)
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL), "board_sha256": fingerprint,
                                   "predictions_sha256": digest(out / "predictions.json"), "cases": results})
    print(f"{monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
