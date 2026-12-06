"""Run camera and gray-card white-balance controls through the frozen course product."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageOps

from probe_published_led_capture import (
    COURSE, LEDS, RESULT_AREAS, TARGET, digest, export, fixture_rois,
    read_captures, request, roi_median, serving, shift_box, to_srgb,
)


PROTOCOL = Path(__file__).with_name("led-white-balance-protocol.md")
LOOK = "golden-hour-skin"
WB_SHA = {
    "lupo": "8fbd20e42c5425da61cd157823675e0d529fc166bdc32c3dc25762c0ce489496",
    "lupo-soft": "c38bc39ea20f935c3c51062db064d41504680b1664083a7de9ff348cd503545e",
    "luxli": "7121927b54cb4401f9cddb5a59dc38d80b05a16dacf7c307a1773e45ac520b03",
    "gemini": "8bab67a89283609abdaa7002439ce0336f621c3aff8ad1def91579cbdbf08f84",
}
WB_FACE_SHIFT = {"lupo": (0, 0), "lupo-soft": (2, 1), "luxli": (3, 1), "gemini": (4, 0)}
WB_WHITE = {"lupo": (337, 305, 435, 323), "lupo-soft": (333, 287, 435, 306),
            "luxli": (314, 264, 425, 285), "gemini": (338, 279, 439, 297)}
WB_GRAY = {"lupo": (337, 344, 435, 365), "lupo-soft": (333, 330, 435, 348),
           "luxli": (314, 304, 425, 325), "gemini": (338, 319, 439, 339)}
ROLES = ("preset", "camera-wb", "gray-off", "preset-look", "gray-look")
LUMA = np.array([.2126, .7152, .0722])


def prepare(base):
    from probe_openstill_look_intake import apply_table, read_tables
    from probe_cl3an_real_light_global_fit import linearize, encode

    def gray_correct(pixels, box):
        linear = linearize(pixels.astype(np.float64) / 255)
        gray = roi_median(linear, box)
        if np.min(gray) <= 0:
            raise ValueError("The registered gray patch is not measurable")
        gain = (gray @ LUMA) / gray
        return np.rint(255 * encode(linear * gain)).astype(np.uint8), gain.tolist()

    source = base / "rosco-newsshooter-intake-20261207"
    captured, original_meta = read_captures(source)
    tables, receipts, _ = read_tables(base / "openstill-look-intake-source")
    palette = tables[LOOK]
    refs, source_stats = {}, {}
    for lamp in LEDS:
        path = base / "newsshooter-native-wb-20261207" / f"{lamp}.jpg"
        if digest(path) != WB_SHA[lamp]:
            raise ValueError(f"Camera white-balance photo changed: {lamp}")
        with Image.open(path) as photo:
            wb, conversion = to_srgb(ImageOps.exif_transpose(photo))
            wb_frame = np.array(wb)
        boxes = fixture_rois(lamp)
        wb_boxes = dict(boxes, white_chart=WB_WHITE[lamp], gray_chart=WB_GRAY[lamp])
        for zone in ("left_cheek", "right_cheek", "facial_landmarks"):
            wb_boxes[zone] = shift_box(boxes[zone], *WB_FACE_SHIFT[lamp])

        original = captured[lamp]
        look = apply_table(original, palette)
        corrected, gain_off = gray_correct(original, boxes["gray_chart"])
        corrected_look, gain_on = gray_correct(look, boxes["gray_chart"])
        refs[lamp] = dict(zip(ROLES, (original, wb_frame, corrected, look, corrected_look), strict=True))
        medians = {}
        for role, frame in refs[lamp].items():
            area = wb_boxes if role == "camera-wb" else boxes
            medians[role] = {name: roi_median(frame, box).tolist()
                             for name, box in area.items() if name != "facial_landmarks"}
        source_stats[lamp] = {"preset": original_meta[lamp], "camera_wb_sha256": WB_SHA[lamp],
                              "camera_wb_conversion": conversion, "gray_gain": gain_off, "look_gain": gain_on,
                              "source_medians_rgb8": medians, "preset_boxes": boxes, "camera_wb_boxes": wb_boxes}
    return refs, source_stats, palette, receipts[LOOK]


def score_results(original, expected, results):
    from probe_arri_shared_look import metrics

    crops = {name: np.s_[top:bottom, left:right] for name, (left, top, right, bottom) in RESULT_AREAS.items()}
    all_pairs = {}
    for role in ("preset", "camera-wb", "gray-off"):
        all_pairs[role] = {
            f"{left}/{right}": {
                zone: float(np.abs(results[left][role][area].astype(np.int16) - results[right][role][area]).mean())
                for zone, area in crops.items()
            }
            for left, right in combinations(LEDS, 2)
        }
    responses = {
        mode: {
            lamp: {zone: metrics(original, expected, results[lamp][off], results[lamp][on], area)
                   for zone, area in crops.items()}
            for lamp in LEDS
        }
        for mode, off, on in (("preset", "preset", "preset-look"), ("gray", "gray-off", "gray-look"))
    }
    return {"pairwise_mae_rgb8": all_pairs, "style_and_endpoint": responses,
            "gray_span_passes": all(value <= 3 for pair in all_pairs["gray-off"].values() for value in pair.values()),
            "gray_style_passes": all(r["passed"] for rows in responses["gray"].values() for r in rows.values())}


def run(base, candidate, output, reverse):
    revision = subprocess.check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
    target = base / "jianying-native-cross-scene-20261207/target-original.png"
    if revision != COURSE or digest(target) != TARGET:
        raise ValueError("The frozen course checkout or target changed")
    sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(candidate))
    import reference_color_app.media as course_media
    import spatial_workbench as course_app
    from probe_openstill_look_intake import apply_table
    from probe_target_mirror_chroma import panel

    if not all(Path(module.__file__).resolve().is_relative_to(candidate.resolve())
               for module in (course_app, course_media)):
        raise RuntimeError("The replay must load code from the frozen course checkout")
    refs, source_stats, palette, look_receipt = prepare(base)
    previous = json.loads((base / "published-led-capture-20261207-b/results.json").read_bytes())
    if previous["course"] != revision or previous["target_sha256"] != TARGET:
        raise ValueError("Previous renderer does not match this run")
    output.mkdir(parents=True, exist_ok=False)
    jobs = [(lamp, role) for lamp in LEDS for role in ROLES]
    if reverse:
        jobs.reverse()
    results = {lamp: {} for lamp in LEDS}
    server = course_app.make_spatial_workbench(output / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        original_id = request(server, "/api/media", target.read_bytes(), "target.png")["id"]
        original = export(server, original_id, original_id, output / "same-target.png")
        with Image.open(target) as image:
            np.testing.assert_array_equal(original, np.array(image.convert("RGB")))
        for lamp, role in jobs:
            reference = output / f"reference-{lamp}-{role}.png"
            Image.fromarray(refs[lamp][role]).save(reference)
            reference_id = request(server, "/api/media", reference.read_bytes(), reference.name)["id"]
            path = output / f"target-{lamp}-{role}.png"
            results[lamp][role] = export(server, original_id, reference_id, path)
            if role == "preset" and digest(path) != previous["files_sha256"][f"target-{lamp}.png"]:
                raise ValueError(f"Previously frozen {lamp} grade did not reproduce")

    expected = apply_table(original, palette)
    Image.fromarray(expected).save(output / "expected-look.png")
    board = panel(output / "comparison.png", {
        lamp: {role: results[lamp][role] for role in ROLES} for lamp in LEDS
    })
    report = {
        "course": revision, "target_sha256": TARGET, "protocol_sha256": digest(PROTOCOL),
        "look": look_receipt, "source_stats": source_stats, "grade_regions": RESULT_AREAS,
        **score_results(original, expected, results),
        "hashes": {path.name: digest(path) for path in sorted(output.glob("*.png"))},
    }
    assert report["hashes"]["comparison.png"] == board
    (output / "results.json").write_text(
        json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print("Cross-light pass:", report["gray_span_passes"], "Style pass:", report["gray_style_passes"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "candidate", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.candidate, args.output, args.reverse)
