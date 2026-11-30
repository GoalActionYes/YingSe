"""Audit saved portrait exports and measure a basic-only continuation."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_portrait_manual_reach import BASIC_NAMES, LOOKS, ROLES, fit, split_regions
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, save
from spatial_render import finish_spatial


ARMS = ("13", "half", "basic", "basic_orange")


def data(path):
    return checked_json(path, digest(path))


def pixels(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"Changed audit input: {path}")
    with Image.open(path) as source:
        if source.mode != "RGB" or source.format != "PNG":
            raise ValueError(f"Unexpected image format: {path}")
        return np.asarray(source)


def report(original, intended, frames, areas):
    def region_score(mask):
        source = original[mask].astype(np.float64)
        edit = intended[mask].astype(np.float64) - source
        energy = np.linalg.norm(edit.reshape(-1)) ** 2
        absolute = np.abs(edit).mean()
        values = {role: output[mask].astype(np.float64) for role, output in frames.items()}
        checks, lamps = [], {}
        for lamp in LIGHTS:
            off, on = (values[lamp + "-" + state] for state in ("off", "on"))
            delta = on - off
            projection = float((delta.reshape(-1) @ edit.reshape(-1)) / energy) if energy else None
            bounds = dict(
                off_matches_original_mae=float(np.abs(off - source).mean()),
                on_matches_authored_mae=float(np.abs(on - (source + edit)).mean()),
                response_mae=float(np.abs(delta - edit).mean()),
                original_matches_authored_mae=float(absolute),
            )
            good = (all(bounds[key] <= 3 for key in (
                "off_matches_original_mae", "on_matches_authored_mae", "response_mae"))
                and (absolute <= 1 or projection is not None and .75 <= projection <= 1.25))
            lamps[lamp] = dict(bounds, projection=projection)
            checks.append(good)
        spreads = {state: float(np.abs(values["base-" + state] - values["captured-" + state]).mean())
                   for state in ("off", "on")}
        return dict(lights=lamps, spreads=spreads, joint=all(checks) and max(spreads.values()) <= 3)

    return {zone: region_score(mask) for zone, mask in areas.items()}


def inspect(first, second, out, base):
    actual_files = {p.relative_to(first) for p in first.rglob("*")
                    if p.is_file() and p.relative_to(first).parts[0] != "server"}
    comparison_files = {p.relative_to(second) for p in second.rglob("*")
                        if p.is_file() and p.relative_to(second).parts[0] != "server"}
    if actual_files != comparison_files or any(digest(first / p) != digest(second / p) for p in actual_files):
        raise ValueError("The two workbench runs do not have the same artifacts")
    result = data(first / "results.json")
    _, _, original, areas, _ = cohorts(base)["gros"]
    np.testing.assert_array_equal(original, pixels(first / "same.png", result["same"]))
    sample, held_out = split_regions(areas)
    expected = {name: pixels(first / f"expected-{name}.png", result["appearances"][name]["expected"])
                for name in LOOKS}
    out.mkdir()
    frames, ablation = {}, {}
    for role in ROLES:
        row = result["cases"][role]
        frames[role] = {arm: pixels(first / role / f"{arm}.png",
                                    row[arm] if arm in ("13", "half") else row[arm]["png"])
                        for arm in ARMS}
        full = pixels(first / role / "full.png", row["full"])
        wanted = expected.get(role.split("-", 1)[1], original)
        initial = tuple(row["basic"]["settings"]["basic"][name] for name in BASIC_NAMES)
        refit, _, fit_info = fit(original, full, wanted, sample, initial)
        frozen_base = {"basic": row["basic_orange"]["settings"]["basic"]}
        ablation[role] = {"refit": dict(settings=refit, fitting=fit_info), "orange_zeroed": {}}
        for arm, controls in (("refit", refit), ("orange_zeroed", frozen_base)):
            value = finish_spatial(original, full, STRENGTH, controls)
            frames[role][arm] = value
            ablation[role][arm]["png"] = save(out / f"{role}-{arm}.png", value)

    items = 0
    supplemental = {}
    for look in LOOKS:
        roles = {f"{lamp}-{state}": f"{lamp}-{look if state == 'on' else 'off'}"
                 for lamp in LIGHTS for state in ("off", "on")}
        supplemental[look] = {}
        for arm in (*ARMS, "refit", "orange_zeroed"):
            rendered = {label: frames[role][arm] for label, role in roles.items()}
            for kind, masks in (("full", areas), ("held_out", held_out)):
                recomputed = report(original, expected[look], rendered, masks)
                if arm not in ARMS:
                    supplemental[look].setdefault(arm, {})[kind] = recomputed
                    continue
                baseline = result["appearances"][look][kind][arm]
                if baseline["passed"] != all(row["joint"] for row in recomputed.values()):
                    raise ValueError(f"Independent gate mismatch: {look} {kind} {arm}")
                for zone, row in recomputed.items():
                    saved = baseline["areas"][zone]
                    for lamp in LIGHTS:
                        for key, value in row["lights"][lamp].items():
                            if value is None:
                                if saved["lights"][lamp][key] is not None:
                                    raise ValueError("Expected an undefined projection")
                            else:
                                np.testing.assert_allclose(value, saved["lights"][lamp][key], rtol=0, atol=1e-12)
                            items += 1
                    np.testing.assert_equal(row["spreads"], saved["spreads"])
                    items += 2
    json_to(out / "results.json", dict(
        matched_files=len(actual_files), recomputed_measurements=items,
        workbench_receipt=digest(first / "results.json"), script=digest(Path(__file__)),
        controls=ablation, supplemental=supplemental,
    ))
    print(f"{len(actual_files)} reproducible artifacts and {items} recomputed measurements")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for parameter in ("first", "second", "out", "base"):
        parser.add_argument(parameter, type=Path)
    args = parser.parse_args()
    inspect(args.first, args.second, args.out, args.base)
