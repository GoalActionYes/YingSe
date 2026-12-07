"""Screen native portrait-light pairs and measure actual two-image outputs."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from subprocess import check_output
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw


SOURCE_BOXES = {
    "left_cheek": (360, 169, 407, 206), "right_cheek": (499, 166, 545, 206),
    "left_screen": (82, 258, 153, 323), "right_screen": (807, 236, 876, 301),
}
TARGET_BOXES = {
    "left_cheek": (446, 317, 477, 350), "right_cheek": (550, 317, 582, 350),
    "left_screen": (154, 206, 206, 267), "right_screen": (816, 206, 868, 267),
}
STYLES = ("golden-hour", "cooler")
INPUT_TARGET = ("jianying-native-cross-scene-20261207/target-original.png",
                "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2")
COURSE_HEAD = "ac6469f0d8b686759817fdfadee4974fb98077ac"
STRENGTH = .8
FACE_AREAS = ("left_cheek", "right_cheek")
SCREEN_AREAS = ("left_screen", "right_screen")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path, expected=None):
    if expected is not None and digest(path) != expected:
        raise ValueError(f"Image digest changed: {path}")
    with Image.open(path) as image:
        if image.mode != "RGB":
            raise ValueError(f"Image must be RGB: {path}")
        return np.array(image)


def crop(rgb, bounds):
    x1, y1, x2, y2 = bounds
    if y2 > rgb.shape[0] or x2 > rgb.shape[1]:
        raise ValueError(f"ROI outside source frame: {bounds} / {rgb.shape}")
    return rgb[y1:y2, x1:x2]


def geometry(first, second):
    from probe_portrait_published_edits import diagnose_alignment
    from warm_capture_preflight import registration

    rows = [diagnose_alignment(a, b) for a, b in ((first, second), (second, first))]
    cheeks = {
        name: [registration(crop(a, SOURCE_BOXES[name]), crop(b, SOURCE_BOXES[name]))
               for a, b in ((first, second), (second, first))]
        for name in FACE_AREAS
    }
    alignment = min(x["gradient_cosine"] for x in rows)
    shift = max(abs(value) for x in rows for value in x["shift"])
    passed = alignment >= .9 and shift <= 1 and all(x["passed"] for group in cheeks.values() for x in group)
    return {"minimum_gradient_cosine": alignment, "maximum_axis_shift": shift,
            "face_alignment": cheeks, "passed": passed}


def match_screen(frames, edited, reverse):
    from audit_opposed_capture_edit_admission import measure

    drift = {}
    for label, (first, repeat) in frames.items():
        drift[label] = {
            "alignment": geometry(first, repeat),
            "areas_mae": {area: float(np.abs(crop(first.astype(np.int16)-repeat, bounds)).mean())
                          for area, bounds in SOURCE_BOXES.items()},
        }
    pairs = {}
    marked = []
    for x, y in combinations(sorted(frames, reverse=reverse), 2):
        x, y = sorted((x, y))
        alignment = geometry(frames[x][0], frames[y][0])
        for a, b in ((x, y), (y, x)):
            for style in STYLES:
                regions = {}
                for area, bounds in SOURCE_BOXES.items():
                    values = (frames[a][0], frames[b][0], edited[a][style], edited[b][style])
                    patches = [crop(image, bounds).astype(np.int16) for image in values]
                    regions[area] = {key: measure(*patches, registered=mode)
                                     for key, mode in (("regional", False), ("pixel", True))}
                key = f"{a}-to-{b}-{style}"
                interpretable = alignment["passed"] and all(
                    drift[s]["alignment"]["passed"] for s in (a, b)
                )
                stable = {area: all(drift[s]["areas_mae"][area] <= 3 for s in (a, b))
                          for area in SOURCE_BOXES}
                qualified = {area: interpretable and stable[area] and regions[area]["pixel"]["passes"]
                             for area in SOURCE_BOXES}
                if all(qualified[x] for x in FACE_AREAS) and any(qualified[x] for x in SCREEN_AREAS):
                    marked.append(key)
                pairs[key] = {"alignment": alignment, "regions": regions,
                              "short_repeat_within_3": stable, "region_qualified": qualified}
    return {"drift": drift, "pairs": pairs, "qualified_pairs": sorted(marked)}


def score(target, expected, results):
    rows = {}
    for tag, item in results.items():
        original = item["off"].astype(np.int16)
        errors = {}
        for name, bounds in TARGET_BOXES.items():
            region = crop(target, bounds).astype(np.int16)
            off = crop(original, bounds)
            off_error = float(np.abs(off-region).mean())
            style_error = {}
            for style in STYLES:
                desired = crop(expected[style], bounds).astype(np.int16)
                changed = crop(item[style], bounds).astype(np.int16)
                forecast = (changed-off).mean(axis=(0, 1))
                requested = (desired-region).mean(axis=(0, 1))
                magnitude = float(np.linalg.norm(requested))
                style_error[style] = {
                    "absolute_mae": float(np.abs(changed-desired).mean()),
                    "response_percent": float(100 * (forecast @ requested) / (magnitude * magnitude))
                    if magnitude and np.abs(requested).mean() >= 3 else None,
                    "edit_delta_mae": float(np.abs((changed-off)-(desired-region)).mean()),
                    "requested_rgb8": requested.tolist(),
                    "observed_rgb8": forecast.tolist(),
                }
            errors[name] = {"off_mae": off_error, "styles": style_error}
        rows[tag] = errors
    return rows


def save(image, path):
    Image.fromarray(image).save(path)


def run(source, course, out, reverse):
    expected_build = check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    if expected_build != COURSE_HEAD:
        raise ValueError("Use the fixed course candidate")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    from probe_gros_video_light_intake import LABELS
    from probe_jianying_course_paired import request, serving
    from probe_openstill_look_intake import apply_table, read_tables
    from probe_s24_native_cube import download
    from probe_target_mirror_chroma import panel
    from spatial_render import finish_spatial
    from spatial_workbench import make_spatial_workbench

    cv2.setNumThreads(1)
    intake = source / "intake.json"
    declared = json.loads(intake.read_bytes())
    actual_labels = [name for name in LABELS if name in declared["records"]]
    if len(actual_labels) < 2:
        raise ValueError("Need two verified light settings before running the comparison")
    frames = {
        label: tuple(load(source / f"{label}-{i}.png", declared["records"][label]["frames"][str(i)]["png_sha256"])
                     for i in range(2))
        for label in actual_labels
    }
    base = source.parent
    target = load(base / INPUT_TARGET[0], INPUT_TARGET[1])
    tables, provenance, _ = read_tables(base / "openstill-look-intake-source")
    edited = {label: {style: apply_table(pair[0], tables[style]) for style in STYLES}
              for label, pair in frames.items()}
    expected = {style: finish_spatial(target, apply_table(target, tables[style]), STRENGTH)
                for style in STYLES}
    out.mkdir()
    intake_scores = match_screen(frames, edited, reverse)
    sources = {"target": target}
    for label, (rgb, _) in frames.items():
        sources[f"{label}-off"] = rgb
        for style in STYLES:
            sources[f"{label}-{style}"] = edited[label][style]
    for key, rgb in sources.items():
        save(rgb, out / f"input-{key}.png")
    overlay = Image.fromarray(frames["warm"][0] if "warm" in frames else next(iter(frames.values()))[0])
    guide = ImageDraw.Draw(overlay)
    for name, box in SOURCE_BOXES.items():
        guide.rectangle(box, outline="#fff152", width=2)
        guide.text((box[0], box[3]+3), name, fill="#fff152", stroke_width=1, stroke_fill="#1a1d1f")
    overlay.save(out / "source-rois.png")

    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    frames_by_label, counters = {}, {}
    ordered = actual_labels[::-1] if reverse else actual_labels
    with serving(server):
        original = request(server, "/api/media", (out / "input-target.png").read_bytes(), "target.png")["id"]
        same = request(server, "/api/analyze", {"target_id": original, "reference_id": original})
        identity = out / "same-target.png"
        download(server, same["mapping_id"], original, identity)
        if not np.array_equal(load(identity), target):
            raise ValueError("Identity output changed")
        for label in ordered:
            frames_by_label[label] = {}
            counters[label] = {}
            for variant in ("off", *STYLES):
                key = f"{label}-{variant}"
                path = out / f"input-{key}.png"
                ref = request(server, "/api/media", path.read_bytes(), path.name)["id"]
                trial = request(server, "/api/analyze", {"target_id": original, "reference_id": ref})
                if trial["fixed_cube_supported"]:
                    raise ValueError(f"{key} did not take the ordinary automatic path")
                product = out / f"output-{key}.png"
                download(server, trial["mapping_id"], original, product)
                frames_by_label[label][variant] = load(product)
                counters[label][variant] = digest(product)
            print(label, "three actual PNG exports", flush=True)
    pictures = {
        s: {"target": target, "reference": sources[f"{s}-off"],
            "reference off": frames_by_label[s]["off"], "reference warm edit": frames_by_label[s]["golden-hour"],
            "expected target warm edit": expected["golden-hour"]}
        for s in actual_labels
    }
    panel(out / "comparison.png", pictures)
    result = {"course": expected_build, "checkpoint": server.store.engine.checkpoint_sha,
              "intake_sha256": digest(intake), "source_boxes": SOURCE_BOXES, "target_boxes": TARGET_BOXES,
              "tables": {s: provenance[s] for s in STYLES}, "strength": STRENGTH,
              "same_target_exact": True, "scores": score(target, expected, frames_by_label),
              "screen": intake_scores, "rendered_sha256": counters,
              "comparison_sha256": digest(out / "comparison.png")}
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n",
                                     encoding="utf-8")
    print("matched admissions", intake_scores["qualified_pairs"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("course", type=lambda p: Path(p).resolve())
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
