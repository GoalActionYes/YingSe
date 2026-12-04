"""Check whether any predefined exposure can fit both published target regions."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_agx_authored_highlights import PAIR, canonical_json, masks
from probe_agx_known_profile_bridge import EXPOSURES, WORKBENCH_SHA, digest, render, rgb, verify_profile


PROTOCOL = Path(__file__).with_name("agx-known-profile-regional-range-protocol.md")


def sweep(source, previous, output, reverse):
    verify_profile(source)
    archived = previous / "results.json"
    if digest(archived) != WORKBENCH_SHA:
        raise ValueError("Frozen baseline changed")
    contracts = json.loads(archived.read_bytes())["input_sha256"]
    output.mkdir()
    summary = {}
    names = tuple(PAIR)
    for name in reversed(names) if reverse else names:
        original = rgb(previous / "inputs" / f"{name}-before.png", contracts[name]["before"])
        author = rgb(previous / "inputs" / f"{name}-after.png", contracts[name]["after"])
        expected = (original.astype(np.int16) + 4 * author.astype(np.int16) + 2) // 5
        np.testing.assert_array_equal(expected, rgb(previous / name / "expected.png"))
        regions = masks(name, original.shape)
        ordered_regions = ("highlight", "shadow")
        chunks = [original[regions[area]] for area in ordered_regions]
        truth = [expected[regions[area]].astype(np.int32) for area in ordered_regions]
        colors = np.concatenate(chunks, axis=0)
        streams = render(source, colors, EXPOSURES)
        measured = {}
        for ev, frame in zip(EXPOSURES, streams, strict=True):
            # At 80%, integer inputs produce fifths. There are no half-way ties.
            mixed = (colors.astype(np.int32) + 4 * frame.astype(np.int32) + 2) // 5
            detail = {}
            for area, before, wanted, found in zip(
                ordered_regions, chunks, truth, np.split(mixed, [len(chunks[0])]), strict=True
            ):
                desired = wanted - before
                actual = found - before
                magnitude = float(np.abs(desired).mean())
                error = float(np.abs(found - wanted).mean())
                size = int(np.sum(desired * desired, dtype=np.int64))
                projection = None
                if magnitude >= 1:
                    projection = float(np.sum(desired * actual, dtype=np.int64) / size)
                detail[area] = {"mae": error, "expected_mae": magnitude, "projection": projection,
                                "passes": error <= 3 and (projection is None or .75 <= projection <= 1.25)}
            measured[ev] = detail

        by_region = {area: [ev for ev, values in measured.items() if values[area]["passes"]]
                     for area in ordered_regions}
        joint = sorted(set(by_region["highlight"]).intersection(by_region["shadow"]))
        minimum = {area: min(measured.items(), key=lambda sample: sample[1][area]["mae"])[0]
                   for area in ordered_regions}
        summary[name] = {"regions": by_region, "minimum_mae_ev": minimum,
                         "two_region_pass": joint, "score_by_ev": measured}

    canonical_json(output / "results.json", {"cases": summary, "protocol_sha256": digest(PROTOCOL)})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    sweep(args.source, args.previous, args.output, args.reverse)
