"""Qualify public LED captures and measure their effect through the course export path."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageOps

from probe_cic33_mixed_light_portrait import RESULT_AREAS, TARGET, crop, export, vectors
from probe_jianying_course_paired import digest, request, serving
from triplet_color import to_srgb


COURSE = "fc8e9a195b1cd2b074721b7b290720b8cf6b6483"
PROTOCOL = Path(__file__).with_name("published-led-capture-protocol.md")
LEDS = ("lupo", "lupo-soft", "luxli", "gemini")
SHA = {
    "lupo": "2ac34a1a80a7b3b49c8e6da62a9cd622553d53eba86bbee6f0ef95e9981505ed",
    "lupo-soft": "1289cb1da9f73be8471511e797c60132e7328e74d8908b7970728ff34d3539da",
    "luxli": "bcb1f1547cc96c523e68bad9a2183cc75350cc1fa5e5cfdcf5e8532397f84b81",
    "gemini": "860b1133d4107dd8f8d0456b77ee4a0677f51eb5984126432d369ca06b887021",
    "rosco-nye": "c2dd4df5dac5770b95462fc044dc4f505065301418a10235b49b3c53593775d5",
    "rosco-alice": "adaa9de2666c2e1c2e2a2bbad47ac16dcfbf46e46d97273527036980eccc54f9",
}
FACE_OFFSETS = {"lupo": (0, 0), "lupo-soft": (4, -2), "luxli": (-15, -12), "gemini": (4, 0)}
FACE = {"facial_landmarks": (320, 82, 425, 184), "left_cheek": (330, 142, 354, 165),
        "right_cheek": (397, 140, 418, 162)}
WHITE_CHART = {"lupo": (337, 298, 435, 314), "lupo-soft": (333, 275, 435, 292),
               "luxli": (314, 278, 426, 296), "gemini": (338, 288, 439, 307)}
GRAY_CHART = {"lupo": (337, 336, 435, 354), "lupo-soft": (333, 317, 435, 337),
              "luxli": (314, 319, 426, 337), "gemini": (338, 325, 439, 346)}
ROSCO_CROPS = {"rosco-white-light": (8, 0, 562, 800), "rosco-sampled-light": (584, 0, 1138, 800)}
ROSCO_FACE = {"rosco-white-light": (160, 150, 257, 253), "rosco-sampled-light": (238, 149, 335, 252)}


def shift_box(box, dx, dy):
    left, top, right, bottom = box
    return left + dx, top + dy, right + dx, bottom + dy


def roi_median(values, bounds):
    return np.median(crop(values, bounds), axis=(0, 1))


def register(first, second):
    from probe_portrait_published_edits import diagnose_alignment

    result = diagnose_alignment(first, second)
    result["passes"] = result["same_coordinates"] and max(map(abs, result["shift"])) <= 1
    return result


def fixture_rois(name):
    areas = {key: shift_box(box, *FACE_OFFSETS[name]) for key, box in FACE.items()}
    return {**areas, "white_chart": WHITE_CHART[name], "gray_chart": GRAY_CHART[name],
            "white_shirt": (329, 457, 466, 483), "pale_background": (605, 268, 716, 345)}


def inspect_fixtures(frames):
    base = frames["lupo"]
    base_regions = fixture_rois("lupo")
    rows = {}
    for name in LEDS[1:]:
        trial = frames[name]
        regions = fixture_rois(name)
        rows[name] = {
            "full_frame_registration": register(base, trial),
            "face_registration": register(crop(base, base_regions["facial_landmarks"]),
                                         crop(trial, regions["facial_landmarks"])),
            "background_registration": register(crop(base, base_regions["pale_background"]),
                                               crop(trial, regions["pale_background"])),
            "chart_registration": register(crop(base, (255, 272, 519, 436)),
                                           crop(trial, (255, 272, 519, 436))),
            "medians_rgb8_delta": {zone: (roi_median(trial, box) - roi_median(base, base_regions[zone])).tolist()
                                   for zone, box in regions.items() if zone != "facial_landmarks"},
        }
    return rows


def read_captures(source):
    frames, photos = {}, {}
    for name, expected in SHA.items():
        path = source / f"{name}.jpg"
        if digest(path) != expected:
            raise ValueError(f"Publisher image changed: {name}")
        with Image.open(path) as image:
            rgb, conversion = to_srgb(ImageOps.exif_transpose(image))
            photos[name] = {"sha256": expected, "size": rgb.size, "conversion": conversion,
                            "has_exif": bool(image.getexif())}
            frames[name] = np.array(rgb)
    for name, box in ROSCO_CROPS.items():
        frames[name] = crop(frames["rosco-nye"], box)
    return frames, photos


def run(source, target, candidate, output, reverse):
    revision = subprocess.check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
    if revision != COURSE or digest(target) != TARGET:
        raise ValueError("The frozen course checkout or target changed")
    sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(candidate))
    import reference_color_app.media as course_media
    import spatial_workbench as course_app
    from probe_target_mirror_chroma import panel

    if not all(Path(module.__file__).resolve().is_relative_to(candidate.resolve())
               for module in (course_app, course_media)):
        raise RuntimeError("The replay must load code from the frozen course checkout")

    cv2.setNumThreads(1)
    frames, photos = read_captures(source)
    geometry = inspect_fixtures(frames)
    rosco = {name: crop(frames[name], box) for name, box in ROSCO_FACE.items()}
    reference_names = list(LEDS) + list(ROSCO_CROPS)
    rosco_registration = register(rosco["rosco-white-light"], rosco["rosco-sampled-light"])
    output.mkdir(parents=True, exist_ok=False)
    target_results = {}
    server = course_app.make_spatial_workbench(output / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        original_id = request(server, "/api/media", target.read_bytes(), "target.png")["id"]
        identity = export(server, original_id, original_id, output / "same-target.png")
        with Image.open(target) as original:
            np.testing.assert_array_equal(identity, np.asarray(original.convert("RGB")))
        for name in reversed(reference_names) if reverse else reference_names:
            ref = output / f"reference-{name}.png"
            Image.fromarray(frames[name]).save(ref)
            reference_id = request(server, "/api/media", ref.read_bytes(), ref.name)["id"]
            target_results[name] = export(server, original_id, reference_id, output / f"target-{name}.png")
    comparisons = {name: vectors(target_results["lupo"], target_results[name], RESULT_AREAS) for name in LEDS[1:]}
    comparisons["rosco-sampled-light"] = vectors(
        target_results["rosco-white-light"], target_results["rosco-sampled-light"], RESULT_AREAS)
    board = panel(output / "comparison.png", {
        name: {"reference": frames[name], "target original": identity, "course 80": target_results[name]}
        for name in reference_names
    })
    report = {
        "course": revision, "protocol_sha256": digest(PROTOCOL), "target_sha256": digest(target),
        "sources": photos, "geometry_and_source_medians": geometry, "rosco_face_registration": rosco_registration,
        "fixture_rois": {name: fixture_rois(name) for name in LEDS}, "rosco_crops": ROSCO_CROPS,
        "rosco_face_crops": ROSCO_FACE, "output_regions": RESULT_AREAS,
        "rendered_differences_rgb8": comparisons,
        "files_sha256": {path.name: digest(path) for path in sorted(output.glob("*.png"))},
    }
    (output / "results.json").write_text(
        json.dumps(report, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    assert report["files_sha256"]["comparison.png"] == board
    print(json.dumps(comparisons, ensure_ascii=False))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("source", "target", "candidate", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.target, args.candidate, args.output, args.reverse)
