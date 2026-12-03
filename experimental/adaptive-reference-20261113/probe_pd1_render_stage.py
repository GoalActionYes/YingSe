"""Compare a pinned CAM16 edit before and after the sRGB export boundary."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageDraw

from render_rawtherapee_sky_pair import check, disabled, render


SECTION = b"Color appearance"
CLI_HASH = "9172a03896f0200daf621909b024f6cd65a24837cad56d0748730b2fa6d2fb6a"
SOURCES = {
    "dance": {
        "ARW": "5ae6c9fc6a0b0cc1778cbd00668aab541ac23a54d7352c95e5eb357ba67ac126",
        "pp3": "3dd10feb14c63682144dbd4ee0230cbe76f30567b8b6a96c568afc6331589a21",
        "jpg": "d595776a656224d6e3ea7ef5839f59ecb8a7f2d08bcca05187a3e389bd155c04",
    },
    "horse": {
        "NEF": "86d9f43f0f0c829d2ca03da536db1373194b8fd0a1aac4ddeb207339fc9c7094",
        "pp3": "dd089f2fcb7d082a59db1ed71cbe45e8ee02edc3083dff5dd5d58161084e3ca7",
        "jpg": "046f5ef73f23c9c67d41d3c40807252383ca6e3eb6cf50fb87d4aa5526510764",
    },
}
NEUTRAL = b"""[Version]
AppVersion=5.13
Version=350

[Color Management]
InputProfile=(embedded)
WorkingProfile=ProPhoto
WorkingTRC=none
OutputProfile=RTv4_sRGB
OutputProfileIntent=Relative
OutputBPC=true

