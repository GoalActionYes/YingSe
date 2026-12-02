"""Recover and score a fixed same-colour, opposite-side portrait lighting test."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

import cv2
import numpy as np

from audit_gros_portrait_light import ARCHIVE_SIZE, ARCHIVE_TAG, MIB, PublicRange, exposure, write
from probe_arri_sdr_renderability import transforms
from probe_arri_shared_look import converted, quantize
from probe_gros_film_b_cross import FILM, error
from probe_gros_portrait_light_transfer import GROUPS, load_photo, masks
from probe_physical_blue_global_fit import linear
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save


INDEX = "f56abe78071c493298c359db34c784858663129fafbafe14e8fbb1e4d893e264"
RAW_REPORT = "d04cdf45b13f3d8128ce844396db366e58bd0738391cf9ea4ef4a72cfd1fc7b6"
REGION_HASH = "d69083602c80e65a859dd90531861cd283dffe99de90fb878c981d58315235c5"
BASE_REPORT = "a23b304c4423e908cf68ff0bc6612c0107e1464578d460b1dfcd0a74f837a664"
HAAR_HASH = "0f7d4527844eb514d4a4948e822da90fbb16a34a0bbbbc6adc6498747a5aafb0"
ANGLES = (2, 6)
LUMA = np.array([.2126, .7152, .0722])


def fixed_selection(entries):
    samples = {}
    for subject in GROUPS:
        for angle in ANGLES:
            key = f"{subject}-angle-{angle}"
            prefix = f"part_1_of_4/{int(subject)}/vanilla/pos_2/angle_{angle}/"
            matches = sorted((row for row in entries if row["name"].startswith(prefix)), key=lambda row: row["name"])
            if len(matches) != 5:
                raise ValueError(f"Unexpected archive group size: {key}")
            samples[key] = matches[0]
    return samples


def fetch(base, output):
    catalogue = base / "gros-portrait-light-input-v1/catalog.json"
    samples = fixed_selection(checked_json(catalogue, INDEX))
    if sum(row["size"] for row in samples.values()) > 32 * MIB:
        raise ValueError("Selected members exceed the published data budget")
    source = PublicRange(34 * MIB, None)
    output.mkdir()
    report = {}
    with ZipFile(source) as archive:
        for name, row in samples.items():
            info = archive.getinfo(row["name"])
            if (info.file_size, f"{info.CRC:08x}") != (row["size"], row["crc32"]):
                raise ValueError(f"Archive member changed: {name}")
            content = archive.read(info)
            capture = exposure(content)
            (output / f"{name}.jpg").write_bytes(content)
            report[name] = dict(member=row["name"], bytes=len(content), crc32=row["crc32"],
                                sha256=digest(output / f"{name}.jpg"), exposure=capture)
    write(output / "report.json", dict(archive_bytes=ARCHIVE_SIZE, etag=ARCHIVE_TAG,
          index_sha256=INDEX, transfer_bytes=source.transferred, photos=report))


def classifier():
    path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if digest(path) != HAAR_HASH:
        raise ValueError("Frozen face detector file changed")
    raw = cv2.FileStorage(path.read_text(encoding="utf-8"), cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
    detector = cv2.CascadeClassifier()
    if not detector.read(raw.getFirstTopLevelNode()) or detector.empty():
        raise ValueError("Could not read face detector")
    return detector


def face_corners(detector, pixels):
    gray = cv2.equalizeHist(cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY))
    boxes = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(90, 90), maxSize=(320, 320))
    if len(boxes) != 1:
        return None
    x, y, w, h = map(int, boxes[0])
    return np.array([[x, y], [x + w, y + h]])


def measure(image, areas):
    valid = ((image >= 16) & (image <= 239)).all(axis=-1)
    result = {}
    for surface in ("cheek", "screen"):
        usable = [areas[f"{surface}_{side}"] & valid for side in ("left", "right")]
        counts = [int(mask.sum()) for mask in usable]
        ratio = None
        if min(counts) >= 256:
            brightness = [float(np.median(linear(image[mask]) @ LUMA)) for mask in usable]
            ratio = float(np.log(brightness[0] / brightness[1]))
        result[surface] = {"counts": counts, "log_left_over_right": ratio}
    return result


def apply_film(pixels, colors):
    view, inverse, film = colors
    encoded = converted(pixels.astype(np.float32) / 255, inverse)
    baseline = quantize(converted(encoded, view))
    if np.abs(baseline.astype(np.int16) - pixels).max() > 1 or error(baseline, pixels) > .05:
        raise ValueError("Unqualified display transform round-trip")
    edited = converted(converted(encoded, film), view)
    clip = ((edited < 0) | (edited > 1)).any(axis=-1).mean()
    return quantize(edited), float(clip)


def group_score(row):
    if not all(item["qualified"] for item in row.values()):
        return False
    raw = [item["original"]["cheek"]["log_left_over_right"] for item in row.values()]
    film = [item["film_b"]["cheek"]["log_left_over_right"] for item in row.values()]
    return bool(
        all(value is not None and abs(value) >= .15 for value in raw)
        and raw[0] * raw[1] < 0
        and all(edited is not None and abs(edited) >= .10 and initial * edited > 0
                for initial, edited in zip(raw, film, strict=True))
    )


def run(base, source, output):
    started = monotonic()
    cv2.setNumThreads(1)
    detector = classifier()
    media = checked_json(source / "report.json", RAW_REPORT)
    registered = checked_json(Path(__file__).with_name("gros-portrait-light-regions.json"), REGION_HASH)
    old = base / "gros-portrait-light-transfer-v1"
    baseline = checked_json(old / "results.json", BASE_REPORT)["admission"]
    cube = base / "arri-second-film-assets-v1/second-film.cube"
    if digest(cube) != FILM:
        raise ValueError("Published Film B table changed")
    processors = transforms(cube)
    output.mkdir()
    result = {}
    for subject in GROUPS:
        center = checked_rgb(old / "guides" / f"{subject}-warm.png", baseline[subject]["guide_sha256"]["warm"])
        base_corners = face_corners(detector, center)
        areas = masks(registered[subject]["warm"], registered["screen"], center.shape[:2])
        row, frames, preview = {}, {}, {"angle 4 / archived": center}
        for angle in ANGLES:
            key = f"{subject}-angle-{angle}"
            frame, policy = load_photo(source / f"{key}.jpg", media["photos"][key]["sha256"])
            corners = face_corners(detector, frame)
            displacement = None if corners is None or base_corners is None else float(
                np.linalg.norm(corners - base_corners, axis=1).max())
            metrics = measure(frame, areas)
            qualified = displacement is not None and displacement <= 15 and min(metrics["cheek"]["counts"]) >= 256
            row[key] = {"box": None if corners is None else corners.tolist(), "shift_px": displacement,
                        "original": metrics, "qualified": qualified, "colour_policy": policy,
                        "input_sha256": media["photos"][key]["sha256"],
                        "original_png": save(output / f"{key}-original.png", frame)}
            frames[key] = frame
            preview[f"angle {angle} / original"] = frame
        if all(item["qualified"] for item in row.values()):
            for key, frame in frames.items():
                edited, clip = apply_film(frame, processors)
                row[key].update(film_b=measure(edited, areas), film_clip=clip,
                                film_png=save(output / f"{key}-film-b.png", edited))
                preview[f"angle {key[-1]} / Film B"] = edited
        result[subject] = {"baseline_box": None if base_corners is None else base_corners.tolist(),
                           "states": row, "passed": group_score(row),
                           "panel": panel(output / f"{subject}-comparison.png", {f"capture {subject}": preview})}
        if monotonic() - started > 120:
            raise TimeoutError("Directional capture run exceeded time budget")
    report = {"source_report": RAW_REPORT, "results": result,
              "passed": all(group["passed"] for group in result.values())}
    write(output / "report.json", report)
    print(json.dumps({key: value["passed"] for key, value in result.items()}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--fetch", action="store_true")
    lane.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.fetch:
        fetch(args.base, args.output)
    else:
        run(args.base, args.source, args.output)
