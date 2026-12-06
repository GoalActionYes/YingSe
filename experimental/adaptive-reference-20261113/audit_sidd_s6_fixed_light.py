"""Audit four fixed SIDD Samsung originals and prepare an sRGB capture control."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import zlib

import numpy as np
from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2
import rawpy

from probe_synclight_real_pixels import registration, source_camera, srgb8, thumbnail
from warm_capture_preflight import (PP3, RESEARCH_ROOT, RT_CLI, RT_PROFILE, RT_RUNTIME, check,
                                    prepare, registration as local_registration)


FILES = {
    "0001_DSC_9315.DNG": "a75043cc3ef82683d5c686c7684199d70f22a0f2483e118543fc6c02ac0ce623",
    "0001_DSC_9390.DNG": "598c06e5646122698d64ecaec58adaf1a7212635fc400bbb278c0c2f3cf4d0a8",
    "0004_DSC_9782.DNG": "a32e960773842f0fb53b994cfd4b3efd549363c3dbb90766bd61ed8517d91403",
    "0004_DSC_9857.DNG": "0a6d54331313f3befb2a185d5aa83702149f67827cae91f88814b334de601c97",
}
TAGS = {"make": 271, "camera": 272, "orientation": 274, "time": 36867, "shutter_seconds": 33434,
        "f_number": 33437, "iso": 34855, "focal_mm": 37386, "as_shot_neutral": 50728}
SHARED_SENSOR = ("matrix", "matrix_field", "shape", "black", "white", "pattern", "flip")
BOXES = {"wall_left": (105, 207, 135, 239), "guard_1": (453, 112, 485, 145)}
LANDMARKS = {"top_left": (66, 13, 102, 49), "bottom_right": (406, 234, 454, 272)}


def metadata(path):
    # These files store the capture tags directly in the first TIFF directory.
    # Pillow cannot open the CFA as an image, but can read its TIFF directory.
    with path.open("rb") as stream:
        directory = ImageFileDirectory_v2(stream.read(8))
        stream.seek(directory.next)
        directory.load(stream)
    values = {name: directory[tag] for name, tag in TAGS.items()}
    for name in ("shutter_seconds", "f_number", "focal_mm"):
        values[name] = float(values[name])
    values["as_shot_neutral"] = [float(value) for value in values["as_shot_neutral"]]
    return values


def certify(source):
    receipt = json.loads((source / "receipt.json").read_bytes())
    members = {row["filename"]: row for scene in receipt["scenes"].values() for row in scene["members"]}
    if set(members) != set(FILES) or receipt["bytes_transferred"] > 72 * 1024**2:
        raise ValueError("Unexpected DNG receipt or sample volume")
    frames = {}
    for name, expected_hash in FILES.items():
        path = source / name
        content = path.read_bytes()
        record = members[name]
        if (sha256(content).hexdigest() != expected_hash or record["sha256"] != expected_hash
                or len(content) != record["bytes"] or f"{zlib.crc32(content):08x}" != record["crc32"]):
            raise ValueError(f"Changed DNG member: {name}")
        camera = metadata(path)
        if (camera["camera"] != "SM-G925I" or camera["iso"] != 100
                or not np.isclose(camera["shutter_seconds"], 1/60, rtol=1e-6, atol=0)):
            raise ValueError(f"Camera exposure disagrees with the archive index: {name}")
        with rawpy.imread(str(path)) as raw:
            sensor = source_camera(raw)
        frames[name] = {"camera": camera, "sensor": sensor}
    first = frames[next(iter(FILES))]
    for name, frame in frames.items():
        for key in ("make", "camera", "orientation", "shutter_seconds", "f_number", "iso", "focal_mm"):
            if frame["camera"][key] != first["camera"][key]:
                raise ValueError(f"Changed capture setting {key}: {name}")
        for key in SHARED_SENSOR:
            if frame["sensor"][key] != first["sensor"][key]:
                raise ValueError(f"Changed sensor property {key}: {name}")
    return frames, receipt


def render(path, wb, white):
    with rawpy.imread(str(path)) as raw:
        linear = raw.postprocess(user_wb=wb, use_auto_wb=False, use_camera_wb=False, gamma=(1, 1),
                                 no_auto_bright=True, adjust_maximum_thr=0, user_sat=white,
                                 output_color=rawpy.ColorSpace.sRGB, output_bps=16, half_size=True)
    return thumbnail(linear)


def crop(image, box):
    left, top, right, bottom = box
    return image[top:bottom, left:right]


def local_score(first, second):
    landmarks = {name: local_registration(crop(first, box), crop(second, box))
                 for name, box in LANDMARKS.items()}
    regions = {}
    for name, box in BOXES.items():
        delta = crop(second, box).astype(np.int16) - crop(first, box)
        regions[name] = {"median_rgb8": np.median(delta, axis=(0, 1)).tolist(),
                         "mean_abs_rgb8": float(np.abs(delta).mean())}
    return {"landmarks": landmarks, "regions": regions}


def score_warmth(out, images):
    rawtherapee = RESEARCH_ROOT / RT_RUNTIME
    cli = rawtherapee / "rawtherapee-cli.exe"
    if not cli.as_posix().isascii() or not out.absolute().as_posix().isascii():
        raise ValueError("Map the research output and RawTherapee to ASCII paths")
    check(cli, RT_CLI)
    template = check(RESEARCH_ROOT / "playraw-flash-room-intake-v1/martin.pp3", PP3)
    profile = check(rawtherapee / "iccprofiles/output/RTv4_sRGB.icc", RT_PROFILE)
    env = dict(os.environ, RT_SETTINGS=str(out / "settings"), RT_CACHE=str(out / "rt-cache"), OMP_NUM_THREADS="1")
    rgb = {Path(name).stem: srgb8(image) for name, image in images.items()}
    pairs = {(a, b): local_score(rgb[a], rgb[b]) for a, b in combinations(rgb, 2)}
    registered = {name: all(row["passed"] for pair, score in pairs.items() if name in pair
                            for row in score["landmarks"].values()) for name in rgb}
    edits = prepare(cli, template, profile, env, out / "warmth", rgb, BOXES, registered)
    return {"pair_readings": {f"{a}--{b}": row for (a, b), row in pairs.items()}, "edits": edits}


def run(source, out, anchor_only, warmth):
    if rawpy.__version__ != "0.28.0":
        raise ValueError("Expected RawPy 0.28.0")
    frames, receipt = certify(source)
    first = frames[next(iter(FILES))]["sensor"]
    red, green, blue, green_two = first["room_wb"]
    wb = [red, green, blue, green_two or green]
    out.mkdir()
    images = {}
    for name in (list(FILES)[:1] if anchor_only else FILES):
        images[name] = render(source / name, wb, first["white"])
        png = out / Path(name).with_suffix(".png")
        Image.fromarray(srgb8(images[name])).save(png)
        frames[name]["png_sha256"] = sha256(png.read_bytes()).hexdigest()
    comparisons = {f"{a}--{b}": registration(images[a], images[b]) for a, b in combinations(images, 2)}
    result = {"frames": frames, "archive": receipt, "fixed_wb": wb, "fixed_white_level": first["white"],
              "rawpy_version": rawpy.__version__, "libraw_version": rawpy.libraw_version, "comparisons": comparisons}
    if warmth:
        result["warmth"] = score_warmth(out, images)
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--anchor-only", action="store_true")
    mode.add_argument("--warmth", action="store_true")
    args = parser.parse_args()
    run(args.source, args.out, args.anchor_only, args.warmth)
