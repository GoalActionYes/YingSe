"""Measure cross-portrait color transfer with the published full illumination frames."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
import torch

from probe_near_ps_real_light_response import (
    PEOPLE, REVISION, display, linear, measure_zones, read_capture, regions, render,
)
from probe_target_mirror_chroma import digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("near-ps-all-lit-protocol.md")
GAINS = np.array([1.10, 1.02, .93])
TAGS = {"base": "all_jpg", "mask": "mask_raw"}


def run(base, out, reverse):
    manifest = base / "near-ps-portrait-intake-v1/tree.json"
    tree = json.loads(manifest.read_bytes())
    if tree["sha"] != REVISION or tree["truncated"]:
        raise ValueError("Changed published source index")
    entries = {row["path"]: row for row in tree["tree"] if row["type"] == "blob"}
    photos = {person: read_capture(base / "near-ps-real-light-20261206", entries, person, TAGS)
              for person in PEOPLE}

    torch.set_num_threads(2)
    engine = SpatialEngine("multiref-v1")
    out.mkdir()
    scores, boards = {}, {}
    for person in sorted(photos, reverse=reverse):
        donor, = set(photos) - {person}
        target = photos[person][0]["base"]
        reference = photos[donor][0]["base"]
        digital = display(linear(reference) * GAINS)
        expected = finish_spatial(target, display(linear(target) * GAINS), .8)
        identity = render(engine, target, target, .8)
        np.testing.assert_array_equal(identity, target)
        zones = regions(photos[person][0]["mask"])
        case = {"same-image": save(out / f"{person}-identity.png", identity), "strengths": {}}
        for arm, strength in (("13", .8), ("half", .4)):
            unedited = render(engine, target, reference, strength)
            edited = render(engine, target, digital, strength)
            phases = {
                "unchanged-reference": measure_zones(unedited, target, target, zones),
                "edited-reference": measure_zones(edited, target, expected, zones),
                "edit-increment": measure_zones(edited, target, expected, zones, before=unedited),
            }
            measurable = all(row.get("projection") is not None
                             for row in phases["edit-increment"]["metrics"].values())
            case["strengths"][arm] = {"results": phases, "edit_measurable": measurable,
                                     "passed": measurable and all(p["passed"] for p in phases.values()),
                                     "outputs": {
                                         label: save(out / f"{person}-{arm}-{label}.png", image)
                                         for label, image in (("base", unedited), ("edited", edited))
                                     }}
            if arm == "13":
                boards[f"{person}/original ref"] = {"target": target, "reference": reference,
                                                   "13": unedited, "expected": target}
                boards[f"{person}/edited ref"] = {"target": target, "reference": digital,
                                                 "13": edited, "expected": expected}
        scores[person] = case
    json_to(out / "evidence.json", {
        "checkpoint_sha256": engine.checkpoint_sha, "protocol_sha256": digest(PROTOCOL),
        "source_manifest_sha256": digest(manifest), "gains_linear_srgb": GAINS.tolist(),
        "sources": {person: photos[person][1] for person in PEOPLE},
        "results": dict(sorted(scores.items())),
        "board_sha256": panel(out / "compare.png", dict(sorted(boards.items()))),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
