"""Measure the exact RGB8 capacity of global and two-region grading."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from background_intervention import target_regions
from probe_s24_secondary_light_style import SCENES, write
from probe_shared_look_rgb_bound import encode, jointly_optimal, mae, median_intervals, score
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save


PREVIOUS = "319b02926c72e8ad4f6d68dd377f3eb98cfece2a5bda19879171b0c286647f0d"
EXPORTS = "0fb2fec2716a000072ed18f308a4e42fb9a255df484286dc9d36999f3b5b1b71"
PROTOCOL = Path(__file__).with_name("s24-secondary-light-rgb-bound-protocol.md")
MASK_REGISTRY = Path(__file__).parents[2] / "docs/research/2026-11-18-s24-mixed-light-evidence.json"
MASK_REGISTRY_SHA = "67303325cd02ff9563b3d785bc855c4b34b25f31a03fdd4dc714827602f5ee27"


def fit(codes, expected):
    """Retain two optimizers from identical training pixels and input colors."""
    pooled = jointly_optimal(codes[0], expected[0], codes[1], expected[1])
    pooled_keys, first = np.unique(np.concatenate(codes), return_index=True)
    global_fit = pooled_keys, np.concatenate(pooled)[first]
    regional_fit = [median_intervals(group, values)[:2]
                    for group, values in zip(codes, expected, strict=True)]
    return global_fit, regional_fit


def select(table, codes):
    domain, values = table
    indices = np.searchsorted(domain, codes)
    if np.any(indices == len(domain)) or not np.array_equal(domain[indices], codes):
        raise ValueError("Lookup input missing from the fitted colors")
    return values[indices]


def save_capacity(target, expected, primary, secondary):
    codes = encode(target)
    areas = (primary.ravel(), secondary.ravel())
    zones = [codes[mask] for mask in areas]
    desired = [expected.reshape(-1, 3)[mask] for mask in areas]
    global_fit, by_region = fit(zones, desired)
    optimizers = (("global", (global_fit, global_fit)), ("regional", by_region))
    results = {}
    for name, tables in optimizers:
        result = np.empty_like(expected)
        for mask, group, table in zip((primary, secondary), zones, tables, strict=True):
            result[mask] = select(table, group)
        results[name] = result
    common = np.intersect1d(by_region[0][0], by_region[1][0], assume_unique=True)
    coverage = [float(np.isin(group, common).mean()) for group in zones]
    return results, dict(colors=int(len(common)), pixel_coverages=coverage)


def held_blocks(target, expected, primary, secondary):
    y, x = np.indices(target.shape[:2], sparse=True)
    checker = ((y // 16 + x // 16) % 2 == 0).ravel()
    before = encode(target)
    after = expected.reshape(-1, 3)
    zones = (primary.ravel(), secondary.ravel())
    parts = [(zone & fold) for zone in zones for fold in (checker, ~checker)]
    supported = None
    for part in parts:
        keys, counts = np.unique(before[part], return_counts=True)
        valid = keys[counts >= 8]
        supported = valid if supported is None else np.intersect1d(supported, valid, assume_unique=True)
    common = np.isin(before, supported)
    rounds = []
    for train in (checker, ~checker):
        train_parts = [zone & train & common for zone in zones]
        validation = [zone & ~train & common for zone in zones]
        coverage = [float(mask.sum() / (zone & ~train).sum())
                    for mask, zone in zip(validation, zones, strict=True)]
        qualified = len(supported) >= 128 and min(coverage) >= .10
        detail = dict(test_pixels=[int(mask.sum()) for mask in validation], coverage=coverage,
                      admitted=bool(qualified), passed=False)
        if len(supported):
            global_fit, regional = fit([before[mask] for mask in train_parts],
                                       [after[mask] for mask in train_parts])
            global_mae = [mae(select(global_fit, before[mask]), after[mask]) for mask in validation]
            regional_mae = [mae(select(table, before[mask]), after[mask])
                            for table, mask in zip(regional, validation, strict=True)]
            improvement = [a - b for a, b in zip(global_mae, regional_mae, strict=True)]
            detail.update(global_mae=global_mae, regional_mae=regional_mae,
                          equal_zone_improvement=float(np.mean(improvement)),
                          passed=bool(qualified and np.mean(improvement) >= .5 and min(improvement) >= -.5))
        rounds.append(detail)
    return dict(shared_colors=int(len(supported)), folds=rounds,
                repeatable=all(row["passed"] for row in rounds))


def synthetic_check():
    target = np.full((2, 4, 3), 100, np.uint8)
    mask = np.zeros(target.shape[:2], bool)
    mask[0, 0] = True
    expected = np.full_like(target, 110)
    for changed in (False, True):
        if changed:
            expected[mask] = 130
        frames, _ = save_capacity(target, expected, ~mask, mask)
        pooled = frames["global"]
        assert len(np.unique(pooled)) == 1
        loss = (mae(pooled[mask], expected[mask]) + mae(pooled[~mask], expected[~mask])) / 2
        assert loss == (10 if changed else 0)
        assert np.array_equal(frames["regional"], expected)


def run(base, folder, reverse=False):
    started = monotonic()
    synthetic_check()
    parent = base / "s24-secondary-light-style-a"
    earlier = checked_json(parent / "results.json", PREVIOUS)
    exports = checked_json(parent / "export-receipt.json", EXPORTS)["workbench"]
    masks = base / "s24-mixed-light-index-v1"
    mask_receipt = checked_json(MASK_REGISTRY, MASK_REGISTRY_SHA)
    if earlier["strength"] != .8:
        raise ValueError("Expected fixed 80% grade")
    folder.mkdir()
    rows = {}
    for key in reversed(SCENES) if reverse else SCENES:
        style = earlier["scenes"][key]["styles"]["3"]
        if not style["admitted"]:
            raise ValueError(f"Previously admitted comparison changed for {key}")
        masks_hash = mask_receipt["cases"][key]["files"]["masks"]["sha256"]
        mask_path = masks / f"{key}.png"
        if digest(mask_path) != masks_hash:
            raise ValueError(f"Previously registered mask changed for {key}")
        with Image.open(mask_path) as image:
            secondary = np.asarray(image.convert("L")) != 0
        primary = ~secondary
        hashes = dict(target=exports["targets"][key], expected=style["png"]["expected"],
                      quadratic=style["png"]["own_fit"], mask=masks_hash)
        target = checked_rgb(parent / "inputs" / key / "target.png", hashes["target"])
        expected = checked_rgb(parent / f"{key}-3-expected.png", hashes["expected"])
        baseline = checked_rgb(parent / f"{key}-3-own-fit.png", hashes["quadratic"])
        if (target.shape != (1500, 2000, 3) or target.shape != expected.shape
                or baseline.shape != target.shape or secondary.shape != target.shape[:2]
                or int(secondary.sum()) != earlier["scenes"][key]["secondary_pixels"]):
            raise ValueError(f"Previously registered working geometry changed for {key}")
        out, shared = save_capacity(target, expected, primary, secondary)
        held = held_blocks(target, expected, primary, secondary)
        regions = dict(whole=np.ones_like(secondary), primary=primary, secondary=secondary,
                       neutral_proxy=target_regions(target, secondary)["neutral_proxy"])
        scores = {arm: {name: score(image, target, expected, mask) for name, mask in regions.items()}
                  for arm, image in dict(quadratic=baseline, **out).items()}
        a, b = (scores["global"][name]["mae"] for name in ("primary", "secondary"))
        c, d = (scores["regional"][name]["mae"] for name in ("primary", "secondary"))
        equal = (a + b) / 2
        decision = "attainable" if max(a, b) <= 3. else ("excluded" if equal > 3. else "undecided")
        print(f"{key}: shared {decision} ({a:.3f}, {b:.3f}); regional ({c:.3f}, {d:.3f}); "
              f"held repeatable={held['repeatable']}", flush=True)
        png = {arm: save(folder / f"{key}-{arm}.png", image) for arm, image in out.items()}
        gray_mask = np.repeat(np.where(secondary[..., None], 255, 0).astype(np.uint8), 3, axis=-1)
        board = panel(folder / f"{key}-compare.png", {
            "input": {"style 1": target, "expected style 3": expected, "secondary mask": gray_mask},
            "replay": {"quadratic": baseline, "exact RGB": out["global"], "RGB + mask": out["regional"]},
        })
        rows[key] = dict(inputs=hashes, shared=shared, held=held, scores=scores,
                         global_equal_zone_mae=equal, regional_equal_zone_mae=(c+d)/2,
                         verdict=decision, artifacts=dict(png, panel=board))
    if monotonic() - started > 180:
        raise TimeoutError("Exceeded capacity check budget")
    write(folder / "results.json", dict(previous_sha256=PREVIOUS, export_sha256=EXPORTS,
                                         protocol_sha256=digest(PROTOCOL), scenes=dict(sorted(rows.items()))))
    print(f"Elapsed: {monotonic() - started:.2f} s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base.resolve(), args.folder.resolve(), args.reverse)
