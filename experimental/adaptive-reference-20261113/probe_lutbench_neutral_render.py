"""Compare only the neutral RAW highlight curve against hard clipping."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image

from audit_lutbench_local_originals import feature
from probe_lutbench_shared_look_coverage import FIGURE_SHA, get_areas, prepare
from probe_reference_relative_cast import digest

RAW_SHA = "54412c17c8f61aa1a977cea17fb72e1525e2bc54770ce4e2b1ac903d6b1c9a33"
LONG_SIDE = 384
KNEE = 0.75
CURVE_A = 0.04247


def decode(path, decoder):
    sys.path.insert(0, str(decoder.resolve()))
    import rawpy

    if rawpy.__version__ != "0.28.0" or rawpy.libraw_version != (0, 22, 2):
        raise ValueError("Unexpected RAW decoder release")
    with rawpy.imread(str(path)) as raw:
        decoded = raw.postprocess(use_camera_wb=True, use_auto_wb=False, half_size=True,
                                  output_color=rawpy.ColorSpace.sRGB, gamma=(1, 1),
                                  no_auto_bright=True, bright=1/16, output_bps=16,
                                  highlight_mode=rawpy.HighlightMode.Blend)
    if decoded.dtype != np.uint16 or decoded.shape[-1] != 3:
        raise ValueError("Expected a linear RGB16 decode")
    height, width = decoded.shape[:2]
    size = tuple(round(axis*LONG_SIDE/max(height, width)) for axis in (width, height))
    linear = cv2.resize(decoded.astype(np.float64)*(16/65535), size, interpolation=cv2.INTER_AREA)
    return linear, list(decoded.shape)


def render(linear, compress):
    rgb = linear.copy()
    if compress:
        high = rgb > KNEE
        rgb[high] = KNEE + CURVE_A*np.log1p((rgb[high]-KNEE)/CURVE_A)
    rgb = np.clip(rgb, 0, 1)
    encoded = np.where(rgb <= .0031308, 12.92*rgb, 1.055*rgb**(1/2.4)-.055)
    return np.rint(encoded*65535).astype(np.uint16)


def as_rgb8(image):
    return np.rint(image/257.).astype(np.uint8)


def alignment(query, candidate):
    sift = cv2.SIFT_create(nfeatures=600, contrastThreshold=.018)
    query_points, query_keys = feature(query, sift)
    candidate_points, candidate_keys = feature(candidate, sift)
    if query_keys is None or candidate_keys is None or len(candidate_keys) < 2:
        raise ValueError("Insufficient geometry descriptors")
    closest = {}
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    for first, second in sorted(matcher.knnMatch(query_keys, candidate_keys, k=2),
                                key=lambda pair: pair[0].distance):
        if first.distance < .72*second.distance:
            closest.setdefault(first.trainIdx, first)
    if len(closest) < 12:
        raise ValueError("Insufficient geometry correspondences")
    query_xy = np.array([query_points[m.queryIdx].pt for m in closest.values()], dtype=np.float32)
    candidate_xy = np.array([candidate_points[m.trainIdx].pt for m in closest.values()], dtype=np.float32)
    matrix, inliers = cv2.estimateAffine2D(query_xy, candidate_xy, method=cv2.RANSAC,
                                          ransacReprojThreshold=2., maxIters=1000,
                                          confidence=.99, refineIters=10)
    if matrix is None or inliers is None:
        raise ValueError("Geometry fit failed")
    selected = inliers[:, 0].astype(bool)
    coverage = np.ptp(query_xy[selected], axis=0)/np.array(query.shape[1::-1])
    return matrix, int(selected.sum()), coverage


def write16(path, rgb):
    ok, encoded = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise OSError(f"Could not encode {path}")
    path.write_bytes(encoded.tobytes())


def compare(raw, decoder, figure, output):
    if digest(raw) != RAW_SHA:
        raise ValueError("Unexpected FiveK RAW input")
    cv2.setNumThreads(1)
    cv2.setRNGSeed(47)
    output.mkdir()
    slot = prepare(figure, output / "figure")["portrait"]["original"]
    with Image.open(slot.path) as image:
        original = np.array(image.convert("RGB"))

    linear, decode_shape = decode(raw, decoder)
    variants = {label: render(linear, use_curve) for label, use_curve in
                (("compress", True), ("clip", False))}
    for label, image in variants.items():
        write16(output / f"{label}-384-rgb16.png", image)

    matrix, count, coverage = alignment(original, as_rgb8(variants["compress"]))
    size = original.shape[1::-1]

    def warp(image, method=cv2.INTER_LINEAR):
        return cv2.warpAffine(image, matrix, size, flags=cv2.WARP_INVERSE_MAP | method)

    floating_support = warp(np.ones(linear.shape[:2], dtype=np.float32))
    eligible = cv2.erode((floating_support > .999).astype(np.uint8),
                         np.ones((5, 5), np.uint8)).astype(bool)
    if count < 12 or np.any(coverage < .25) or eligible.mean() < .90:
        raise ValueError("Could not validate the frozen alignment")
    active = warp(np.any(linear > KNEE, axis=-1).astype(np.uint8), cv2.INTER_NEAREST).astype(bool)
    Image.fromarray(eligible.astype(np.uint8)*255).save(output / "valid.png")
    Image.fromarray(active.astype(np.uint8)*255).save(output / "curve-active.png")
    aligned = {label: as_rgb8(warp(image)) for label, image in variants.items()}
    for label, image in aligned.items():
        Image.fromarray(image).save(output / f"{label}-aligned.png")
    Image.fromarray(np.concatenate([original, aligned["compress"], aligned["clip"]], axis=1)).save(
        output / "compare.png")

    areas = get_areas("portrait", original)
    stats = {}
    for name in ("whole", "pale", "left_face", "right_face"):
        region = areas[name] & eligible
        size = int(region.sum())
        if size < 64:
            raise ValueError(f"Insufficient valid pixels in the frozen area: {name}")
        expected = original[region].astype(np.int16)
        compressed, clipped = (aligned[label][region].astype(np.int16) for label in ("compress", "clip"))
        error_compressed = float(np.abs(compressed-expected).mean())
        error_clipped = float(np.abs(clipped-expected).mean())
        stats[name] = {
            "pixels": size,
            "compress_mae": error_compressed,
            "clip_mae": error_clipped,
            "error_reduction": error_clipped - error_compressed,
            "compress_vs_clip_mae": float(np.abs(compressed-clipped).mean()),
            "curve_activation": float(active[region].mean()),
        }
    report = {
        "raw_sha256": RAW_SHA, "figure_sha256": FIGURE_SHA,
        "decode_shape": decode_shape, "render_shape": list(linear.shape),
        "linear_max": float(linear.max()),
        "affine": matrix.tolist(), "inliers": count, "keypoint_span": coverage.tolist(),
        "support": float(eligible.mean()), "metrics": stats,
        "passed": stats["pale"]["error_reduction"] >= .5
        and all(row["compress_mae"] <= 3 for row in stats.values()),
        "output_sha256": {path.name: digest(path) for path in sorted(output.glob("*.png"))},
    }
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("raw", "decoder", "figure", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    compare(args.raw, args.decoder, args.figure, args.output)
