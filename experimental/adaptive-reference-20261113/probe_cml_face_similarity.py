"""Test whether eye-only geometry can admit real fixed-daylight studio face pairs."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_cml_fixed_daylight_fixtures import AREAS, SOURCES
from probe_cml_gray_card_transfer import INPUT_HASHES
from probe_target_mirror_chroma import checked_rgb, json_to, save
from warm_capture_preflight import registration


LANDMARK_SHA = "25e5de04c431f54730a145a97f0f266fbc92ad421fbc030724967bd2f659bdea"
HOLDOUT_MAX_PX = 3.0


def similarity(source, target):
    middle = source.mean(axis=0)
    centered = source - middle
    x, y = centered.T
    draw = np.empty((len(x) * 2, 4))
    draw[0::2] = np.column_stack((x, -y, np.ones_like(x), np.zeros_like(x)))
    draw[1::2] = np.column_stack((y, x, np.zeros_like(x), np.ones_like(x)))
    values, _, rank, _ = np.linalg.lstsq(draw, target.ravel(), rcond=None)
    if rank != 4:
        raise ValueError("Insufficient geometric landmarks")
    a, b, dx, dy = values
    linear = np.array([[a, -b], [b, a]])
    translate = np.array([dx, dy]) - linear @ middle
    return np.column_stack((linear, translate))


def project(points, matrix):
    return np.asarray(points) @ matrix[:, :2].T + matrix[:, 2]


def warp(rgb, matrix):
    full = np.vstack((matrix, [0, 0, 1]))
    transform = np.linalg.inv(full)[:2].ravel()
    photo = Image.fromarray(rgb)
    return np.asarray(photo.transform(photo.size, Image.Transform.AFFINE, transform,
                                      resample=Image.Resampling.BICUBIC))


def face_metrics(target, source, target_points, source_points, areas, down):
    affine = similarity(np.asarray(source_points["eyes"]), np.asarray(target_points["eyes"]))
    result = warp(source, affine)
    target_test = target_points["holdout"]
    source_test = source_points["holdout"]
    mapped = project([source_test[key] for key in target_test], affine)
    distances = dict(zip(target_test, np.linalg.norm(mapped - list(target_test.values()), axis=1).tolist()))
    cheeks = {}
    for name, (left, top, right, bottom) in areas.items():
        a = target[top:bottom, left:right]
        original = source[top:bottom, left:right]
        aligned = result[top:bottom, left:right]
        cheeks[name] = dict(box=[left, top, right, bottom], original=registration(a, original),
                            aligned=registration(a, aligned))
    passed = max(distances.values()) <= HOLDOUT_MAX_PX and all(row["aligned"]["passed"] for row in cheeks.values())
    moved_sha = save(down, result)
    return dict(affine=affine.tolist(), errors=distances, cheeks=cheeks, admitted=passed,
                aligned_sha256=moved_sha)


def known_motion(points, matrix):
    return dict(eyes=project(points["eyes"], matrix).tolist(),
                holdout={key: project([xy], matrix)[0].tolist() for key, xy in points["holdout"].items()})


def run(source, balanced, annotation, output):
    content = annotation.read_bytes().replace(b"\r\n", b"\n")
    if sha256(content).hexdigest() != LANDMARK_SHA:
        raise ValueError("Changed frozen annotation")
    original = checked_rgb(source / "cineo.jpg", SOURCES["cineo"])
    across_light = checked_rgb(source / "vortex.jpg", SOURCES["vortex"])
    author = checked_rgb(balanced, INPUT_HASHES["5600"]["balanced"])
    if any(image.shape != (878, 1560, 3) for image in (original, across_light, author)):
        raise ValueError("Unexpected source dimensions")
    points = json.loads(content)
    output.mkdir()
    details = {}
    for label, row in points.items():
        regions = {key: rect for key, rect in AREAS["cineo"].items() if key.startswith(label + "_")}
        same = row["cineo"]
        shift = np.array([[1.012, -.02, 9.0], [.02, 1.012, -24.0]])
        moved = warp(author, shift)
        simulated = known_motion(same, shift)
        details[label] = {
            "author_same_frame": face_metrics(original, author, same, same, regions,
                                              output / f"{label}-author-aligned.png"),
            "known_movement": face_metrics(original, moved, same, simulated, regions,
                                           output / f"{label}-known-movement-aligned.png"),
            "cross_capture": face_metrics(original, across_light, same, row["vortex"], regions,
                                          output / f"{label}-capture-aligned.png"),
        }
    for item in details.values():
        if not item["author_same_frame"]["admitted"] or not item["known_movement"]["admitted"]:
            raise ValueError("A known aligned positive did not pass")
    json_to(output / "geometry.json", dict(landmarks=LANDMARK_SHA, holdout_max_px=HOLDOUT_MAX_PX,
                                          images=SOURCES, author=INPUT_HASHES["5600"]["balanced"],
                                          cases=details))
    print({label: case["cross_capture"]["admitted"] for label, case in details.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for target in ("source", "balanced", "annotation", "output"):
        parser.add_argument(target, type=Path)
    args = parser.parse_args()
    run(**vars(args))
