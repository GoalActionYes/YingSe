"""Check native geometry of two published CameraLogBench before/after pairs."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from probe_synclight_cross_view import accepted_points


PUBLISHER_REV = "234a74607d82869c740eec0021584da5f4963eba"
CATALOGUE_SHA = "9ea0259ffe8b7dacab0979980bdccaf671c1ab8d00b997f7aed84d0c0c24c883"
FRAMES = {
    "R024": (2760894, "03184138c04c68a1debe172d882ebe7473bc16959475d6a06d260544501ac877"),
    "R025": (1831898, "311b6607b141c3396e98e8a3e90d02bb96672b70b7481a262ade11c608925226"),
    "R161": (1729134, "20adcb55deb94008f33dcce71600f50b39cdf9e832e132043990e6174c8b8e51"),
    "R283": (2758816, "b1164e7f0aa1b68c7c58f0e5c196893e169976b826e7f902f5f9c7f5e54333df"),
}
PAIRS = (("R025", "R024", "rec709"), ("R161", "R283", "look"))
WINDOW_CENTRES = ((.25, .25), (.75, .25), (.50, .50), (.25, .75), (.75, .75))


def verify_catalogue(path):
    if sha256(path.read_bytes()).hexdigest() != CATALOGUE_SHA:
        raise ValueError("Ground-truth CSV does not match the audited release")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = {row["id"]: row for row in csv.DictReader(stream)}
    for parent, child, kind in PAIRS:
        raw, grade = rows[parent], rows[child]
        if (raw["curve"], raw["gamut"], raw["camera_model"]) != (
            "arri_logc4", "arri_awg4", "ARRI ALEXA 35",
        ) or (grade["graded_from"], grade["look"], grade["gamut"], grade["camera_model"]) != (
            parent, kind, "rec709", raw["camera_model"],
        ):
            raise ValueError(f"Unexpected pairing or encoding for {parent}, {child}")


def read_frame(folder, frame_id):
    path = folder / f"{frame_id}-p50.webp"
    expected_size, digest = FRAMES[frame_id]
    if path.stat().st_size != expected_size or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Frame identity mismatch: {path}")
    with Image.open(path) as image:
        if image.mode != "RGB" or image.format != "WEBP" or image.n_frames != 1:
            raise ValueError(f"Unexpected encoding: {path}")
        return np.array(image)


def local_phase(first, second):
    height, width = first.shape[:2]
    planes = [cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) for image in (first, second)]
    half_height, half_width = height // 6, width // 6
    window = cv2.createHanningWindow((2 * half_width, 2 * half_height), cv2.CV_32F)
    checks = []
    for x_frac, y_frac in WINDOW_CENTRES:
        x, y = round(width * x_frac), round(height * y_frac)
        areas = [
            cv2.equalizeHist(plane[y-half_height:y+half_height, x-half_width:x+half_width])
            .astype(np.float32)
            for plane in planes
        ]
        shift, response = cv2.phaseCorrelate(*areas, window)
        checks.append({
            "centre": [x, y], "shift_xy": list(shift), "response": response,
            "distance_px": float(np.linalg.norm(shift)),
        })
    return checks


def measure(sift, first, second):
    result = {"shapes": [list(first.shape), list(second.shape)], "passed": False}
    if first.shape != second.shape:
        return result
    height, width = first.shape[:2]
    windows = local_phase(first, second)
    responsive = [row for row in windows if row["response"] >= .15]
    result.update(windows=windows, responsive_windows=len(responsive))
    screening, points = accepted_points(sift, first, second)
    result["feature_screening"] = screening
    if points is None:
        return result
    source, target = points
    matrix, mask = cv2.estimateAffine2D(
        source, target, method=cv2.RANSAC, ransacReprojThreshold=1.,
    )
    if matrix is None or not mask.any():
        return result
    keep = mask[:, 0].astype(bool)
    corners = np.array([[0, 0], [width-1, 0], [0, height-1], [width-1, height-1]])
    corner_delta = corners @ (matrix[:, :2] - np.eye(2)).T + matrix[:, 2]
    max_corner = float(np.linalg.norm(corner_delta, axis=1).max())
    native_distance = np.linalg.norm(source[keep] - target[keep], axis=1)
    fraction_at_one = float(np.mean(native_distance <= 1.))
    inliers = int(keep.sum())
    coverage = [
        float(cv2.contourArea(cv2.convexHull(coords[keep])) / (width * height))
        for coords in (source, target)
    ]
    result.update(
        affine_src_to_grade=matrix.tolist(),
        affine_inliers=inliers,
        affine_fraction=inliers / len(source),
        affine_coverage=coverage,
        max_corner_shift_px=max_corner,
        fraction_at_one_px=fraction_at_one,
    )
    result["passed"] = bool(
        inliers >= 12 and inliers / len(source) >= .5 and min(coverage) >= .08
        and max_corner <= 1. and fraction_at_one >= .95 and len(responsive) >= 4
        and all(row["distance_px"] <= 1. for row in responsive)
    )
    return result


def run(catalogue, folder, report):
    verify_catalogue(catalogue)
    frames = {key: read_frame(folder, key) for key in FRAMES}
    cv2.setNumThreads(1)
    cv2.setRNGSeed(47)
    sift = cv2.SIFT_create(nfeatures=1500, contrastThreshold=.012)
    tone = np.rint(255 * (np.arange(256) / 255.) ** .70).astype(np.uint8)
    controls = {}
    for parent, _, _ in PAIRS:
        raw = frames[parent]
        height, width = raw.shape[:2]
        moved = cv2.warpAffine(
            raw, np.float32([[1, 0, 4], [0, 1, 0]]), (width, height),
            borderMode=cv2.BORDER_REFLECT_101,
        )
        controls[f"{parent}_tone"] = (True, measure(sift, raw, tone[raw]))
        controls[f"{parent}_shift4"] = (False, measure(sift, raw, moved))
    for (_, child, _), (parent, _, _) in zip(PAIRS, reversed(PAIRS), strict=True):
        controls[f"{parent}_{child}_mismatch"] = (False, measure(sift, frames[parent], frames[child]))
    controls_ok = all(expected == check["passed"] for expected, check in controls.values())
    real = {
        f"{parent}_{child}": {"label": kind, **measure(sift, frames[parent], frames[child])}
        for parent, child, kind in PAIRS
    } if controls_ok else {}
    result = {
        "release": PUBLISHER_REV,
        "source_ids": FRAMES,
        "controls_qualified": controls_ok,
        "controls": {key: {"expected": expected, **check} for key, (expected, check) in controls.items()},
        "real_pairs": real,
    }
    report.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not controls_ok:
        raise SystemExit("Alignment controls failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("frames", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    run(args.catalogue, args.frames, args.report)
