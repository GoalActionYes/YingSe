"""Screen fixed colour grades against every actual light pair in two MIT development scenes."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image

from probe_linear_lamp_mix import STOCKS, compare, matched, picture
from probe_multilum import SCENES
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_published_edits import diagnose_alignment
from probe_target_mirror_chroma import digest, json_to


PROTOCOL = Path(__file__).with_name("mit-complete-lamp-screen-protocol.md")
BOXES = {
    "kingston_dining10": {"gray_sphere": (1015, 865, 1095, 935), "ceramic": (837, 830, 893, 900)},
    "main_experiment120": {"white_table": (265, 570, 430, 710), "wall": (225, 235, 480, 410)},
}


def read_archive(base, scene, reverse):
    path = base / "multilum-pilot-v1" / f"{scene}.zip"
    if digest(path) != SCENES[scene]:
        raise ValueError(f"The frozen MIT archive changed: {scene}")
    photos, hashes = {}, {}
    with ZipFile(path) as archive:
        names = archive.namelist()
        for lamp in sorted(range(25), reverse=reverse):
            member = f"{scene}/dir_{lamp}_mip2.jpg"
            if names.count(member) != 1 or archive.getinfo(member).file_size >= 2 * 1024 * 1024:
                raise ValueError(f"Unexpected MIT member: {member}")
            raw = archive.read(member)
            with Image.open(BytesIO(raw)) as image:
                if image.mode != "RGB" or image.size != (1500, 1000) or image.info.get("icc_profile"):
                    raise ValueError(f"Unexpected decoding conditions: {member}")
                photos[lamp] = np.array(image)
            hashes[lamp] = sha256(raw).hexdigest()
    if len(set(hashes.values())) != 25:
        raise ValueError(f"Duplicate lamp photographs: {scene}")
    return photos, dict(sorted(hashes.items()))


def geometry(first, second):
    result = (diagnose_alignment(first, second), diagnose_alignment(second, first))
    return {
        "minimum_cosine": min(reading["gradient_cosine"] for reading in result),
        "maximum_shift": max(abs(axis) for reading in result for axis in reading["shift"]),
    }


def control():
    base = np.full((32, 32, 3), 128, dtype=np.uint8)
    delta = np.array((8, 0, -8))
    warm = (base + delta).astype(np.uint8)
    cool = (base - delta).astype(np.uint8)
    mask = np.ones(base.shape[:2], dtype=bool)
    checks = (matched(base, warm, warm, warm, mask, mask), matched(base, warm, cool, cool, mask, mask))
    if not checks[0]["passed"] or checks[1]["passed"] or checks[1]["checks"]["direction"]:
        raise ValueError("Matched-support controls did not separate equal from opposite deltas")


def scan(scene, photos, tables, reverse):
    boxes = BOXES[scene]
    primary = next(iter(boxes))
    patches, edited = {}, {}
    for lamp, rgb in photos.items():
        patches[lamp] = {name: rgb[y0:y1, x0:x1] for name, (x0, y0, x1, y1) in boxes.items()}
        edited[lamp] = {style: {name: apply_table(patch, tables[style]) for name, patch in patches[lamp].items()}
                        for style in STOCKS}
    masks = {name: np.ones(value.shape[:2], dtype=bool) for name, value in patches[0].items()}
    halfsize = {lamp: cv2.resize(rgb, (750, 500), interpolation=cv2.INTER_AREA) for lamp, rgb in photos.items()}
    measurements, accepted = {}, []
    for low, high in combinations(sorted(photos, reverse=reverse), 2):
        limits = geometry(halfsize[low], halfsize[high])
        good_position = limits["minimum_cosine"] >= .90 and limits["maximum_shift"] <= .5
        for first, second in ((low, high), (high, low)):
            for look in STOCKS:
                rows = {}
                for name, mask in masks.items():
                    rows[name] = matched(patches[first][name], patches[second][name],
                                         edited[first][look][name], edited[second][look][name], mask, mask)
                key = f"{first:02}-{second:02}-{look}"
                measurements[key] = {"geometry": limits, "geometry_pass": good_position, "regions": rows}
                if good_position and rows[primary]["passed"]:
                    energy = float(np.linalg.norm(np.array(rows[primary]["lamp"]) - rows[primary]["look"]))
                    accepted.append((energy, look, first, second, key))
    return dict(sorted(measurements.items())), sorted(accepted)


def run(base, out, reverse, screen_only):
    cv2.setNumThreads(1)
    out.mkdir()
    tables, provenance, _ = read_tables(base / "openstill-look-intake-source")
    control()
    scene_receipts, chosen, fixture_images = {}, {}, {}
    for scene in sorted(SCENES, reverse=reverse):
        photos, hashes = read_archive(base, scene, reverse)
        rows, matches = scan(scene, photos, tables, reverse)
        scene_receipts[scene] = {"inputs": hashes, "cases": rows, "accepted": matches}
        if matches:
            _, look, first, second, name = matches[0]
            label = f"{scene}-{name}"
            chosen[scene] = ("mit", scene, first, look, label)
            folder = out / "source" / label
            folder.mkdir(parents=True)
            original, captured = photos[first], photos[second]
            frames = {
                "base-off": original, "captured-off": captured,
                "base-on": apply_table(original, tables[look]), "captured-on": apply_table(captured, tables[look]),
            }
            fixture_images[label] = {role: picture(folder / f"{role}.png", frame) for role, frame in frames.items()}
            scene_receipts[scene]["frames"] = {role: image.sha256 for role, image in fixture_images[label].items()}
        print(scene, len(rows), len(matches), flush=True)
    canonical = dict(sorted(chosen.items()))
    json_to(out / "screen.json", {
        "archives": SCENES, "boxes": BOXES, "scenes": dict(sorted(scene_receipts.items())), "chosen": canonical,
        "tables": {name: provenance[name] for name in STOCKS}, "protocol_sha256": digest(PROTOCOL),
    })
    if not screen_only:
        outcomes, exports = compare(base, out, fixture_images, canonical, tables)
        json_to(out / "results.json", {"admission_sha256": digest(out / "screen.json"),
                                      "exports_sha256": exports, "cases": outcomes})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--screen-only", action="store_true")
    run(**vars(parser.parse_args()))
