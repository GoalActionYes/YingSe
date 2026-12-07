"""Measure whether spatially consistent color-by-brightness identifies a toned reference."""
from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms

from probe_contentauth_tone_constrained_replay import LUMA, checker
from probe_display_p3_video import CASES, REGIONS
from probe_known_base_removal import reveal
from probe_target_mirror_chroma import CHECKPOINT, digest, panel, save
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("reference-toned-monochrome-protocol.md")
SOURCES = {
    "portrait": ("jianying-native-cross-scene-20261207/target-sdr-t1.png",
                 "8310c2230585466fb64d78ddda5456fd60c06c63325bdf2b62454442b0de6531"),
    "gros": ("jianying-gros-second-target-20261207/target-original.png",
             "fcd0fa1234c0ccebcecbd5c1821b77efda8a23f4b828116e964e44d5099795e3"),
    "author": ("reference-toned-monochrome-source/Sepia_sample.jpg",
               "43aa60828958d4960389b081013db0a9c29b10984356a5e145791abf2beab17f"),
    "cyan": ("jianying-native-cross-scene-20261207/reference-light-only.png",
             "36f1fe04ac6ee4f42bc235c4d4d6428e14e903cb9fa4704d7f6352154357ff36"),
    "cyan-warm": ("jianying-native-cross-scene-20261207/reference-light-and-warm-look.png",
                  "b19e2c20610f42cba112a8036473adad98d9e159103503464b24b2156fc83137"),
    **{name: (f"gros-video-light-native-verified-20261207/{name}-0.png", h) for name, h in {
        "cold": "22ade756c6a7fa916a48afe5621d78bdf3159b93dc7e01f929c8604880c3e5d1",
        "warm": "a47f3625d42b080ca8e54c9ef85ea7874ce2332525d61d372a8ea95bca1a459a",
        "low": "0bf73fe7d1842e6ffc56e465a99346a7eb2c8adc57c5964fbf784217dcd762ea",
        "med": "e8d0c85c23598c3924fdb8e7ca088e6dccff0cd9d3bcbee1a09b196df56e9158",
        "high": "c8618e969654953053b847fc4ca420fb3f7a8c17c0668089a3b7e0dbe7354a4f",
    }.items()},
}
STRENGTH = .8
AUTHOR_CROP = (0, 1588, 1246, 2382)
PALETTES = {"sepia": (30, (1, .12, -.72)), "blue": (32, (-.44, -.05, 1))}


def read(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected case input: {path.name}")
    with Image.open(path) as raw:
        rgb = raw.convert("RGB")
        profile = raw.info.get("icc_profile")
        if profile is not None:
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                            ImageCms.createProfile("sRGB"), outputMode="RGB")
        return np.asarray(rgb)


def brightness(rgb):
    return np.rint(rgb @ LUMA).astype(np.uint8)


def controlled(rgb, style):
    y = brightness(rgb).astype(np.float64)
    amplitude, rgb_direction = PALETTES[style]
    direction = np.array(rgb_direction) - np.dot(rgb_direction, LUMA)
    envelope = amplitude * (1 - np.abs(y / 127.5 - 1))
    return np.rint(np.clip(y[..., None] + envelope[..., None] * direction, 0, 255)).astype(np.uint8)


def predict(y, codes, shifts, *, taper_highlights=False):
    if taper_highlights and codes[-1] < 255:
        codes = np.append(codes, 255)
        shifts = np.vstack((shifts, np.zeros(3)))
    values = np.stack([np.interp(y, codes, channel) for channel in shifts.T], axis=-1)
    return np.rint(np.clip(y[..., None] + values, 0, 255)).astype(np.uint8)


def fit(y, offsets, mask):
    groups = np.bincount(y[mask], minlength=256)
    bins = np.flatnonzero(groups >= 12)
    return bins, np.array([np.median(offsets[mask & (y == shade)], axis=0) for shade in bins])


