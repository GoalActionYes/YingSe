"""Render a measured face/print scene under D65 and A and compare reference output."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

import colour
import numpy as np
from PIL import Image

from probe_display_p3_video import CASES, REGIONS
from probe_known_base_removal import reveal
from probe_reference_toned_monochrome import CHECKPOINT, SOURCES, digest, panel, read, save
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("cave-face-print-matched-light-protocol.md")
FILES = {
    "photo_and_face_ms.zip": "59796358b3057e31649ff3ebc14b2965010eceff694140ce079076573e3e5479",
    "photo_and_face.png": "d0c18548473a0037dd46340f2ba1ff58377e7f822dbf6b88fd2f4b6336ddae7e",
}
BOXES = {
    "face_left": (363, 316, 383, 343),
    "face_right": (451, 315, 471, 339),
    "print_left": (51, 347, 71, 368),
    "print_right": (127, 342, 147, 361),
    "gray_white": (231, 376, 251, 392),
    "gray_light": (230, 333, 250, 354),
}
XYZ_RGB = np.array(((3.2406, -1.5372, -.4986), (-.9689, 1.8758, .0415), (.0557, -.2040, 1.0570)))
SCALE = .5
STRENGTH = .8


def region(pixels, rect):
    left, top, right, bottom = rect
    return pixels[top:bottom, left:right]


def reflectance(source):
    for name, expected in FILES.items():
        if digest(source / name) != expected:
            raise ValueError(f"Changed CAVE source file: {name}")
    planes = []
    with ZipFile(source / "photo_and_face_ms.zip") as z:
        for band in range(1, 32):
            member = f"photo_and_face_ms/photo_and_face_ms_{band:02d}.png"
            with Image.open(BytesIO(z.read(member))) as image:
                plane = np.array(image)
                if plane.shape != (512, 512) or plane.dtype != np.uint16:
                    raise ValueError(f"Unexpected CAVE band shape or depth: {member}")
                planes.append(plane)
    return np.stack(planes, axis=-1).astype(np.float64) / 65535.


def sources(cube, warm_fraction):
    shape = colour.SpectralShape(400, 700, 10)
    cmf = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy().align(shape).values
    result = {}
    for name in ("D65", "A"):
        spectrum = colour.SDS_ILLUMINANTS[name].copy().align(shape).values
        weight = spectrum[:, None] * cmf
        observer = weight / weight[:, 1].sum()
        result[name] = cube @ observer @ XYZ_RGB.T * SCALE
    if warm_fraction < 1.:
        result["A"] = (1. - warm_fraction) * result["D65"] + warm_fraction * result["A"]
    skin = {name: np.concatenate([region(data, BOXES[key]).reshape(-1, 3)
                                  for key in ("face_left", "face_right")]).mean(axis=0)
            for name, data in result.items()}
    if min(skin["D65"]) <= 0:
        raise ValueError("Unusable linear RGB skin anchor")
    gain = skin["A"] / skin["D65"]
    return result, gain


def from_linear(rgb):
    signal = np.clip(rgb, 0, 1)
    s = np.where(signal <= .0031308, signal * 12.92, 1.055 * signal**(1 / 2.4) - .055)
    return np.rint(s * 255).astype(np.uint8)


def to_linear(rgb):
    signal = rgb.astype(float) / 255
    return np.where(signal <= .04045, signal / 12.92, ((signal + .055) / 1.055)**2.4)


def check_reference(a, digital):
    rows = {}
    for name, box in BOXES.items():
        difference = region(a.astype(float) - digital, box)
        mean = difference.mean(axis=(0, 1))
        rows[name] = {"mean_rgb_delta": mean.tolist(),
                      "mean_color_error": float(np.abs(mean).mean()),
                      "pixel_mae": float(np.abs(difference).mean())}
    accepted = (all(rows[key]["mean_color_error"] <= 3 for key in ("face_left", "face_right"))
                and any(rows[key]["mean_color_error"] >= 3 for key in ("print_left", "print_right", "gray_white", "gray_light")))
    return rows, accepted


def score(target, frames, ideal, corners):
    height, width = target.shape[:2]
    boxes = {"whole": (0, 0, width, height), **dict(zip(REGIONS, corners, strict=True))}
    metrics = {}
    for zone, rect in boxes.items():
        pixels = region(target, rect).astype(float)
        expectation = region(ideal, rect).astype(float) - pixels
        off = region(frames["D65"], rect).astype(float) - pixels
        relit = region(frames["A"], rect).astype(float) - pixels
        warm = region(frames["digital"], rect).astype(float) - pixels
        switch = warm - off
        projection = float(np.vdot(switch, expectation) / np.vdot(expectation, expectation)) if np.abs(expectation).mean() >= 3 else None
        rows = {"neutral_mae": float(np.abs(off).mean()), "relit_mae": float(np.abs(relit).mean()),
                "digital_mae": float(np.abs(warm - expectation).mean()),
                "reference_switch_projection": projection}
        rows["passes"] = (max(rows[field] for field in ("neutral_mae", "relit_mae", "digital_mae")) <= 3
                          and (projection is None or .75 <= projection <= 1.25))
        metrics[zone] = rows
    endpoints = max(reveal(target, frame) for frame in frames.values())
    return {"zones": metrics, "new_endpoints": endpoints,
            "passes": endpoints <= .01 and all(row["passes"] for row in metrics.values())}


def run(base, source, out, reverse, quarter_warm_light):
    begun = monotonic()
    measured = reflectance(source)
    warm_fraction = .25 if quarter_warm_light else 1.
    linear, gain = sources(measured, warm_fraction)
    guides = {key: from_linear(rgb) for key, rgb in linear.items()}
    guides["digital"] = from_linear(linear["D65"] * gain)
    spectral_metrics, registered = check_reference(guides["A"], guides["digital"])
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Checkpoint changed")
    out.mkdir()
    for state, image in guides.items():
        save(out / f"reference-{state}.png", image)
    results, boards = {}, {"single scene": {"D65": guides["D65"], "A relit": guides["A"], "D65 digital": guides["digital"]}}
    for name in sorted(CASES, reverse=reverse):
        path, identity = SOURCES[name]
        target = read(base / path, identity)
        ideal = finish_spatial(target, from_linear(to_linear(target) * gain), STRENGTH)
        frames = {}
        for mode in sorted(guides, reverse=reverse):
            # Ordinary reference/target inputs only.
            frames[mode] = finish_spatial(target, engine.prepare(target, guides[mode]).apply(target), STRENGTH)
        boards[name] = {"original": target, "D65": frames["D65"], "A relit": frames["A"],
                        "digital": frames["digital"], "digital desired": ideal}
        for label, pixels in boards[name].items():
            save(out / f"{name}-{label.replace(' ', '-')}.png", pixels)
        results[name] = score(target, frames, ideal, CASES[name][2])
        np.testing.assert_array_equal(finish_spatial(target, frames["digital"], 0.), target)
    panel(out / "comparison.png", {key: boards[key] for key in ("single scene", "portrait", "gros")})
    protocol = PROTOCOL.with_name("cave-face-print-quarter-light-protocol.md") if quarter_warm_light else PROTOCOL
    report = {"protocol_sha256": digest(protocol), "published_assets": FILES, "scale": SCALE,
              "linear_rgb_gain": gain.tolist(), "source_boxes": BOXES, "source_metrics": spectral_metrics,
              "qualifies_as_development_reference": registered, "strength": STRENGTH, "checkpoint": CHECKPOINT,
              "target_inputs": {name: SOURCES[name] for name in CASES}, "target_scores": results,
              "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    if quarter_warm_light:
        report["warm_fraction"] = warm_fraction
    seconds = monotonic() - begun
    if seconds > 120:
        raise TimeoutError("CAVE matched-light probe exceeded its budget")
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print("Source qualifies", registered, "targets", {key: row["passes"] for key, row in results.items()},
          f"after {seconds:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--quarter-warm-light", action="store_true")
    run(**vars(parser.parse_args()))
