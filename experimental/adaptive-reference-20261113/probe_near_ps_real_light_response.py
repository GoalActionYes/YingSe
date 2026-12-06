"""Compare actual captured lighting and a matched digital grade in the frozen two-input model."""

from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import torch

from audit_near_ps_lights import REVISION
from probe_gros_mid_lamp_interpolation import linear
from probe_lightstage_face_intake import display
from probe_lightstage_two_input import render
from probe_portrait_published_edits import diagnose_alignment
from probe_signature_portrait_opposed_grades import measure, passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial
from triplet_color import to_srgb


PEOPLE = ("Human1", "Human2")
TAGS = {"same-lamp": "jpg_0007", "changed-lamp": "jpg_0008", "mask": "mask_raw"}
PROTOCOL = Path(__file__).with_name("near-ps-real-light-response-protocol.md")


def read_capture(root, entries, person, tags=TAGS):
    subjects, hashes = {}, {}
    for tag, code in tags.items():
        path = root / f"{person}-{code}.png"
        entry = entries[f"Datasets/{person}/photometric_sample_{code}.png"]
        raw = path.read_bytes()
        if len(raw) != entry["size"] or sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != entry["sha"]:
            raise ValueError(f"Changed published file: {path}")
        with Image.open(path) as image:
            if tag == "mask":
                if image.size != (2601, 1732):
                    raise ValueError(f"Unexpected mask size: {path}")
                picture = image.convert("L").resize((640, 427), Image.Resampling.NEAREST)
            else:
                if image.size != (5184, 3456) or image.mode != "RGB":
                    raise ValueError(f"Unexpected capture size or mode: {path}")
                picture, color = to_srgb(image)
                hashes[f"{tag}-color"] = color
                picture = picture.resize((640, 427), Image.Resampling.LANCZOS)
            subjects[tag] = np.array(picture)
        hashes[tag] = digest(path)
    return subjects, hashes


def regions(mask):
    visible = mask > 127
    yy, xx = np.indices(mask.shape)
    rows, cols = np.where(visible)
    x = (xx - cols.min()) / (cols.max() - cols.min())
    y = (yy - rows.min()) / (rows.max() - rows.min())
    face = visible & (x > .1) & (x < .9) & (y > .35) & (y < .65)
    return {"face": face, "left": face & (x < .5), "right": face & (x >= .5)}


def measure_zones(output, original, answer, zones, before=None):
    valid = ((original >= 4) & (original <= 251) & (answer >= 4) & (answer <= 251)).all(axis=-1)
    readings = {}
    for key, mask in zones.items():
        coverage = float(valid[mask].mean())
        readings[key] = {"coverage": coverage, **measure(output, original, answer, valid & mask, before)}
    return {"metrics": readings, "passed": all(row["coverage"] >= .8 for row in readings.values())
            and passed_image(readings)}


def compare_case(out, engine, name, target, reference):
    original = target["same-lamp"]
    donor = reference["same-lamp"]
    physical = reference["changed-lamp"]
    donor_mask = reference["mask"] > 127
    initial, altered = (linear(image[donor_mask]).mean(axis=0) for image in (donor, physical))
    if np.any(initial <= 0):
        raise ValueError("Empty reference channel on the measured mask")
    gains = altered / initial
    references = {"same-lamp": donor, "changed-lamp": physical, "digital": display(linear(donor) * gains)}
    encoded_means = linear(references["digital"][donor_mask]).mean(axis=0)
    np.testing.assert_allclose(encoded_means, altered, atol=.0002)
    np.testing.assert_array_equal(render(engine, original, original, .8), original)
    rated, boards, pngs = {}, {}, {}
    right_answer = display(linear(original) * gains)
    areas = regions(target["mask"])
    for method, strength in (("13", .8), ("half", .4)):
        output = {tag: render(engine, original, picture, strength) for tag, picture in references.items()}
        pngs[method] = {tag: save(out / f"{name}-{method}-{tag}.png", image) for tag, image in output.items()}
        base, changed, graded = (output[k] for k in references)
        expected = finish_spatial(original, right_answer, .8)
        evaluated = {
            "same_lamp": measure_zones(base, original, original, areas),
            "physical_absolute": measure_zones(changed, original, original, areas),
            "physical_increment": measure_zones(changed, original, original, areas, base),
            "digital_absolute": measure_zones(graded, original, expected, areas),
            "digital_increment": measure_zones(graded, original, expected, areas, base),
        }
        rated[method] = {**evaluated, "passes": all(score["passed"] for score in evaluated.values())}
        # The same-position scores above need no alignment of the two real captures.
        # Describe the recorded lamp direction by regional medians, without pairing pixels.
        lamp = target["changed-lamp"]
        for area, mask in areas.items():
            a, b, c, d = (np.median(image[mask], axis=0) for image in (original, lamp, base, changed))
            signal, change = b - a, d - c
            direction = None if np.linalg.norm(signal) < 1 else float((signal @ change) / (signal @ signal))
            rated[method]["physical_increment"]["metrics"][area]["recorded_lamp_projection"] = direction
        if method == "13":
            for label, rendered in (("changed-lamp", changed), ("digital", graded)):
                desired = original if label == "changed-lamp" else expected
                boards[f"{name}/{label}"] = {"target": original, "reference": references[label],
                    "same lamp output": base, "13 output": rendered, "expected": desired}
    return {
        "gains_linear_srgb": gains.tolist(),
        "reference_match_encoded_mae": float(np.abs(references["digital"].astype(np.int16) - physical)[donor_mask].mean()),
        "reference_matched_linear_means": [altered.tolist(), encoded_means.tolist()],
        "source_geometry": diagnose_alignment(original, target["changed-lamp"]),
        "scores": rated,
        "outputs": pngs,
    }, boards


def run(base, out, reverse):
    path = base / "near-ps-portrait-intake-v1/tree.json"
    tree = json.loads(path.read_bytes())
    if tree["sha"] != REVISION or tree["truncated"]:
        raise ValueError("Changed published source index")
    entries = {row["path"]: row for row in tree["tree"] if row["type"] == "blob"}
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    engine = SpatialEngine("multiref-v1")
    source = base / "near-ps-real-light-20261206"
    cases = {person: read_capture(source, entries, person) for person in PEOPLE}
    out.mkdir()
    rows, tiles = {}, {}
    for person in sorted(cases, reverse=reverse):
        donor, = set(cases) - {person}
        rows[person], board = compare_case(out, engine, person, cases[person][0], cases[donor][0])
        tiles.update(board)
    json_to(out / "evidence.json", {
        "source_manifest_sha256": digest(path), "protocol_sha256": digest(PROTOCOL),
        "checkpoint_sha256": engine.checkpoint_sha, "sources": {p: cases[p][1] for p in PEOPLE},
        "cases": dict(sorted(rows.items())), "board": panel(out / "compare.png", dict(sorted(tiles.items()))),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