def classify(picture):
    with Image.fromarray(picture) as raw:
        raw.thumbnail((512, 512), Image.Resampling.LANCZOS)
        image = np.asarray(raw)
    y = brightness(image)
    offsets = image.astype(np.int16) - y[..., None]
    p05, p95 = np.percentile(y, [5, 95])
    chroma = float(np.median(np.ptp(image, axis=2)))
    h, w = y.shape
    grid = checker(image.shape)
    fits = []
    for mask in (grid, ~grid):
        bins, shifts = fit(y, offsets, mask)
        if len(bins) < 32:
            fits.append({"bins": len(bins), "passes": False})
            continue
        support = float(((y[~mask] >= bins[0]) & (y[~mask] <= bins[-1])).mean())
        error = np.max(np.abs(predict(y, bins, shifts).astype(np.int16) - image), axis=2)
        holdout = [float(np.percentile(error[ys, xs][~mask[ys, xs]], 95))
                   for ys in (slice(0, h // 2), slice(h // 2, h))
                   for xs in (slice(0, w // 2), slice(w // 2, w))]
        fits.append({"bins": len(bins), "coverage": support, "p95_by_quarter": holdout,
                     "passes": support >= .95 and max(holdout) <= 3})
    admitted = bool(p95 - p05 >= 64 and chroma >= 6 and all(row["passes"] for row in fits))
    proof = {"sample_shape": list(image.shape), "luma_span": float(p95 - p05), "median_channel_span": chroma,
             "folds": fits, "admitted": admitted}
    return proof, fit(y, offsets, np.ones(y.shape, dtype=bool)) if admitted else None


def score(frame, target, expected, boxes):
    regions = {"all": (0, 0, target.shape[1], target.shape[0]), **dict(zip(REGIONS, boxes))}
    rows = {}
    for zone, (x0, y0, x1, y1) in regions.items():
        area = np.s_[y0:y1, x0:x1]
        actual = frame[area].astype(np.float64) - target[area]
        wanted = expected[area].astype(np.float64) - target[area]
        effect = np.vdot(actual, wanted) / np.vdot(wanted, wanted) if np.abs(wanted).mean() >= 3 else None
        rows[zone] = {"mae": float(np.abs(actual - wanted).mean()),
                      "projection": float(effect) if effect is not None else None}
    endpoints = reveal(target, frame)
    passes = all(row["mae"] <= 3 and (row["projection"] is None or .75 <= row["projection"] <= 1.25)
                 for row in rows.values()) and endpoints <= .01
    return {"regions": rows, "new_endpoints": endpoints, "passes": passes}


def run(base, out, reverse, taper_highlights):
    started = monotonic()
    pictures = {k: read(base / path, identity) for k, (path, identity) in SOURCES.items()}
    author_page = pictures["author"]
    x0, y0, x1, y1 = AUTHOR_CROP
    if author_page.shape[:2] != (y1, x1):
        raise ValueError("Unexpected layout for the three-panel author JPEG")
    pictures["author-full"] = author_page
    pictures["author"] = author_page[y0:y1, x0:x1]
    proposals = {label: controlled(pictures[source], label) for label, source in (("sepia", "gros"), ("blue", "portrait"))}
    references = {**proposals, **{n: picture for n, picture in pictures.items() if n not in CASES}}
    measurements = {n: classify(references[n]) for n in sorted(references, reverse=reverse)}
    identities = {name: value for name, (_, value) in SOURCES.items()}
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Baseline checkpoint changed")
    out.mkdir()
    boards, scores = {}, {}
    author_endpoints = None
    for label in sorted(references, reverse=reverse):
        reference = references[label]
        target_name = "portrait" if label in ("sepia", "author", "author-full") else "gros"
        target = pictures[target_name]
        old = finish_spatial(target, engine.prepare(target, reference).apply(target), STRENGTH)
        curve = measurements[label][1]
        if curve is None:
            new = old
        else:
            toned = predict(brightness(target), *curve, taper_highlights=taper_highlights)
            new = finish_spatial(target, toned, STRENGTH)
        if label == "author":
            author_endpoints = reveal(target, new)
        panels = {"reference": reference, "original target": target, "13 baseline": old, "experiment": new}
        for view, data in panels.items():
            save(out / f"{label}-{view.replace(' ', '-')}.png", data)
        if label in proposals:
            expected = finish_spatial(target, controlled(target, label), STRENGTH)
            panels["desired"] = expected
            save(out / f"{label}-desired.png", expected)
            boxes = CASES[target_name][2]
            scores[label] = {"baseline": score(old, target, expected, boxes), "experiment": score(new, target, expected, boxes)}
        boards[label] = panels
    panel(out / "comparison.png", {n: boards[n] for n in ("sepia", "blue", "author", "author-full", "warm", "cyan-warm")})
    admitted = {name: node[0]["admitted"] for name, node in measurements.items()}
    success = all(admitted[n] == (n in ("author", *proposals)) for n in admitted) and all(
        result["experiment"]["passes"] for result in scores.values())
    if taper_highlights:
        success = success and author_endpoints <= .01
    report = {"protocol_sha256": digest(PROTOCOL), "checkpoint": CHECKPOINT,
              "input_sha256": identities, "author_crop_xyxy": AUTHOR_CROP,
              "source_tests": {k: n[0] for k, n in measurements.items()},
              "controlled_scores": scores, "author_new_endpoints": author_endpoints,
              "taper_highlights": taper_highlights, "eligible": success,
              "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 180:
        raise TimeoutError("Fixed palette comparison exceeded its budget")
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(admitted, f"eligible={success}; {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--taper-highlights", action="store_true")
    run(**vars(parser.parse_args()))
