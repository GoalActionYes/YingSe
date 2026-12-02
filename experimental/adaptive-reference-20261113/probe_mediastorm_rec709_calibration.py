"""Compare a fixed ARRI standard display conversion with a published Rec.709 frame."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import PyOpenColorIO as ocio

from audit_mediastorm_graded_frame_alignment import PUBLISHER_REV, read_frame


LUT_SHA = "ab9618bc72dc3fab3e1d23a0c25ffd9cfb0491ed715448a629e44939cbd3f4b4"


def apply_lut(source, path):
    if sha256(path.read_bytes()).hexdigest() != LUT_SHA:
        raise ValueError("Unexpected ARRI full-range display LUT")
    transform = ocio.FileTransform(src=str(path.resolve()), interpolation=ocio.INTERP_TETRAHEDRAL)
    processor = ocio.Config.CreateRaw().getProcessor(transform).getDefaultCPUProcessor()
    pixels = np.ascontiguousarray(source, dtype=np.float32) / np.float32(255)
    processor.applyRGB(pixels)
    if not np.isfinite(pixels).all():
        raise ValueError("Nonfinite LUT output")
    return np.rint(np.clip(pixels, 0., 1.) * np.float32(255)).astype(np.uint8)


def compare(image, published):
    signed = image.astype(np.int16) - published.astype(np.int16)
    abs_diff = np.abs(signed)
    height, width = published.shape[:2]
    h, w = height // 2, width // 2
    quadrants = {
        "top_left": abs_diff[:h, :w],
        "top_right": abs_diff[:h, w:],
        "bottom_left": abs_diff[h:, :w],
        "bottom_right": abs_diff[h:, w:],
    }
    return {
        "mean_absolute_rgb8": float(abs_diff.mean()),
        "within_five": float(np.mean(abs_diff.sum(axis=2) <= 15)),
        "median_signed_rgb8": np.median(signed, axis=(0, 1)).tolist(),
        "quadrant_mae": {name: float(region.mean()) for name, region in quadrants.items()},
    }


def comparison_image(raw, rendered, published):
    width, height = 480, 270
    panel = Image.new("RGB", (3 * width, height + 26), "#222222")
    draw = ImageDraw.Draw(panel)
    for i, (label, rgb) in enumerate((
        ("R025 / LogC4 code values", raw),
        ("R025 / ARRI Rec.709", rendered),
        ("R024 / Published Rec.709", published),
    )):
        x = i * width
        draw.text((x + 10, 7), label, fill="white")
        panel.paste(Image.fromarray(rgb).resize((width, height), Image.Resampling.LANCZOS), (x, 26))
    return panel


def run(frames, lut, out):
    source = read_frame(frames, "R025")
    published = read_frame(frames, "R024")
    if source.shape != (1080, 1920, 3) or published.shape != source.shape:
        raise ValueError("Frame size falls outside the fixed aligned pair")
    rendered = apply_lut(source, lut)
    metric = compare(rendered, published)
    out.mkdir()
    Image.fromarray(rendered).save(out / "rendered-rec709.png")
    comparison_image(source, rendered, published).save(out / "compare.png")
    result = {
        "release": PUBLISHER_REV,
        "source": "R025",
        "published": "R024",
        "shape": list(source.shape),
        "lut_sha256": LUT_SHA,
        "original": compare(source, published),
        "standard_display": metric,
        "passed": (
            metric["mean_absolute_rgb8"] <= 3.
            and max(metric["quadrant_mae"].values()) <= 5.
            and metric["within_five"] >= .90
        ),
    }
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    parser.add_argument("lut", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.frames, args.lut, args.output)
