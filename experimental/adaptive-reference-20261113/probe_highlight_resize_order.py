"""Isolate grading/resize order for verified LUTs and native-size portrait JPEGs."""

from argparse import ArgumentParser
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps

from probe_commons_authored_portrait_replay import EXPECTED
from probe_openstill_look_intake import LUMA, REVISION, interpolate, read_tables
from probe_reference_relative_cast import digest
from probe_target_mirror_chroma import panel


LOOKS = ("golden-hour", "lift-shadows")
RESIZERS = {"area": cv2.INTER_AREA, "lanczos": cv2.INTER_LANCZOS4}
SIZES = (236, 768)
STRENGTH = .8
DEGRADATION = 3.53


def open_portrait(root, name, row):
    path = root / f"{name}-before.jpg"
    data = path.read_bytes()
    expected = EXPECTED[name][0]
    if row["sha1"] != expected or sha1(data).hexdigest() != expected or len(data) != row["bytes"]:
        raise ValueError(f"Unexpected full-size source {name}")
    with Image.open(BytesIO(data)) as picture:
        if picture.format != "JPEG" or picture.size != (row["width"], row["height"]):
            raise ValueError("Source dimensions or encoding changed")
        profile = picture.info.get("icc_profile")
        frame = ImageOps.exif_transpose(picture).convert("RGB")
        if profile:
            frame = ImageCms.profileToProfile(frame, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                              ImageCms.createProfile("sRGB"), outputMode="RGB")
        rgb = np.array(frame)
    return rgb.astype(np.uint16)*257, {"sha1": expected, "sha256": digest(path), "shape": list(rgb.shape),
                                       "used_embedded_profile": bool(profile)}


def lut16(original, table):
    if table is None:
        return original.copy()
    result = np.empty_like(original)
    for start in range(0, original.shape[0], 64):
        rows = slice(start, start+64)
        result[rows] = np.clip(np.rint(interpolate(table, original[rows]/65535.)*65535), 0, 65535)
    return result


def shrink(frame, side, method):
    height, width = frame.shape[:2]
    if side > max(height, width):
        raise ValueError("Unexpected upscaling")
    size = tuple(round(x * side / max(height, width)) for x in (width, height))
    return cv2.resize(frame, size, interpolation=method)


def as_rgb8(pixels):
    return np.rint(pixels / 257.).astype(np.uint8)


def compose(original, altered):
    mixed = (1-STRENGTH)*original + STRENGTH*altered
    return as_rgb8(mixed)


def ranges(rgb):
    luma = rgb @ LUMA
    neutral = np.ptp(rgb, axis=-1) <= 22
    pale = neutral & (luma >= 140) & (luma <= 245)
    return {"whole": np.ones(luma.shape, dtype=bool), "pale": pale, "high_pale": pale & (luma >= 220)}


def quantify(original, grade_then_resize, resize_then_grade, mask):
    n = int(mask.sum())
    if n < 64:
        return {"pixels": n, "available": False}
    initial, expected, observed = [frame[mask].astype(np.int32)
                                   for frame in (original, grade_then_resize, resize_then_grade)]
    shift = observed - expected
    abs_error = np.abs(shift)
    gold = expected-initial
    actual = observed-initial
    amplitude = float(np.abs(gold).mean())
    endpoint = ((observed == 0) | (observed == 255)) & (expected > 0) & (expected < 255)
    return {"pixels": n, "available": True, "mae": float(abs_error.mean()),
            "pixel_p95_mae": float(np.quantile(abs_error.mean(axis=-1),.95)), "max_channel": int(abs_error.max()),
            "expected_mae": amplitude, "observed_mae": float(np.abs(actual).mean()),
            "median_luma_delta": float(np.median(shift @ LUMA)),
            "median_red_minus_blue_delta": float(np.median(shift[:,0] - shift[:,2])),
            "projection": float(np.sum(gold*actual)/np.sum(gold*gold)) if amplitude >= 1 else None,
            "extra_clipped_channel_fraction": float(endpoint.mean())}


def compare(out, source, native, authored):
    rows = {}
    for method_name, method in RESIZERS.items():
        for side in SIZES:
            low16 = shrink(source, side, method)
            original = as_rgb8(low16)
            first = compose(low16, shrink(native, side, method))
            second = compose(low16, lut16(low16, authored))
            if authored is None:
                np.testing.assert_array_equal(first, original)
                np.testing.assert_array_equal(second, original)
            areas = ranges(original)
            label = f"{method_name}-{side}"
            folder = out / label
            folder.mkdir(parents=True)
            signed = second.astype(np.int16)-first
            difference = np.clip(np.abs(signed)*16,0,255).astype(np.uint8)
            frames = {"original": original, "grade-then-resize": first,
                      "resize-then-grade": second, "abs-error-x16": difference}
            files = {}
            for name, image in frames.items():
                p = folder / f"{name}.png"
                Image.fromarray(image).save(p)
                files[name] = digest(p)
            rows[label] = {"shape": list(original.shape), "files": files,
                           "scores": {name: quantify(original, first, second, mask) for name, mask in areas.items()}}
    return rows


def run(inputs, look_source, out):
    clock = monotonic()
    cv2.setNumThreads(1)
    out.mkdir()
    tables, recipes, metadata = read_tables(look_source)
    allowed = json.loads((inputs / "manifest.json").read_bytes())
    manifest = {row["case"]: row for row in allowed if row["state"] == "before"}
    if set(manifest) != set(EXPECTED):
        raise ValueError("Wrong source manifest")
    results, sources = {}, {}
    for name in EXPECTED:
        frame, sources[name] = open_portrait(inputs, name, manifest[name])
        results[name] = {}
        for look in ("identity", *LOOKS):
            table = tables[look] if look in LOOKS else None
            native = lut16(frame, table)
            results[name][look] = compare(out / name / look, frame, native, table)
        print(f"{name} processed in {monotonic()-clock:.2f}s", flush=True)
    reached = {}
    for look in LOOKS:
        for method in RESIZERS:
            for side in SIZES:
                method_size = f"{method}-{side}"
                reached[f"{look}/{method_size}"] = []
                for name in EXPECTED:
                    row = results[name][look][method_size]["scores"]["pale"]
                    if row["available"] and row["mae"] >= DEGRADATION:
                        reached[f"{look}/{method_size}"].append(name)
    board = {}
    for name in EXPECTED:
        for look in LOOKS:
            folder = out / name / look / "lanczos-236"
            images = {}
            for key in ("original","grade-then-resize","resize-then-grade","abs-error-x16"):
                with Image.open(folder / f"{key}.png") as pic:
                    images[key] = np.array(pic)
            board[f"{name}/{look}"] = images
    report = {"sources": sources, "table_revision": REVISION, "tables": {k: recipes[k] for k in LOOKS},
              "publisher_metadata_sha256": {k: v["sha256"] for k, v in metadata.items()},
              "strength": STRENGTH, "threshold": DEGRADATION, "results": results, "reached": reached,
              "same_scale_two_sources": any(len(items) >= 2 for items in reached.values()),
              "panel_sha256": panel(out / "compare.png", board)}
    (out / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(f"Complete in {monotonic()-clock:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("portraits", type=Path)
    parser.add_argument("tables", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.portraits, args.tables, args.output)
