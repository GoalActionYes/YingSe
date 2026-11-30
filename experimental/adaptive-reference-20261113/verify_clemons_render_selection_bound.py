"""Verify the exact-render bound using raw RGB8 deltas and Cartesian enumeration."""

from argparse import ArgumentParser
from itertools import combinations, product
import json
from pathlib import Path

import numpy as np

from probe_clemons_render_selection_bound import ARMS, STATES, archives, load_target
from verify_clemons_frontal_warmth import BOUNDS, crop, digest, fingerprint, project_color, strength_mix


def direct_tables(original, frames, steps, target, zone, bounds):
    plain = crop(original, target, zone, bounds)
    wanted = strength_mix(plain)
    desired = project_color(wanted - plain)
    supported = np.abs(desired).mean() >= 1
    pixels = {key: {state: [crop(frames[f"{key}-{state}"][arm], target, zone, bounds) for arm in ARMS]
                    for state in STATES} for key in steps}
    endpoints = {key: {state: [float(np.abs(image - expected).mean()) for image in pixels[key][state]]
                       for state, expected in zip(STATES, (plain, wanted))} for key in steps}
    pairs = {}
    for key, record in pixels.items():
        before, after = record["off"], record["on"]
        pairs[key] = set()
        for a, b in product(range(len(ARMS)), repeat=2):
            measured = project_color(after[b] - before[a])
            if not supported or np.abs(measured - desired).mean() > 3:
                continue
            fraction = np.vdot(measured, desired) / np.vdot(desired, desired)
            if .75 <= fraction <= 1.25:
                pairs[key].add((a, b))
    capture = {(a, b): {(i, j) for i, j in product(range(len(ARMS)), repeat=2)
                         if np.abs(project_color(pixels[b]["off"][j] - pixels[a]["off"][i])).mean() <= 3}
               for a, b in combinations(steps, 2)}
    return pixels, endpoints, pairs, capture


def enumerate_selection(tables, steps, endpoint_gate, restrict_factor):
    choices = []
    for key in steps:
        feasible = set.intersection(*(table[2][key] for table in tables))
        if endpoint_gate:
            feasible = {(a, b) for a, b in feasible if all(table[1][key]["off"][a] <= 3 and
                                                            table[1][key]["on"][b] <= 3 for table in tables)}
        if restrict_factor:
            feasible = {pair for pair in feasible if ARMS.index("factor") not in pair}
        choices.append(sorted(feasible))
    for sequence in product(*choices):
        chosen = dict(zip(steps, sequence))
        if any((chosen[a][0], chosen[b][0]) not in acceptable for table in tables
               for (a, b), acceptable in table[3].items()):
            continue
        for pixels, _, _, _ in tables:
            stack = np.stack([pixels[key][state][chosen[key][index]] for key in steps for index, state in enumerate(STATES)])
            occupancy = np.all((stack >= 16) & (stack <= 239), axis=(0, 3))
            if 2 * np.count_nonzero(occupancy) < occupancy.size:
                break
        else:
            return dict(local_pairs=[len(case) for case in choices], selection=[list(pair) for pair in sequence])
    return dict(local_pairs=[len(case) for case in choices], selection=None)


def verify(base, first, second):
    checksums = fingerprint(first)
    assert checksums == fingerprint(second)
    report = json.loads((first / "report.json").read_bytes())
    capture, factor, old, exports, new, _ = archives(base)
    bounds = json.loads(BOUNDS.read_bytes())
    searches = 0
    for target, results in report["targets"].items():
        original, paths, frames = load_target(base, capture, factor, exports, new, old["inputs"], target)
        for group, row in results["groups"].items():
            steps = row["steps"]
            tables = {zone: direct_tables(original, frames, steps, target, zone, bounds) for zone in row["zones"]}
            all_tables = list(tables.values())
            for gate, endpoint in (("original_gate", False), ("absolute_gate", True)):
                assert enumerate_selection(all_tables, steps, endpoint, False) == row[gate]
                assert enumerate_selection(all_tables, steps, endpoint, True) == row["without_factor"][gate]
                searches += 2
                for zone, table in tables.items():
                    assert enumerate_selection([table], steps, endpoint, False) == row["zones"][zone][gate]
                    searches += 1
                if row[gate]["selection"] is None:
                    continue
                for key, pair in zip(steps, row[gate]["selection"]):
                    for state, arm in zip(STATES, pair):
                        tag = f"{key}-{state}"
                        name = f"witness/{target}/{group}/{gate}/{tag}-{ARMS[arm]}.png"
                        assert checksums[name] == digest(paths[tag][ARMS[arm]])
    print(f"{len(checksums)} identical artifacts; {searches} searches verified from raw RGB8 deltas.")
    print(checksums["report.json"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    arguments = parser.parse_args()
    verify(arguments.base, arguments.first, arguments.second)
