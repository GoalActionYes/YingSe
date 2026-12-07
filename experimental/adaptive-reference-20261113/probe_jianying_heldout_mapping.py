"""Check held-out native preview regions against color-only and spatial fits."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_jianying_portrait_strength import REGIONS, SIZE, decode, sample
from reference_color_app.media import ffmpeg_path


VIEWPORT = (824, 102, 1370, 467)
SCREENSHOTS = {
    "off": "off-window.jpeg",
    "cyan": "cyan-80-window.jpeg",
    "warm": "warm-80-repeat-window.jpeg",
    "repeat": "warm-80-window.jpeg",
}
MODES = ("affine", "rgb", "rgb-position")


def preview_files(source, evidence, regions):
    native = evidence["local_preview_capture"]
    assets = {}
    for label, filename in SCREENSHOTS.items():
        data = (source / "native-preview-comparison" / filename).read_bytes()
        if sha256(data).hexdigest() != native["local_media_sha256"][filename]:
            raise ValueError(f"Unexpected screenshot: {filename}")
        with Image.open(BytesIO(data)) as im:
            if list(im.size) != native["jianying_window_size_px"]:
                raise ValueError("Unexpected screenshot size.")
            assets[label] = im.convert("RGB")
    border = tuple(native["jianying_viewport_crop_xyxy"])
    if assets["warm"].crop(border).tobytes() != assets["repeat"].crop(border).tobytes():
        raise ValueError("The archived repeat warm grade differs inside the viewport.")
    movie = source / "jianying-bypass.mp4"
    if sha256(movie.read_bytes()).hexdigest() != evidence["jianying"]["bypass_sha256"]:
        raise ValueError("The preview bypass comparator changed.")
    screen = sample((source / "native-preview-comparison" / SCREENSHOTS["off"]).read_bytes(), tuple(assets["off"].size),
                    VIEWPORT, regions=regions)
    disk = sample(decode(ffmpeg_path(), movie), SIZE, regions=regions)
    gaps = {zone: screen[zone]["red_minus_blue"] - disk[zone]["red_minus_blue"] for zone in regions}
    if any(abs(gap) > 2 for gap in gaps.values()):
        raise ValueError(f"The saved bypass preview exceeds the calibration limit: {gaps}")
    return {key: np.asarray(value.crop(VIEWPORT)) for key, value in assets.items() if key != "repeat"}, gaps


def training_masks(shape, regions):
    height, width = shape
    masks = {}
    grid_y, grid_x = np.indices(shape)
    allowed = (grid_y >= 8) & (grid_y < height-8) & (grid_x >= 8) & (grid_x < width-8)
    for name, (left, top, right, bottom) in regions.items():
        x0, x1 = (round(x * width / SIZE[0]) for x in (left, right))
        y0, y1 = (round(y * height / SIZE[1]) for y in (top, bottom))
        mask = np.zeros(shape, dtype=bool)
        mask[y0:y1, x0:x1] = True
        masks[name] = mask
        allowed[max(0, y0-10):y1+10, max(0, x0-10):x1+10] = False
    return allowed & (grid_x % 3 == 0) & (grid_y % 3 == 0), masks


def neighborhoods(features, inside):
    distances, indices = cKDTree(features[inside]).query(features, k=24, workers=2)
    kernel = np.exp(-(distances**2 - distances[:, :1]**2) / (2 * 4.**2))
    return (indices, kernel / kernel.sum(axis=1, keepdims=True)), distances[:, 0]


def design(rgb):
    return np.column_stack((rgb / 255., np.ones(len(rgb))))


def transforms(original, fit):
    height, width = original.shape[:2]
    y, x = np.indices((height, width), dtype=float)
    rgb = original.reshape(-1, 3)
    xy = np.column_stack((x.ravel() * 32 / (width-1), y.ravel() * 32 / (height-1)))
    features = np.concatenate((rgb, xy), axis=1)
    inside = fit.ravel()
    color, nearest = neighborhoods(rgb, inside)
    spatial, _ = neighborhoods(features, inside)
    matrix = design(rgb)
    affine = np.linalg.pinv(matrix[inside])
    return (inside, matrix, affine, color, spatial), nearest.reshape(height, width)


def estimates(delta, prepared):
    fit, design_matrix, inverse, color, spatial = prepared
    values = delta.reshape(-1, 3)[fit]
    results = {"affine": (design_matrix @ (inverse @ values)).reshape(delta.shape)}
    for label, (indices, weights) in zip(MODES[1:], (color, spatial)):
        results[label] = np.einsum("pk,pkc->pc", weights, values[indices]).reshape(delta.shape)
    return results


def controls():
    y, x = np.indices((60, 90))
    original = np.stack((48. + y, 84. + y, 120. + y), axis=-1)
    fit = (x % 3 == 0) & (y % 3 == 0) & ~((x >= 41) & (x <= 49))
    prepared, _ = transforms(original, fit)
    for residual in estimates(np.zeros_like(original), prepared).values():
        np.testing.assert_array_equal(residual, 0.)
    known = original @ np.diag((.11, -.03, -.07)) + [-3., 2., 11.]
    np.testing.assert_allclose(estimates(known, prepared)["affine"], known, atol=1e-9)
    at_location = np.zeros_like(original)
    at_location[..., 0] = (x >= 60) * 20.
    predicted = estimates(at_location, prepared)
    region = (x >= 65) & (x < 86)
    errors = {key: float(np.abs(value[region] - at_location[region]).mean()) for key, value in predicted.items()}
    if errors["rgb"] - errors["rgb-position"] < 1:
        raise AssertionError(f"Coordinates must predict a spatial-only control better: {errors}")
    return errors


def score(predicted, reference, roi, support):
    delta = (predicted.astype(float) - reference)[roi]
    return {"mae": float(np.abs(delta).mean()), "red_minus_blue_error": float((delta[:, 0] - delta[:, 2]).mean()),
            "support": float(support[roi].mean())}


def decision(rows):
    points = [zone for state in rows.values() for zone in state.values()]

    def passes(entry):
        return entry["support"] >= .70 and entry["mae"] <= 3 and abs(entry["red_minus_blue_error"]) <= 2

    if all(passes(point["rgb"]) for point in points):
        return "rgb_sufficient_on_measured_regions"
    if (all(passes(point["rgb-position"]) for point in points) and
            max(point["rgb"]["mae"] for point in points) - max(point["rgb-position"]["mae"] for point in points) >= .5):
        return "coordinates_help_on_measured_regions"
    return "undetermined"


def to_rgb8(values):
    return np.rint(np.clip(values, 0., 255.)).astype(np.uint8)


def run(source, manifest, output, reverse):
    from probe_target_mirror_chroma import panel

    cv2.setNumThreads(1)
    started = monotonic()
    controlled = controls()
    inputs = json.loads(manifest.read_bytes())
    if inputs["jianying"]["build"] != "11.9.3.14954":
        raise ValueError("Expected the original 11.9.3 preview.")
    regions = inputs.get("measurement_regions", REGIONS)
    frames, calibration = preview_files(source, inputs, regions)
    filtered = {key: cv2.blur(value.astype(float), (5, 5)) for key, value in frames.items()}
    original = filtered["off"]
    training, masks = training_masks(original.shape[:2], regions)
    prepared, distance = transforms(original, training)
    supported = distance <= 4
    output.mkdir()
    rows, proof, boxes = {}, {}, {}
    for label, mask in masks.items():
        ys, xs = np.nonzero(mask)
        boxes[label] = [int(xs.min()), int(ys.min()), int(xs.max()+1), int(ys.max()+1)]
        if np.any(training[mask]):
            raise AssertionError("A held-out region cannot train a mapping.")
    for key in sorted(("cyan", "warm"), reverse=reverse):
        reference = filtered[key]
        truth = to_rgb8(reference)
        predictions = estimates(reference-original, prepared)
        viewed = {mode: to_rgb8(original + predictions[mode]) for mode in MODES}
        viewed["captured"] = truth
        for mode, frame in viewed.items():
            Image.fromarray(frame).save(output / f"{key}-{mode}.png")
        rows[key] = {name: {mode: score(estimate, truth, roi, supported) for mode, estimate in viewed.items()
                           if mode in MODES} for name, roi in masks.items()}
        proof[key] = {"captured": truth, **{mode: viewed[mode] for mode in MODES}}
    panel(output / "compare.png", dict(sorted(proof.items())))
    evidence = {"verdict": decision(rows), "boxes": boxes, "rows": rows, "training_samples": int(training.sum()),
                "synthetic_position_error": controlled, "bypass_red_minus_blue": calibration,
                "input_evidence_sha256": sha256(manifest.read_bytes()).hexdigest(),
                "hashes": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.glob("*.png"))}}
    (output / "evidence.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                          encoding="utf-8")
    elapsed = monotonic() - started
    print(evidence["verdict"], f"{elapsed:.2f}s", flush=True)
    if elapsed > 120:
        raise TimeoutError("Held-out comparison exceeded its two minute budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "manifest", "output"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