"""


def section_match(profile):
    sections = list(re.finditer(rb"(?ms)^\[Color appearance\]\r?\n.*?(?=^\[|\Z)", profile))
    if len(sections) != 1:
        raise ValueError("Expected a single Color appearance section")
    return sections[0]


def read_png16(path):
    with Image.open(path) as image:
        icc = image.info["icc_profile"]
        description = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(icc)))
        if description.strip() != "RTv4_sRGB":
            raise ValueError(f"Unexpected ICC description: {path.name} / {description!r}")
    pixels = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if pixels is None or pixels.dtype != np.uint16 or pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ValueError(f"Expected an RGB16 PNG: {path.name}")
    return pixels[:, :, ::-1].copy(), icc


def preview(pixels, width=768):
    height, original_width = pixels.shape[:2]
    scale = width / max(height, original_width)
    shrunk = cv2.resize(pixels, (round(original_width * scale), round(height * scale)),
                        interpolation=cv2.INTER_AREA)
    return ((shrunk.astype(np.uint32) + 128) // 257).astype(np.uint8)


def author_anchor(jpeg, pixels, icc):
    with Image.open(jpeg) as image:
        published_icc = image.info.get("icc_profile")
        height, width = pixels.shape[:2]
        result = {
            "published_size": list(image.size),
            "same_geometry": image.size == (width, height),
            "published_icc_sha256": sha256(published_icc).hexdigest() if published_icc else None,
            "same_icc": published_icc == icc,
        }
        if not result["same_geometry"] or not published_icc:
            return result
        original = image.convert("RGB")
        if published_icc != icc:
            original = ImageCms.profileToProfile(
                original, ImageCms.ImageCmsProfile(BytesIO(published_icc)),
                ImageCms.ImageCmsProfile(BytesIO(icc)), outputMode="RGB",
            )
        current = preview(pixels)
        original = cv2.resize(np.asarray(original), current.shape[1::-1],
                              interpolation=cv2.INTER_AREA)
        error = np.abs(current.astype(np.int16) - original)
        result["preview_mae_rgb8"] = round(float(error.mean()), 6)
        result["within_3_rgb8"] = result["preview_mae_rgb8"] <= 3
        return result


def finish_stats(numbers):
    return {key: round(float(value), 6) if value is not None else None
            for key, value in numbers.items()}


def grade_measure(reference, replay, error):
    pixel_error = np.mean(error, axis=-1)
    strength = float(np.mean(np.abs(reference), dtype=np.float64))
    denominator = np.einsum("i,i->", reference.ravel(), reference.ravel(), dtype=np.float64)
    projection = float(np.einsum("i,i->", reference.ravel(), replay.ravel(), dtype=np.float64) /
                       denominator) if denominator else None
    mae = float(np.mean(pixel_error, dtype=np.float64))
    return finish_stats({
        "reference_strength": strength,
        "replay_mae": mae,
        "replay_pixel_mae_p95": np.percentile(pixel_error, 95),
        "pixel_fraction_above_12": np.mean(pixel_error > 12),
        "response_projection": projection,
    }) | {"informative": strength >= 1, "within_limits": strength >= 1 and mae <= 3 and
          projection is not None and .75 <= projection <= 1.25}


def write_board(path, images, icc):
    tiles = [(label, Image.fromarray(preview(pixels, 512))) for label, pixels in images]
    width, height = tiles[0][1].size
    board = Image.new("RGB", (2 * width, 2 * (height + 26)), "#222222")
    draw = ImageDraw.Draw(board)
    for index, (label, tile) in enumerate(tiles):
        x = (index % 2) * width
        y = (index // 2) * (height + 26)
        draw.text((x + 9, y + 6), label, fill="white")
        board.paste(tile, (x, y + 26))
    board.save(path, icc_profile=icc)


def run_case(name, raw, original, published, donor, cli, out, env):
    out.mkdir()
    own = section_match(original)
    native = original[:own.start()] + donor + original[own.end():]
    late = NEUTRAL + donor

    def render_state(label, source, data):
        pp3, png = (out / label).with_suffix(".pp3"), (out / label).with_suffix(".png")
        pp3.write_bytes(data)
        render(cli, source, pp3, png, env, depth=16)
        return png

    native_off = render_state("native-off", raw, disabled(native, section=SECTION))
    native_on = render_state("native-on", raw, native)
    late_off = render_state("late-off", native_off, disabled(late, section=SECTION))
    late_on = render_state("late-on", native_off, late)
    author = native_on if native == original else render_state("author", raw, original)

    baseline, icc = read_png16(native_off)
    graded, native_icc = read_png16(native_on)
    neutral, neutral_icc = read_png16(late_off)
    replay, replay_icc = read_png16(late_on)
    if any(item.shape != baseline.shape for item in (graded, neutral, replay)):
        raise ValueError(f"Changed geometry across rendering paths: {name}")
    if not icc == native_icc == neutral_icc == replay_icc:
        raise ValueError(f"Changed output profile across rendering paths: {name}")

    zero_error = np.abs(neutral.astype(np.int32) - baseline)
    zero_mae = float(zero_error.mean() / 257)
    zero_p99 = float(np.percentile(zero_error, 99) / 257)
    del zero_error
    author_pixels, author_icc = (graded, icc) if author == native_on else read_png16(author)
    result = {
        "size": list(baseline.shape[1::-1][:2]),
        "icc_sha256": sha256(icc).hexdigest(),
        "author_anchor": author_anchor(published, author_pixels, author_icc),
        "close_control": finish_stats({"mae": zero_mae, "channel_p99": zero_p99}) |
        {"passed": zero_mae <= 1 and zero_p99 <= 2},
        "rgb16_hashes": {label: sha256(item).hexdigest() for label, item in (
            ("native_off", baseline), ("native_on", graded),
            ("late_off", neutral), ("late_on", replay), ("author", author_pixels),
        )},
    }
    write_board(out / "comparison.png", (
        ("CAM16 off | RAW export", baseline), ("CAM16 on | RAW development", graded),
        ("CAM16 off | sRGB reimport", neutral), ("CAM16 on | sRGB reimport", replay),
    ), icc)

    if not result["close_control"]["passed"]:
        return result

    luminance = cv2.transform(baseline, np.array([[.2126, .7152, .0722]], np.float32))
    high = baseline.max(axis=-1)
    near = (luminance >= 140 * 257) & (high <= 250 * 257) & (
        (high - baseline.min(axis=-1)) <= 12 * 257)
    native_delta = (graded.astype(np.float32) - baseline) / 257
    late_delta = (replay.astype(np.float32) - neutral) / 257
    error = np.abs((replay.astype(np.float32) - graded) / 257)
    result["regions"] = {
        "whole": grade_measure(native_delta, late_delta, error) |
        {"pixels": baseline.shape[0] * baseline.shape[1]},
        "bright_neutral": {"pixels": int(near.sum())},
    }
    if result["regions"]["bright_neutral"]["pixels"] >= 256:
        result["regions"]["bright_neutral"].update(grade_measure(
            native_delta[near], late_delta[near], error[near]))
    return result


def run(source, cli, out, threads):
    source, cli, out = (item.absolute() for item in (source, cli, out))
    if not all(str(path).isascii() for path in (source, cli, out)):
        raise ValueError("Use ASCII paths for the RawTherapee CLI")
    check(cli, CLI_HASH)
    profiles = {}
    for name, hashes in SOURCES.items():
        for extension, digest in hashes.items():
            data = check(source / f"{name}.{extension}", digest)
            if extension == "pp3":
                profiles[name] = data
    donor = section_match(profiles["dance"])[0]
    out.mkdir(exist_ok=False)
    env = dict(os.environ, RT_SETTINGS=str(out / "settings"), RT_CACHE=str(out / "cache"),
               OMP_NUM_THREADS=str(threads))
    results = {
        "cli_sha256": CLI_HASH, "sources": SOURCES, "shared_section_sha256": sha256(donor).hexdigest(),
        "threads": threads, "cases": {},
    }
    for name, extension in (("dance", "ARW"), ("horse", "NEF")):
        results["cases"][name] = run_case(
            name, source / f"{name}.{extension}", profiles[name], source / f"{name}.jpg",
            donor, cli, out / name, env,
        )
        print(name, json.dumps(results["cases"][name], ensure_ascii=False), flush=True)
    (out / "result.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n",
                                    encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--threads", type=int, choices=(1, 2), default=2)
    run(**vars(parser.parse_args()))
