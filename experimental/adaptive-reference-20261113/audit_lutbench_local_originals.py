"""Locate the source of published look thumbnails in a fixed already-used photo cache."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageOps

from probe_lutbench_shared_look_coverage import FIGURE_SHA, ROWS, prepare
from probe_commons_authored_portrait_replay import pixels


COHORTS = ("cohort-training-coverage-v1", "cohort-training-coverage-v2",
           "cohort-v2", "cohort-multiref-v1", "cohort-v1")


def feature(image, sift):
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    if max(gray.shape) > 480:
        height, width = gray.shape
        size = tuple(round(side * 480 / max(gray.shape)) for side in (width, height))
        gray = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
    return sift.detectAndCompute(cv2.equalizeHist(gray), None)


def match(query, candidate, shape, matcher):
    key_query, desc_query = query
    key_candidate, desc_candidate = candidate
    if desc_query is None or desc_candidate is None or len(desc_candidate) < 2:
        return {"inliers": 0, "eligible": False}
    ranked = matcher.knnMatch(desc_query, desc_candidate, k=2)
    unique = {}
    for m, n in sorted(ranked, key=lambda pair: pair[0].distance):
        if m.distance < .72 * n.distance and m.trainIdx not in unique:
            unique[m.trainIdx] = m
    if len(unique) < 6:
        return {"inliers": 0, "ratio_matches": len(unique), "eligible": False}
    qa = np.array([key_query[m.queryIdx].pt for m in unique.values()], dtype=np.float32)
    ca = np.array([key_candidate[m.trainIdx].pt for m in unique.values()], dtype=np.float32)
    matrix, inliers = cv2.estimateAffine2D(qa, ca, method=cv2.RANSAC, ransacReprojThreshold=2.,
                                          maxIters=1000, confidence=.99, refineIters=10)
    if matrix is None:
        return {"inliers": 0, "ratio_matches": len(unique), "eligible": False}
    selected = inliers[:,0].astype(bool)
    count = int(selected.sum())
    spread = np.ptp(qa[selected], axis=0) / np.array(shape[1::-1])
    projected = qa[selected] @ matrix[:, :2].T + matrix[:, 2]
    return {"inliers": count, "ratio_matches": len(unique), "both_axes": spread.tolist(),
            "median_residual": float(np.median(np.linalg.norm(projected-ca[selected], axis=1))),
            "eligible": count >= 12 and bool(np.all(spread >= .25))}


def cache_paths(base):
    originals = {}
    for name in COHORTS:
        directory = base / name / "srgb-v1" / "content_images"
        for path in sorted(directory.rglob("*.png")):
            number = path.name.split(".", 1)[0]
            originals.setdefault(number, path)
    return originals


def run(figure, cache, out):
    started = monotonic()
    out.mkdir()
    known = prepare(figure, out / "query")
    sift = cv2.SIFT_create(nfeatures=600, contrastThreshold=.018)
    cv2.setNumThreads(1)
    cv2.setRNGSeed(47)
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    queries = {name: pixels(known[name]["original"]) for name in ROWS}
    query_keys = {name: feature(image, sift) for name, image in queries.items()}
    controls = {}
    for name in ROWS:
        controls[name] = {
            other: match(query_keys[name], feature(pixels(known[other]["warm"]), sift),
                         queries[name].shape[:2], matcher) for other in ROWS
        }
    if not all(controls[n][n]["eligible"] for n in ROWS) or any(
            row["eligible"] for name, cases in controls.items() for other, row in cases.items() if other != name):
        raise RuntimeError("Known source identity controls failed")
    originals = cache_paths(cache)
    if not originals:
        raise ValueError("No existing development files")
    candidates = {name: [] for name in ROWS}
    cache_sha = sha256()
    skipped = []
    for number, path in sorted(originals.items()):
        with Image.open(path) as photo:
            image = np.array(ImageOps.exif_transpose(photo).convert("RGB"))
        relpath = path.relative_to(cache).as_posix()
        cache_sha.update(relpath.encode()+b"\0"+sha256(image.tobytes()).digest())
        keys = feature(image, sift)
        if keys[1] is None:
            skipped.append(number)
        for query, keys_query in query_keys.items():
            row = match(keys_query, keys, queries[query].shape[:2], matcher)
            candidates[query].append({"id": number, "path": relpath, **row})
    best = {name: sorted(rows, key=lambda item: (-item["inliers"], item["id"]))[:5]
            for name, rows in candidates.items()}
    eligible = {name: [item for item in rows if item["eligible"]] for name, rows in candidates.items()}
    report = {"figure_sha256": FIGURE_SHA, "cache_sha256": cache_sha.hexdigest(), "cache_cohorts": COHORTS,
              "scanned": len(originals), "missing_feature": skipped, "known_controls": controls,
              "best": best, "eligible": eligible, "outcome_requires_visual_confirmation": True}
    (out / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"{len(originals)} checked, candidates by query {[len(v) for v in eligible.values()]} in {monotonic()-started:.2f}s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("figure", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.figure, arguments.cache, arguments.output)
