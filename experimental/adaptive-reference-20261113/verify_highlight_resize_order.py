"""Recompute logged comparisons from saved images and check the original-photo matches."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from audit_lutbench_local_originals import feature


LUMA = np.array([0.2126, 0.7152, 0.0722])


def identity(path):
    return sha256(path.read_bytes()).hexdigest()


def read_png(path):
    with Image.open(path) as photo:
        if photo.mode != "RGB" or photo.format != "PNG":
            raise ValueError(f"Invalid PNG: {path}")
        return np.array(photo, dtype=np.int32)


def verify_order(first, second):
    file = first / "results.json"
    assert identity(file) == identity(second / file.name)
    recorded = json.loads(file.read_bytes())
    images, checks, identities = 0, 0, 0
    for name, looks in recorded["results"].items():
        for look, cases in looks.items():
            for variant, data in cases.items():
                directory = Path(name) / look / variant
                frames = {}
                for key, digest in data["files"].items():
                    relative = directory / f"{key}.png"
                    assert identity(first / relative) == digest == identity(second / relative)
                    frames[key] = read_png(first / relative)
                    assert list(frames[key].shape) == data["shape"]
                    images += 1
                origin = frames["original"]
                expected = frames["grade-then-resize"]
                actual = frames["resize-then-grade"]
                gap = actual - expected
                np.testing.assert_array_equal(frames["abs-error-x16"], np.minimum(np.abs(gap)*16, 255))
                if look == "identity":
                    np.testing.assert_array_equal(origin, expected)
                    np.testing.assert_array_equal(origin, actual)
                    identities += 1
                y = origin @ LUMA
                shades = np.ptp(origin, axis=-1) <= 22
                pale = shades & (y >= 140) & (y <= 245)
                masks = {"whole": np.ones(y.shape, bool), "pale": pale, "high_pale": pale & (y >= 220)}
                for zone, area in masks.items():
                    row = data["scores"][zone]
                    assert row["pixels"] == int(area.sum())
                    if row["available"]:
                        delta = gap[area]
                        np.testing.assert_allclose(row["mae"], np.abs(delta).mean())
                        np.testing.assert_allclose(row["pixel_p95_mae"],
                                                   np.percentile(np.abs(delta).mean(axis=-1), 95))
                        assert row["max_channel"] == int(np.abs(delta).max())
                        np.testing.assert_allclose(row["median_luma_delta"], np.median(delta @ LUMA))
                        np.testing.assert_allclose(row["median_red_minus_blue_delta"],
                                                   np.median(delta[:, 0] - delta[:, 2]))
                        reference, result = (expected-origin)[area], (actual-origin)[area]
                        if row["projection"] is not None:
                            np.testing.assert_allclose(row["projection"],
                                                       np.sum(reference*result)/np.sum(reference**2))
                        checks += 1
    board = first / "compare.png"
    assert identity(board) == recorded["panel_sha256"] == identity(second / board.name)
    return {"png": images+1, "area_scores": checks, "identity_cases": identities}


def align(query, candidate):
    sift = cv2.SIFT_create(nfeatures=600, contrastThreshold=.018)
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    height, width = candidate.shape[:2]
    side = min(1., 480/max(height,width))
    small = cv2.resize(candidate.astype(np.uint8), (round(width*side),round(height*side)), interpolation=cv2.INTER_AREA)
    qa, descriptors_qa = feature(query.astype(np.uint8), sift)
    kb, descriptors_kb = feature(small, sift)
    closest = {}
    for m, n in sorted(matcher.knnMatch(descriptors_qa, descriptors_kb, k=2), key=lambda pair: pair[0].distance):
        if m.distance < .72*n.distance:
            closest.setdefault(m.trainIdx, m)
    before = np.array([qa[m.queryIdx].pt for m in closest.values()], dtype=np.float32)
    after = np.array([kb[m.trainIdx].pt for m in closest.values()], dtype=np.float32)
    cv2.setRNGSeed(47)
    affine, chosen = cv2.estimateAffine2D(before, after, method=cv2.RANSAC, ransacReprojThreshold=2.,
                                         maxIters=1000, confidence=.99, refineIters=10)
    warped = cv2.warpAffine(small, affine, query.shape[1::-1], flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
    valid = cv2.warpAffine(np.ones(small.shape[:2], dtype=np.float32), affine, query.shape[1::-1],
                           flags=cv2.WARP_INVERSE_MAP|cv2.INTER_LINEAR)
    support = cv2.erode((valid > .999).astype(np.uint8), np.ones((5,5),np.uint8)).astype(bool)
    gray = [cv2.cvtColor(img.astype(np.uint8),cv2.COLOR_RGB2GRAY) for img in (query, warped)]
    gradient = [np.stack([cv2.Sobel(image,cv2.CV_32F,1,0),cv2.Sobel(image,cv2.CV_32F,0,1)],axis=-1)[support].ravel()
                for image in gray]
    cosine = float(np.dot(*gradient)/(np.linalg.norm(gradient[0])*np.linalg.norm(gradient[1])))
    delta = (warped.astype(float)-query) @ LUMA
    return {"contributing_inliers": int(chosen.sum()), "eroded_overlap": float(support.mean()),
            "gradient_cosine": cosine, "cache_minus_published_luma_median": float(np.median(delta[support])),
            "luma_difference_mae": float(np.abs(delta[support]).mean())}


def verify_source(first, second, cache):
    report = first / "results.json"
    assert identity(report) == identity(second / report.name)
    found = json.loads(report.read_bytes())
    detail = {}
    for name, items in found["eligible"].items():
        for item in items:
            query = read_png(first / "query" / f"{name}-original.png")
            with Image.open(cache / item["path"]) as raw:
                candidate = np.array(raw.convert("RGB"))
            proof = align(query, candidate)
            assert proof["contributing_inliers"] >= 12
            detail[name] = {"cache_id": item["id"], **proof}
    return {"searched": found["scanned"], "matches": detail}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("order_a", "order_b", "audit_a", "audit_b", "cache"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(json.dumps({"resize": verify_order(args.order_a,args.order_b),
                      "source": verify_source(args.audit_a,args.audit_b,args.cache)}, indent=2))
