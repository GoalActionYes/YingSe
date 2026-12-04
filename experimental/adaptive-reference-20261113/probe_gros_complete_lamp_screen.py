"""Screen all recorded real light settings against fixed cool and warm portrait controls."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from audit_gros_mixed_light_intensity import BASELINE, LABELS, REGIONS_HASH
from audit_opposed_capture_edit_admission import measure
from probe_gros_mixed_light_look_match import ARCHIVED_RECEIPT_SHA, ARCHIVED_SUBJECTS, load_capture
from probe_linear_lamp_mix import STOCKS, compare, picture
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_published_edits import diagnose_alignment
from probe_target_mirror_chroma import checked_json, digest, json_to
from triplet_color import to_srgb
from warm_capture_preflight import registration


HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "gros-complete-lamp-screen-protocol.md"
FACES = ("cheek_left", "cheek_right")
FOLDER = "gros-mixed-light-intensity-v1"


def load_group(base, part, receipt):
    small, images = {}, {}
    frozen = receipt[str(part)]
    if not all(frozen["photos"]["warm"]["settings"] == row["settings"] for row in frozen["photos"].values()):
        raise ValueError(f"Exposure or EXIF identity changed between lights in part {part}")
    for role in LABELS:
        directory = BASELINE[part][0] if role in ("cold", "warm") else FOLDER
        path = base / directory / f"part-{part}" / f"{role}.jpg"
        data = {key: value for key, value in frozen["photos"][role].items() if key != "regions"}
        small[role] = load_capture(path, data)
        with Image.open(path) as jpeg:
            canonical, _ = to_srgb(jpeg)
            if canonical.size != (5184, 3456):
                raise ValueError(f"Unexpected source size {path}")
            images[role] = np.asarray(canonical.resize((768, 512), Image.Resampling.LANCZOS))
    return small, images, {role: frozen["photos"][role]["sha256"] for role in LABELS}


def alignment(small, patches, left, right):
    readings = tuple(diagnose_alignment(small[a], small[b]) for a, b in ((left, right), (right, left)))
    face_readings = {zone: [registration(patches[a][zone], patches[b][zone])
                           for a, b in ((left, right), (right, left))] for zone in FACES}
    cosine = min(result["gradient_cosine"] for result in readings)
    shift = max(abs(value) for result in readings for value in result["shift"])
    passed = cosine >= .9 and shift <= 1 and all(x["passed"] for group in face_readings.values() for x in group)
    return {"minimum_cosine": cosine, "maximum_axis_shift": shift, "cheeks": face_readings, "passed": passed}


def crop(rgb, box):
    x0, y0, x1, y1 = (coord * 2 for coord in box)
    return rgb[y0:y1, x0:x1]


def scan(small, images, boxes, tables, reverse):
    patches = {state: {zone: crop(image, rect) for zone, rect in boxes.items()} for state, image in images.items()}
    edits = {look: {state: {zone: apply_table(patch, tables[look])
                           for zone, patch in fields.items()} for state, fields in patches.items()} for look in STOCKS}
    matches, summary = [], {}
    for first, second in combinations(sorted(LABELS, reverse=reverse), 2):
        # Keep the anchor order fixed even when the outer evaluation order changes.
        first, second = sorted((first, second))
        checkpoint = alignment(small, patches, first, second)
        for left, right in ((first, second), (second, first)):
            for look in STOCKS:
                key = f"{left}-{right}-{look}"
                source_rows = {}
                for zone in boxes:
                    photos = (patches[left][zone], patches[right][zone],
                              edits[look][left][zone], edits[look][right][zone])
                    source_rows[zone] = {name: measure(*(photo.astype(np.int16) for photo in photos), registered=mode) for name, mode in (
                        ("regional", False), ("pixel", True))}
                summary[key] = {"geometry": checkpoint, "regions": source_rows}
                for mode in ("pixel", "regional") if checkpoint["passed"] else ("regional",):
                    eligible = [source_rows[zone][mode] for zone in FACES if source_rows[zone][mode]["passes"]]
                    if eligible:
                        distance = min(float(np.linalg.norm(np.asarray(row["lamp_rgb8"]) - row["edit_rgb8"]))
                                       for row in eligible)
                        matches.append((mode != "pixel", -len(eligible), distance, left, right, look, key))
    return dict(sorted(summary.items())), sorted(matches)


def run(base, out, reverse):
    cv2.setNumThreads(1)
    source = checked_json(base / FOLDER / "results.json", ARCHIVED_RECEIPT_SHA)["parts"]
    coords = json.loads((HERE / "gros-local-editor-cross-regions.json").read_bytes().replace(b"\r\n", b"\n"))
    if digest(HERE / "gros-local-editor-cross-regions.json") != REGIONS_HASH:
        raise ValueError("Frozen portrait-region identity changed")
    tables, provenance, _ = read_tables(base / "openstill-look-intake-source")
    out.mkdir()

    screening, choices, fixtures = {}, {}, {}
    for part in sorted(ARCHIVED_SUBJECTS, reverse=reverse):
        small, images, hashes = load_group(base, part, source)
        boxes = {**coords["screen"], **{key: coords[str(part)][key] for key in FACES}}
        readings, accepted = scan(small, images, boxes, tables, reverse)
        name = f"part-{part}"
        screening[name] = {"source_sha256": hashes, "regions": boxes, "cases": readings, "accepted": accepted}
        if accepted:
            regional, _, _, first, second, style, key = accepted[0]
            label = f"{name}-{key}"
            choices[name] = ("gros", name, first, style, label)
            frames = {"base-off": images[first], "captured-off": images[second],
                      "base-on": apply_table(images[first], tables[style]),
                      "captured-on": apply_table(images[second], tables[style])}
            folder = out / "source" / label
            folder.mkdir(parents=True)
            fixtures[label] = {role: picture(folder / f"{role}.png", frame) for role, frame in frames.items()}
            screening[name]["selected"] = {"qualifier": "regional" if regional else "pixel",
                                           "input_sha256": {role: item.sha256 for role, item in fixtures[label].items()}}
        print(name, "tested", len(readings), "eligible", len(accepted), flush=True)
    choices = dict(sorted(choices.items()))
    json_to(out / "screen.json", {"source_receipt_sha256": ARCHIVED_RECEIPT_SHA, "regions_sha256": REGIONS_HASH,
                                "protocol_sha256": digest(PROTOCOL), "tables": {name: provenance[name] for name in STOCKS},
                                "chosen": choices, "groups": dict(sorted(screening.items()))})
    outcomes, output_hash = compare(base, out, fixtures, choices, tables)
    json_to(out / "results.json", {"screen_sha256": digest(out / "screen.json"),
                                  "exports_sha256": output_hash, "targets": outcomes})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
