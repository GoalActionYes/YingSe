"""Score native course renders on the four published Sony FX9 profile/light panels."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from time import monotonic
import json
import sys

import cv2
import numpy as np
from PIL import Image

from probe_cic33_mixed_light_portrait import RESULT_AREAS, TARGET, crop, export
from probe_jianying_course_paired import digest, request, serving


COURSE = "ef945360b13f17ba465cf646a68210cfd7c93844"
PDF_SHA = "564aecc7d34e04d6c966381c0ef019760d3c0bd15dff6a4671ce08fe574e45de"
FIGURE_SHA = "260e19fd69725fe83634fabb0aac28427db8cfcd8b4d68c93a123f730b4e9499"
PROTOCOL = Path(__file__).resolve().parents[2] / "docs/research/2026-12-07-fx9-profile-light.md"
LOOK = "golden-hour-skin"
PANELS = {
    "cinetone-3200": (2, 43, 536, 300),
    "cinetone-5600": (541, 43, 1075, 300),
    "log3-3200": (2, 347, 536, 604),
    "log3-5600": (541, 347, 1075, 604),
}
ZONES = {
    "cinetone-3200": ((123, 145, 140, 158), (181, 142, 199, 158), (400, 125, 414, 141),
                      (437, 128, 452, 142), (278, 80, 330, 150)),
    "cinetone-5600": ((684, 139, 704, 157), (744, 144, 762, 158), (936, 113, 951, 125),
                      (979, 113, 989, 126), (820, 67, 869, 138)),
    "log3-3200": ((113, 450, 130, 465), (176, 444, 194, 461), (398, 414, 412, 428),
                  (442, 413, 455, 426), (270, 370, 316, 445)),
    "log3-5600": ((676, 435, 697, 454), (739, 435, 760, 452), (930, 417, 943, 430),
                  (967, 416, 982, 432), (825, 350, 867, 399)),
}
LANDMARKS = {
    "cinetone-3200": ((114, 111, 214, 197), (378, 103, 470, 175)),
    "cinetone-5600": ((678, 99, 778, 185), (918, 93, 1010, 165)),
    "log3-3200": ((108, 416, 208, 502), (377, 382, 469, 454)),
    "log3-5600": ((672, 405, 772, 491), (908, 387, 1000, 459)),
}
AREAS = ("front_left_cheek", "front_right_cheek", "rear_left_cheek", "rear_right_cheek", "pale_background")
PAIRS = {
    "light-at-cinetone": ("cinetone-3200", "cinetone-5600"),
    "light-at-log3": ("log3-3200", "log3-5600"),
    "curve-at-3200": ("cinetone-3200", "log3-3200"),
    "curve-at-5600": ("cinetone-5600", "log3-5600"),
}
LUMA = np.array((.2126, .7152, .0722))


def capture_checks(figure):
    from probe_portrait_published_edits import diagnose_alignment

    medians = {
        name: np.array([np.median(crop(figure, box), axis=(0, 1)) for box in zones])
        for name, zones in ZONES.items()
    }
    pairs = {}
    for label, (before, after) in PAIRS.items():
        geometry = {}
        for index, face in enumerate(("front", "rear")):
            first = crop(figure, LANDMARKS[before][index])
            second = crop(figure, LANDMARKS[after][index])
            scores = diagnose_alignment(first, second)
            scores["passed"] = scores["same_coordinates"] and max(map(abs, scores["shift"])) <= 1
            geometry[face] = scores
        differences = medians[after] - medians[before]
        pairs[label] = {"geometry": geometry, "area_median_rgb8_delta": dict(zip(AREAS, differences.tolist()))}
    return pairs


def compare_outputs(frames, original, truth):
    from probe_arri_shared_look import metrics

    zones = {zone: np.s_[top:bottom, left:right] for zone, (left, top, right, bottom) in RESULT_AREAS.items()}
    pairs = {}
    for label, (before, after) in PAIRS.items():
        regions = {}
        change = frames[after, "off"].astype(np.int16) - frames[before, "off"].astype(np.int16)
        for region, area in zones.items():
            diff = change[area]
            regions[region] = {"mae": float(np.abs(diff).mean()),
                               "luma_delta": float(np.median(diff @ LUMA)),
                               "rb_delta": float(np.median(diff[..., 0] - diff[..., 2]))}
        pairs[label] = regions
    warm = {
        name: {zone: metrics(original, truth, frames[name, "off"], frames[name, "on"], area)
               for zone, area in zones.items()}
        for name in PANELS
    }
    return pairs, warm


def run(base, course, out, reverse):
    start = monotonic()
    revision = check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    source = base / "fx9-profile-light-20261207"
    target = base / "jianying-native-cross-scene-20261207/target-original.png"
    figure = source / "page43-1-X95.jpg"
    if revision != COURSE or digest(target) != TARGET:
        raise ValueError("The fixed course build or target changed.")
    if digest(figure) != FIGURE_SHA or digest(source / "English-FX9.pdf") != PDF_SHA:
        raise ValueError("The FX9 report or embedded figure changed.")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    import spatial_workbench as app
    import reference_color_app.media as course_media
    from probe_openstill_look_intake import apply_table, read_tables
    from probe_target_mirror_chroma import panel
    from triplet_color import to_srgb

    if not all(Path(module.__file__).resolve().is_relative_to(course.resolve()) for module in (app, course_media)):
        raise RuntimeError("The replay must use the designated course checkout.")
    cv2.setNumThreads(1)
    with Image.open(figure) as source_image:
        converted, conversion = to_srgb(source_image)
        if converted.size != (1078, 605):
            raise ValueError("Unexpected FX9 figure dimensions.")
        source_rgb = np.asarray(converted)
    chart = capture_checks(source_rgb)
    tables, receipts, _ = read_tables(base / "openstill-look-intake-source")
    palette = tables[LOOK]
    references = {name: crop(source_rgb, bounds) for name, bounds in PANELS.items()}
    jobs = [(name, state) for name in PANELS for state in ("off", "on")]
    if reverse:
        jobs.reverse()
    out.mkdir()
    frames = {}
    server = app.make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        original_id = request(server, "/api/media", target.read_bytes(), "target.png")["id"]
        original = export(server, original_id, original_id, out / "same-target.png")
        with Image.open(target) as source_image:
            np.testing.assert_array_equal(original, np.asarray(source_image.convert("RGB")))
        for name, state in jobs:
            reference = references[name]
            if state == "on":
                reference = apply_table(reference, palette)
            filename = out / f"reference-{name}-{state}.png"
            Image.fromarray(reference).save(filename)
            reference_id = request(server, "/api/media", filename.read_bytes(), filename.name)["id"]
            frames[name, state] = export(server, original_id, reference_id, out / f"target-{name}-{state}.png")

    expected = apply_table(original, palette)
    Image.fromarray(expected).save(out / "expected-look.png")
    pairs, warm = compare_outputs(frames, original, expected)
    panel(out / "comparison.png", {
        name: {"reference": references[name], "target / off": frames[name, "off"],
               "target / on": frames[name, "on"], "target / expected": expected}
        for name in PANELS
    })
    preregistered = PROTOCOL.read_text(encoding="utf-8").split("\n## 实验结果", 1)[0].strip()
    record = {"course": revision, "protocol_sha256": sha256(preregistered.encode()).hexdigest(),
              "input": {"target_sha256": TARGET, "pdf_sha256": PDF_SHA, "figure_sha256": FIGURE_SHA,
                        "conversion": conversion, "panel_crops": PANELS, "source_zones": ZONES,
                        "source_landmarks": LANDMARKS, "look": receipts[LOOK], "target_zones": RESULT_AREAS},
              "source": chart, "output_pairs": pairs, "output_warm": warm,
              "hashes": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    elapsed = monotonic() - start
    print(f"Rendered eight independent inputs and the same-image control in {elapsed:.2f} seconds.", flush=True)
    if elapsed > 180:
        raise TimeoutError("Exceeded the preregistered 180-second local budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("base", "course", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
