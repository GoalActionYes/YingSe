"""Determine whether exact existing renders suffice with per-reference offline selection."""

from argparse import ArgumentParser
from itertools import combinations, product
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np

from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, crop, digest, project_color, rgb, strength_mix


CAPTURE_REPORT = "e852ad639abff2bd8df348552a75946a92b790831a84b219b87bb108fffeb1c3"
CAPTURE_EXPORTS = "9d2cad6607dbaee560d0f10d91f87be5d981f0c7cb32cd847f8445fd7c166684"
FACTOR_REPORT = "3c638056f9f19e1362054fa0f17939176a6471539108f9065d1f46fde557690b"
DETAIL_REPORT = "9bd15320d7eb0c56ebcc48ac0bfbc264dcf6145d4aecf86f494d2b7207c6c076"
REGIONS_REPORT = "0f8508e2b6d195d5c42a5e145590435d3c9f4247883170cf52bf3679ccdad88a"
ARMS = ("stable", "13", "factor", "original")
STATES = ("off", "on")


def archives(base):
    capture = base / "clemons-frontal-warmth-a"
    factor = base / "reference-global-gain-factorization-a"
    results = json_from(capture / "results.json", CAPTURE_REPORT)
    exports = json_from(capture / "exports.json", CAPTURE_EXPORTS)
    new = json_from(factor / "results.json", FACTOR_REPORT)
    detail = json_from(base / "reference-detail-power-a/run-a.json", DETAIL_REPORT)
    if results["strength"] != .8 or new["strength"] != .8 or results["exports"] != CAPTURE_EXPORTS:
        raise ValueError("Changed strength or export receipt")
    return capture, factor, results, exports, new, detail


def load_target(base, capture, factor, exports, new, registered, target):
    target_path = base / "portrait-white-balance-choice-a/inputs" / f"{target}.png"
    target_hash = exports["13"]["targets"][target]
    original = rgb(target_path, target_hash)
    for arm in ARMS[:2]:
        receipt = exports[arm]
        assert receipt["targets"][target] == target_hash
        same = capture / arm / f"identity-{target_hash}.png"
        np.testing.assert_array_equal(rgb(same, receipt["identities"][target_hash]), original)
    paths, images = {}, {}
    for key, states in registered.items():
        for state in STATES:
            case = f"{key}-{state}"
            paths[case] = {}
            images[case] = {}
            input_hash = states[state]
            assert digest(capture / "inputs" / f"{case}.png") == input_hash
            for arm in ARMS[:2]:
                row = exports[arm]["outputs"][target][case]
                assert row["reference"] == input_hash
                paths[case][arm] = capture / arm / "cases" / target / f"{case}.png"
                images[case][arm] = rgb(paths[case][arm], row["output"])
            row = new["exports"]["clemons"][target][case]
            assert row["baseline"] == exports["13"]["outputs"][target][case]["output"]
            paths[case]["factor"] = factor / "clemons" / target / f"{case}.png"
            images[case]["factor"] = rgb(paths[case]["factor"], row["output"])
            paths[case]["original"] = target_path
            images[case]["original"] = original
            assert all(image.shape == original.shape for image in images[case].values())
    return original, paths, images


def measure(original, steps, target, zone, bounds, images):
    before = crop(original, target, zone, bounds).reshape(-1, 3)
    expected = strength_mix(before)
    colors = np.stack([[np.stack([crop(images[f"{key}-{state}"][arm], target, zone, bounds).reshape(-1, 3)
                                 for arm in ARMS]) for state in STATES] for key in steps])
    endpoints = np.stack((before, expected))
    endpoint_mae = np.abs(colors - endpoints[None, :, None, :, :]).mean(axis=(-1, -2))
    valid = ((colors >= 16) & (colors <= 239)).all(axis=-1)
    position = project_color(colors)
    desired = project_color(expected - before)
    responses = position[:, 1, None] - position[:, 0, :, None]
    errors = np.abs(responses - desired).mean(axis=(-1, -2))
    projected = np.zeros(errors.shape)
    meaningful = np.abs(desired).mean() >= 1
    if meaningful:
        projected = np.einsum("abcij,ij->abc", responses, desired) / np.vdot(desired, desired)
    allowed = meaningful & (projected >= .75) & (projected <= 1.25) & (errors <= 3.)
    off = position[:, 0]
    distances = {(a, b): np.abs(off[a, :, None] - off[b, None, :]).mean(axis=(-1, -2))
                 for a, b in combinations(range(len(steps)), 2)}
    return dict(allowed=allowed, distances=distances, valid=valid, endpoint_mae=endpoint_mae)


def check_archived_groups(regions, target, group, old, new):
    archived = (old["scores"][target][group]["stable"], old["scores"][target][group]["13"],
                new["clemons"][target][group]["candidate"])
    for arm, rows in enumerate(archived):
        for zone, prior in rows.items():
            item = regions[zone]
            assert item["allowed"][:, arm, arm].tolist() == [row["passed"] for row in prior["styles"].values()]
            distances = [entry[arm, arm] for entry in item["distances"].values()]
            np.testing.assert_allclose(distances, [row["chroma"] for row in prior["capture"].values()], atol=1e-9)
            common = item["valid"][:, :, arm].all(axis=(0, 1)).mean()
            np.testing.assert_allclose(common, prior["diagnostic"]["common"], atol=1e-12)


