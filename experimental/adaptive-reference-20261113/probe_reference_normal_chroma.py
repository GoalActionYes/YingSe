"""Check if normal-dependent chroma on a single photo indicates capture lighting."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw

from probe_intrinsic_prior import digest, to_linear
from probe_intrinsic_warm_edit_separation import ENCODINGS, GROUPS, STATES, calibrate, read_reference


GEOMETRY_RUN = "phasr-capture-edit-20261205-ready-a"
GEOMETRY_SHA = "c47015e20fd7111044d4f514f397b5d9399f37fe79d8ede6a198ccaf29b3cfb3"
MATERIAL_RUN = "intrinsic-warm-edit-separation-a"
MATERIAL_SHA = "eeda86772496efa112512de22b06e9d0f8087651e98ee04bc7861bac4f7edd02"
SOURCE = "shared-warm-look-shading-bend-a"
SOURCE_SHA = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
PROTOCOL = Path(__file__).with_name("reference-normal-chroma-protocol.md")
METHODS = ("raw", "normal")
MIN_RESIDUAL = .02
BUDGET = 60
LUMA = np.array((.2126, .7152, .0722))


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Changed archive: {path}")


def checked_report(path, expected):
    verify(path, expected)
    return json.loads(path.read_bytes())


def fit_and_predict(x, y, train):
    fit = x[train]
    center, scale = fit.mean(axis=0), fit.std(axis=0)
    scale = np.maximum(scale, 1e-6)
    u = (fit - center) / scale
    label = y[train]
    average = label.mean()
    ridge = .01 * len(u) * np.eye(u.shape[1])
    coefficients = np.linalg.solve(u.T @ u + ridge, u.T @ (label - average))
    return (x[~train] - center) / scale @ coefficients + average


def two_folds(material, normals, color, checkerboard):
    with_normals = np.column_stack((material, normals))
    residuals = []
    for features in (material, with_normals):
        predicted = np.empty_like(color)
        for train in (checkerboard, ~checkerboard):
            predicted[~train] = fit_and_predict(features, color, train)
        residuals.append(color - predicted)
    return tuple(residuals)


def describe(rgb, albedo, normal):
    linear = to_linear(rgb.astype(np.float64) / 255.)
    unsaturated = np.all((rgb >= 16) & (rgb <= 239), axis=-1)
    valid = unsaturated & (albedo > .0001).all(axis=-1)
    rgb_pixels, usable_pixels = int(unsaturated.sum()), int(valid.sum())
    color = np.log(np.clip(linear[..., 0], 1e-10, None)) - np.log(np.clip(linear[..., 2], 1e-10, None))
    score = {"raw": float(np.median(color[unsaturated])) if rgb_pixels >= 256 else None, "normal": None}
    row, col = np.indices(valid.shape)
    checkerboard = (row[valid] // 16 + col[valid] // 16) % 2 == 0
    folds = [int(checkerboard.sum()), int((~checkerboard).sum())]
    result = {"scores": score, "rgb_pixels": rgb_pixels, "valid_pixels": usable_pixels, "fold_pixels": folds}
    if usable_pixels < rgb_pixels / 2 or min(folds) < 512:
        return {**result, "missing": "spatial_support"}, None

    surface = np.log(albedo[valid].astype(np.float64))
    features = np.column_stack((np.log(linear[valid] @ LUMA),
                                surface[:, 0] - surface[:, 1], surface[:, 2] - surface[:, 1]))
    residuals = two_folds(features, normal[valid], color[valid], checkerboard)
    base_mae, normal_mae = (float(np.abs(error).mean()) for error in residuals)
    result.update({"base_mae": base_mae, "normal_mae": normal_mae})
    if base_mae >= MIN_RESIDUAL:
        score["normal"] = (normal_mae - base_mae) / base_mae
    else:
        result["missing"] = "base_error_below_floor"
    images = []
    for error in residuals:
        image = np.zeros(valid.shape, dtype=np.uint8)
        image[valid] = np.rint(np.clip(np.abs(error) / .25, 0, 1) * 255).astype(np.uint8)
        images.append(np.repeat(image[..., None], 3, axis=-1))
    return result, images


def classify(records):
    comparison = {}
    for method in METHODS:
        directions = {}
        for held, other in zip(GROUPS, GROUPS[::-1], strict=True):
            setup = calibrate(records[other]["png"], method)
            threshold = setup["threshold"]
            evaluation = {}
            for encoding in ENCODINGS:
                rows = {}
                for state in STATES:
                    score = records[held][encoding][state]["scores"][method]
                    predicted = score >= threshold if score is not None and threshold is not None else None
                    wanted = state.endswith("-on")
                    rows[state] = {"predicted_edit": predicted, "expected_edit": wanted, "correct": predicted == wanted}
                evaluation[encoding] = rows
            directions[held] = {**setup, "evaluation": evaluation}
        votes = [row for case in directions.values() for states in case["evaluation"].values() for row in states.values()]
        comparison[method] = {"directions": directions, "tested": len(votes),
                              "correct": sum(row["correct"] for row in votes),
                              "classified": sum(row["predicted_edit"] is not None for row in votes)}
    return comparison


def controls():
    rng = np.random.default_rng(205)
    material = rng.normal(size=(4096, 3))
    normals = rng.uniform(-1, 1, size=(4096, 3))
    response = material @ np.array((.15, -.1, .05)) + normals @ np.array((.5, -.6, .3))
    fold = np.arange(len(response)) % 2 == 0
    before = two_folds(material, normals, response, fold)
    after = two_folds(material, normals, response + .18, fold)
    np.testing.assert_allclose(before, after, rtol=0., atol=1e-12)
    loss_before, loss_after = (float(np.abs(error).mean()) for error in before)
    if loss_after >= .1 * loss_before:
        raise ValueError("Did not recover synthetic normal-dependent chroma")
    return {"shift_invariance": True, "synthetic_mae_before": loss_before, "synthetic_mae_after": loss_after}


def make_panel(path, rows):
    cell_w, cell_h = 260, 280
    board = Image.new("RGB", (3 * cell_w, len(STATES) * cell_h), "#222730")
    pen = ImageDraw.Draw(board)
    for row, state in enumerate(STATES):
        rgb, layers = rows[state]
        if layers is None:
            layers = [np.zeros_like(rgb), np.zeros_like(rgb)]
        for col, (label, image) in enumerate(zip(("Reference", "Base residual", "With normals residual"),
                                                (rgb, *layers), strict=True)):
            x, y = col * cell_w, row * cell_h
            pen.text((x + 6, y + 4), f"{state} / {label}", fill="white")
            h, w = image.shape[:2]
            board.paste(Image.fromarray(image), (x + (cell_w - w) // 2, y + 18 + (256 - h) // 2))
    board.save(path)
    return digest(path)


def run(base, output, reverse):
    start = monotonic()
    check = controls()
    geo, mat, src = (base / item for item in (GEOMETRY_RUN, MATERIAL_RUN, SOURCE))
    geo_rows = checked_report(geo / "results.json", GEOMETRY_SHA)["outputs"]
    mat_rows = checked_report(mat / "report.json", MATERIAL_SHA)["records"]
    input_rows = checked_report(src / "inputs.json", SOURCE_SHA)
    output.mkdir()
    records = {family: {encoding: {} for encoding in ENCODINGS} for family in GROUPS}
    panels = {family: {} for family in GROUPS}
    items = [(family, encoding, state) for family in GROUPS for encoding in ENCODINGS for state in STATES]
    for family, encoding, state in (reversed(items) if reverse else items):
        rgb, source_id = read_reference(src, input_rows, family, encoding, state)
        g, m = geo_rows[family][encoding][state], mat_rows[family][encoding][state]
        if source_id != g["input_sha256"] or source_id != m["input_sha256"]:
            raise ValueError(f"Different source image for {family}/{encoding}/{state}")
        normal_path = geo / family / encoding / state / "normal.npy"
        albedo_path = mat / family / f"{encoding}-{state}.npz"
        verify(normal_path, g["sha256"]["normal.npy"])
        verify(albedo_path, m["array_sha256"])
        normal = np.load(normal_path, allow_pickle=False).transpose(1, 2, 0)
        with np.load(albedo_path, allow_pickle=False) as layers:
            np.testing.assert_array_equal(layers["image"], rgb)
            albedo = layers["prediction"][0]
        if normal.shape != rgb.shape or normal.dtype != np.uint8 or albedo.shape != rgb.shape:
            raise ValueError("Unexpected normal or surface array dimensions")
        if not np.isfinite(albedo).all():
            raise ValueError("Invalid albedo values")
        result, residuals = describe(rgb, albedo, normal.astype(float) / 127.5 - 1.)
        records[family][encoding][state] = {**result, "input_sha256": source_id}
        if encoding == "png":
            panels[family][state] = rgb, residuals
        if monotonic() - start > BUDGET:
            raise TimeoutError("Normal-chroma CPU budget exceeded")

    verdict = classify(records)
    report = {"protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "geometry_sha256": GEOMETRY_SHA, "material_sha256": MATERIAL_SHA, "inputs_sha256": SOURCE_SHA,
              "controls": check, "records": records, "classification": verdict,
              "passed": verdict["normal"]["correct"] == 16 and verdict["raw"]["correct"] < 16,
              "panels": {family: make_panel(output / f"{family}-residuals.png", panels[family]) for family in GROUPS}}
    (output / "results.json").write_bytes((json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    print(f"{monotonic()-start:.2f}s", {key: (value["correct"], value["classified"]) for key, value in verdict.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
