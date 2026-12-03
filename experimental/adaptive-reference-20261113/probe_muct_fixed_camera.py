"""Check fixed-camera MUCT portrait captures before using them as lighting controls."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import io
from itertools import permutations
from pathlib import Path
import re
import tarfile

import numpy as np
from PIL import Image

from probe_cml_face_similarity import project, similarity, warp
from probe_target_mirror_chroma import json_to
from warm_capture_preflight import registration


SUBJECTS = ("000", "001", "002", "400", "401", "402")
EYE_CORNERS = [27, 29, 34, 32]
HELD_OUT = [46, 47, 48, 54]
GEOMETRY_LIMIT = 2.5
ARCHIVES = {
    "muct-a-jpg-v1.tar.gz.full": "17567acbf244c6b3cb15382c268a1c581593b1a8b3f3a38fde08be1f2dac0414",
    "muct-landmarks-v1.tar.gz.full": "9b7042b7ace01176112fd45121f5fa4d39e89fd8cefcb6df67ae167cc9a7707d",
}
MUCT_REVISION = "31ff0acb7fa77f316f8e490e6e299b889aa36bd0"


def load(root, source_dir):
    for name, expected in ARCHIVES.items():
        with (root / name).open("rb") as stream:
            if sha256(stream.read()).hexdigest() != expected:
                raise ValueError(f"MUCT archive changed: {name}")
    photos = {}
    with tarfile.open(root / "muct-a-jpg-v1.tar.gz.full", "r:gz") as bundle:
        for item in bundle:
            tag = Path(item.name).stem
            if not re.fullmatch(r"i[0-9]{3}[q-z]a-[fm]n", tag) or tag[1:4] not in SUBJECTS:
                continue
            with bundle.extractfile(item) as stream:
                data = stream.read()
            with Image.open(io.BytesIO(data)) as photo:
                if photo.format != "JPEG" or photo.mode != "RGB" or photo.size != (480, 640):
                    raise ValueError(f"Unexpected source format: {tag}")
                pixels = np.asarray(photo)
            (source_dir / f"{tag}.jpg").write_bytes(data)
            photos[tag] = (sha256(data).hexdigest(), pixels)
    if len(photos) != 15 or set(tag[1:4] for tag in photos) != set(SUBJECTS):
        raise ValueError("The frozen cohort must contain 15 JPEGs from six subjects")
    with tarfile.open(root / "muct-landmarks-v1.tar.gz.full", "r:gz") as bundle:
        stream = bundle.extractfile("muct-landmarks/muct76-opencv.csv")
        reader = csv.DictReader(io.TextIOWrapper(stream, encoding="ascii"))
        points = {
            row["name"]: np.array([[float(row[f"{axis}{n:02}"]) for axis in "xy"] for n in range(76)])
            for row in reader if row["name"] in photos
        }
    if set(photos) != set(points) or any(np.any(p <= 0) for p in points.values()):
        raise ValueError("A source lacks its coordinate record")
    return photos, points


def cheek_bounds(points):
    nose = points[41]
    eye_span = np.linalg.norm(points[27] - points[32])
    half_size = max(9, round(eye_span * .11))
    boxes = {}
    for label, corner in (("left", 27), ("right", 32)):
        center_x = round(.61 * points[corner, 0] + .39 * nose[0])
        center_y = round(.26 * points[corner, 1] + .74 * nose[1])
        boxes[label] = center_x - half_size, center_y - half_size, center_x + half_size, center_y + half_size
    return boxes


def crop(rgb, box):
    left, top, right, bottom = box
    if not (0 <= left < right <= rgb.shape[1] and 0 <= top < bottom <= rgb.shape[0]):
        raise ValueError("A cheek sample extends beyond the decoded image")
    return rgb[top:bottom, left:right]


def assess(base, changed, base_points, changed_points):
    matrix = similarity(changed_points[EYE_CORNERS], base_points[EYE_CORNERS])
    mapped = project(changed_points[HELD_OUT], matrix)
    errors = np.linalg.norm(mapped - base_points[HELD_OUT], axis=1)
    changed_aligned = warp(changed, matrix)
    boxes = cheek_bounds(base_points)
    checks = {label: registration(crop(base, box), crop(changed_aligned, box)) for label, box in boxes.items()}
    return {
        "holdout_px": errors.tolist(),
        "matrix": matrix.tolist(),
        "cheek_registration": checks,
        "eligible_regions": [label for label, check in checks.items() if check["passed"] and max(errors) <= GEOMETRY_LIMIT],
    }


def run(root, output, reverse):
    output.mkdir()
    sources = output / "source"
    sources.mkdir()
    photos, points = load(root, sources)
    tags = sorted(photos, reverse=reverse)
    observations = {}
    for tag in tags:
        original = photos[tag][1]
        identity = assess(original, original, points[tag], points[tag])
        if len(identity["eligible_regions"]) != 2:
            raise ValueError(f"Fixed geometry failed a same-JPEG control: {tag}")
    for first, second in permutations(tags, 2):
        if first[1:4] != second[1:4]:
            continue
        observations[f"{first}/{second}"] = assess(
            photos[first][1], photos[second][1], points[first], points[second],
        )
    if len(observations) != 24:
        raise ValueError("Missing physical comparison")
    json_to(output / "results.json", dict(
        archive_revision=MUCT_REVISION, archive_sha256=ARCHIVES, eye_corners=EYE_CORNERS, holdout=HELD_OUT,
        geometry_limit_px=GEOMETRY_LIMIT, source_sha256={tag: photos[tag][0] for tag in sorted(photos)},
        same_frame_controls=len(tags), cases=dict(sorted(observations.items())),
    ))
    eligible = sum(bool(case["eligible_regions"]) for case in observations.values())
    print(f"{len(observations)} lighting directions, {eligible} with at least one geometrically valid cheek")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("root", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