def search_inputs(regions, endpoints):
    choices = [row["allowed"].copy() for row in regions]
    if endpoints:
        for allowed, row in zip(choices, regions):
            off, on = (row["endpoint_mae"][:, index] <= 3 for index in (0, 1))
            allowed &= off[:, :, None] & on[:, None, :]
    joint = np.logical_and.reduce(choices)
    options = [[tuple(int(v) for v in pair) for pair in np.argwhere(row)] for row in joint]
    key_pairs = regions[0]["distances"].keys()
    transit = {key: np.logical_and.reduce([row["distances"][key] <= 3 for row in regions]) for key in key_pairs}
    return options, transit


def pair_support(zone, step, off, on):
    return zone["valid"][step, 0, off] & zone["valid"][step, 1, on]


def find_selection(zones, options, transit, chosen=(), support=None):
    step = len(chosen)
    if step == len(options):
        return chosen
    for off, on in options[step]:
        if any(not transit[prior, step][other_off, off] for prior, (other_off, _) in enumerate(chosen)):
            continue
        common = [pair_support(zone, step, off, on) for zone in zones]
        if support is not None:
            common = [a & b for a, b in zip(common, support)]
        if all(part.mean() >= .5 for part in common):
            result = find_selection(zones, options, transit, chosen + ((off, on),), common)
            if result is not None:
                return result
    return None


def exhaustive_selection(zones, options, transit):
    for sequence in product(*options):
        if not all(matrix[sequence[a][0], sequence[b][0]] for (a, b), matrix in transit.items()):
            continue
        if all(np.logical_and.reduce([pair_support(zone, step, *pair)
                                     for step, pair in enumerate(sequence)]).mean() >= .5 for zone in zones):
            return sequence
    return None


def select(zones, endpoints, check, without_factor=False):
    options, transit = search_inputs(zones, endpoints)
    if without_factor:
        factor = ARMS.index("factor")
        options = [[pair for pair in step if factor not in pair] for step in options]
    selected = find_selection(zones, options, transit)
    assert (not check) or selected == exhaustive_selection(zones, options, transit)
    return dict(local_pairs=[len(arm) for arm in options], selection=selected)


def save_witness(result, target, group, key, steps, paths, out):
    selected = result["selection"]
    if selected is None:
        return
    folder = out / "witness" / target / group / key
    folder.mkdir(parents=True)
    for step, pair in zip(steps, selected):
        for state, choice in zip(STATES, pair):
            label = f"{step}-{state}"
            arm = ARMS[choice]
            copyfile(paths[label][arm], folder / f"{label}-{arm}.png")


def same_score_pairs(detail):
    rows = detail["records"]["clemons"]
    pairs = []
    for off, on in product(rows, repeat=2):
        first, second = (rows[key][state]["scores"]["png"]["center"] for key, state in ((off, "off"), (on, "on")))
        if off != on and first is not None and second is not None and abs(first - second) <= .015:
            pairs.append(dict(off=off, on=on, distance=abs(first - second), color_index=[first, second]))
    return pairs


def matches_with_endpoints(pairs, ranges):
    matches = []
    for row in pairs:
        result = {}
        for state in STATES:
            key = row[state]
            result[state] = [arm for arm, mae in ranges[key][state].items() if mae <= 3]
        matches.append({**row, "absolute_endpoint_arms": result})
    return matches


def run(base, destination, check):
    start = monotonic()
    capture, factor, old, exports, new, detail = archives(base)
    bounds = json_from(BOUNDS, REGIONS_REPORT)
    matching = same_score_pairs(detail)
    destination.mkdir()
    result = {"arm_order": ARMS, "targets": {}}
    for target in ("gros", "linus"):
        original, paths, images = load_target(base, capture, factor, exports, new, old["inputs"], target)
        groups, ranges = {}, {}
        for group, archived_zones in old["scores"][target].items():
            steps = sorted(key for key in old["inputs"] if key.startswith(group + "-"))
            assert len(steps) == 5
            regions = {zone: measure(original, steps, target, zone, bounds, images) for zone in archived_zones["13"]}
            check_archived_groups(regions, target, group, old, new)
            zone_rows = list(regions.values())
            absolute_mae = np.maximum.reduce([row["endpoint_mae"] for row in zone_rows])
            for step, values in zip(steps, absolute_mae):
                ranges[step] = {state: dict(zip(ARMS, values[index].tolist())) for index, state in enumerate(STATES)}
            full = {key: select(zone_rows, add_endpoints, check)
                    for key, add_endpoints in (("original_gate", False), ("absolute_gate", True))}
            without_factor = {key: select(zone_rows, add_endpoints, check, without_factor=True)
                              for key, add_endpoints in (("original_gate", False), ("absolute_gate", True))}
            for key, selection in full.items():
                save_witness(selection, target, group, key, steps, paths, destination)
            zones = {zone: {"original_gate": select([row], False, check),
                            "absolute_gate": select([row], True, check),
                            "best_endpoint_mae": row["endpoint_mae"].min(axis=2).tolist()}
                     for zone, row in regions.items()}
            groups[group] = {"steps": steps, **full, "without_factor": without_factor, "zones": zones}
        result["targets"][target] = {"groups": groups, "endpoint_mae": ranges,
                                      "matched_scalar": matches_with_endpoints(matching, ranges)}
        if monotonic() - start > 120:
            raise TimeoutError("Offline search exceeded CPU budget")
    with (destination / "report.json").open("x", encoding="utf-8", newline="\n") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(json.dumps({target: {group: {key: value[key] for key in ("original_gate", "absolute_gate")}
                              for group, value in row["groups"].items()} for target, row in result["targets"].items()}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--check-exhaustive", action="store_true")
    args = parser.parse_args()
    run(args.base, args.destination, args.check_exhaustive)
