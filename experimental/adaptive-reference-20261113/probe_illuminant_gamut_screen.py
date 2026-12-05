"""Screen separately estimated scene white points on ordinary pairs of images."""

from argparse import ArgumentParser
from hashlib import sha1
from importlib import import_module
from pathlib import Path
from time import monotonic
import json
import sys

import cv2
import numpy as np
from scipy.optimize import fmin_bfgs
from scipy.spatial import ConvexHull, QhullError

from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import SOURCE, regions_for
from probe_many_edit_base_reconstruction import evaluate, inputs, pixels
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "illuminant-gamut-screen-protocol.md"
REVISION = "0010bd73c59890b5e3a5f892f77fe1887dbf2b34"
BLOBS = {
    "LICENSE": "92d124a152c3d1a2fc3c77fc644f6be084ad1aec",
    "color_transfer.py": "fe3a66ed82a1894ae2156d54725b89a424a04d0f",
    "compute_spvar.py": "99bdb5f583aa0e8407991bb4310b6db96b723d4f",
    "dilation33.py": "9235c585f6e70853bdd44c61317ee73c9678eb04",
    "fill_border.py": "2e8277411c1bf4e2ff3aee7ee4a33a9aa427c7bb",
    "gDer.py": "f53eeb75a0b4ec7a9efcc5b5d6b837e16dace50c",
    "set_board.py": "14c1f9853b681e53f552ec84e09d5c56ae7c0fb5",
    "weightedGE.py": "00985a2f33f18eafcfdbe6c8e7b080e41fc68529",
}
ONE = np.ones(3)
ARMS = ("reference-white", "target-white")
TARGETS = {"gros": "p3-warm", "mit": "copyroom-0"}


def load_upstream(folder):
    for name, expected in BLOBS.items():
        data = (folder / name).read_bytes()
        identity = sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
        if identity != expected:
            raise ValueError(f"Third-party file changed: {name}")
    sys.path.insert(0, str(folder.resolve()))
    return import_module("color_transfer")


def weighted_white(rgb, helpers):
    current = rgb.copy()
    update = ONE / np.sqrt(3)
    white = update.copy()
    excludes = helpers.dilation33(rgb.max(axis=2) >= 1.)
    for _ in range(10):
        current /= np.sqrt(3) * update
        spatial, *channels = helpers.compute_spvar(current, 2)
        gradient = np.stack(channels, axis=-1)
        magnitude = np.linalg.norm(gradient, axis=-1)
        weights = np.divide(spatial, magnitude, out=np.zeros_like(magnitude), where=magnitude > np.finfo(float).eps)
        mask = helpers.set_board(np.logical_not(excludes).astype(float), 3, 0)
        edge_weights = np.minimum(weights, 1.) ** 10
        power = ((gradient * edge_weights[..., None]) ** 5 * mask[..., None]).sum(axis=(0, 1))
        update = power ** .2
        if np.min(update) <= np.finfo(float).eps or not np.isfinite(update).all():
            return None
        update /= np.linalg.norm(update)
        white *= update
        white /= np.linalg.norm(white)
        angle = np.arccos(np.clip(np.dot(update, ONE) / np.sqrt(3), -1., 1.))
        if np.degrees(angle) < .05:
            break
    return white * np.sqrt(3)


def profile(image, helpers, upstream):
    height, width = image.shape[:2]
    factor = min(1., 192 / max(height, width))
    size = (round(width * factor), round(height * factor))
    preview = cv2.resize(image.astype(np.float64) / 255., size, interpolation=cv2.INTER_AREA)
    if np.ptp(preview, axis=(0, 1)).min() == 0 or np.all(preview[..., 0] == preview[..., 1]) and np.all(preview[..., 1] == preview[..., 2]):
        return None
    white = weighted_white(preview, helpers)
    if white is None:
        return None
    normalized = preview.reshape(-1, 3, order="F") / white
    return white, upstream.rotate_to_Zaxis(normalized.T, ONE).T, size


def transformed(anchor, donor, source, upstream):
    target_white, target_axis, target_size = anchor
    reference_white, reference_axis, _ = donor
    target_width, target_height = target_size
    target_axis = target_axis.copy()
    source_l = target_axis[:, 2].copy()
    target_axis[:, 2] = upstream.normalizeIntensity(source_l, reference_axis[:, 2], target_height, target_width)
    target_center = target_axis.mean(axis=0)
    reference_center = reference_axis.mean(axis=0)
    target_points = target_axis - target_center
    reference_points = reference_axis - reference_center
    target_hull = ConvexHull(target_points)
    reference_hull = ConvexHull(reference_points)
    upstream.pi = target_points[target_hull.vertices]
    upstream.pt = reference_points[reference_hull.vertices]
    upstream.Vt = reference_hull.volume
    initial = np.array([0., 1., 1.])
    fitted, error, _, _, _, _, status = fmin_bfgs(upstream.myfunoptimal, initial, maxiter=50, full_output=True, disp=False)
    if not np.isfinite(error) or error > upstream.myfunoptimal(initial) + 1e-10:
        fitted = initial
    theta, sx, sy = fitted
    c, s = np.cos(theta), np.sin(theta)
    matrix = np.array([[sx * c, -sx * s, 0.], [sy * s, sy * c, 0.], [0., 0., 1.]])
    luma_delta = (target_axis[:, 2] - source_l).reshape((target_height, target_width), order="F")
    height, width = source.shape[:2]
    full = upstream.rotate_to_Zaxis((source.astype(np.float64).reshape(-1, 3) / 255. / target_white).T, ONE)
    full[2] += cv2.resize(luma_delta, (width, height), interpolation=cv2.INTER_LINEAR).reshape(-1)
    recolored = matrix @ (full - target_center[:, None])
    recolored += np.array([reference_center[0], reference_center[1], target_center[2]])[:, None]
    neutral = upstream.rotate_back_from_Zaxis(recolored, ONE).T.reshape(source.shape)
    if not np.isfinite(neutral).all():
        raise ValueError("Nonfinite gamut output")
    return neutral, target_white, reference_white, {"fit": fitted.tolist(), "optimizer_status": int(status)}


def predict(target, reference, anchor, donor, upstream):
    if np.array_equal(target, reference):
        return dict.fromkeys(ARMS, target.copy()), {"route": "same"}
    if anchor is None or donor is None:
        return dict.fromkeys(ARMS, target.copy()), {"route": "no-gamut"}
    try:
        rgb, content_white, style_white, check = transformed(anchor, donor, target, upstream)
    except QhullError:
        return dict.fromkeys(ARMS, target.copy()), {"route": "degenerate-hull"}
    images = {}
    for label, white in zip(ARMS, (style_white, content_white)):
        grade = np.rint(np.clip(rgb * white, 0., 1.) * 255).astype(np.uint8)
        images[label] = finish_spatial(target, grade, STRENGTH)
    return images, {"route": "gamut", **check, "target_white": content_white.tolist(), "reference_white": style_white.tolist()}


def equalizer(base, out, run_pair, reverse):
    source = base / "darktable-info-equalizer-20261205-recovered"
    existing = checked_json(source / "results.json", SOURCE)
    def frame(name):
        return checked_rgb(source / "native" / f"{name}.png", existing["native"][name]["sha256"])
    keys = sorted(existing["scores"], reverse=reverse)
    records, predictions = {}, {}
    for key in keys:
        target, reference = key.split("-from-")
        original = frame(f"{target}-off")
        predictions[key] = {}
        records[key] = {"routes": {}, "exports": {}}
        for state in ("off", "on"):
            grades, checks = run_pair(original, frame(f"{reference}-{state}"))
            records[key]["routes"][state] = checks
            records[key]["exports"][state] = {label: save(out / f"{key}-{state}-{label}.png", image)
                                             for label, image in grades.items()}
            predictions[key][state] = grades
    boards = {}
    for key in keys:
        target = key.split("-from-")[0]
        original = frame(f"{target}-off")
        expected = checked_rgb(source / "comparisons" / key / "expected.png", existing["scores"][key]["expected"])
        mask = regions_for(target, original, expected)
        records[key]["scores"] = {name: output_metrics(original, expected,
            {state: predictions[key][state][name] for state in ("off", "on")}, mask) for name in ARMS}
        boards[key] = {"original": original, **predictions[key]["on"], "native": expected}
    return records, panel(out / "equalizer-compare.png", dict(sorted(boards.items())))


def capture(base, out, family, run_pair, reverse):
    pictures, cohort, bounds, prior, previous = inputs(base, family, reverse)
    target = TARGETS[family]
    case = cohort[target]
    original = pixels(case.target)
    names = sorted(case.references, reverse=reverse)
    exported, routes = {}, {}
    for name in names:
        variants, routes[name] = run_pair(original, pixels(case.references[name]))
        exported[name] = {arm: {"sha256": save(out / f"{target}-from-{name}-{arm}.png", frame)}
                          for arm, frame in variants.items()}
    scores, _ = evaluate(pictures, {target: case}, bounds, prior, previous, {target: exported}, {}, out)
    return {"sources": {name: case.references[name].sha256 for name in names}, "target": case.target.sha256,
            "scores": scores[target], "paths": exported, "routes": routes}


def run(base, upstream_dir, out, reverse):
    start = monotonic()
    upstream = load_upstream(upstream_dir)
    helpers = import_module("weightedGE")
    out.mkdir()
    cache = {}
    def run_pair(target, reference):
        related = []
        for image in (target, reference):
            key = (image.shape, sha1(image.tobytes()).hexdigest())
            if key not in cache:
                cache[key] = profile(image, helpers, upstream)
            related.append(cache[key])
        return predict(target, reference, *related, upstream)
    gray = np.broadcast_to(np.arange(32, 96, dtype=np.uint8).reshape(1, 64, 1), (64, 64, 3)).copy()
    for image in (gray, np.flip(gray, axis=1).copy()):
        still, route = run_pair(gray, image)
        for frame in still.values():
            np.testing.assert_array_equal(frame, gray)
    check = np.array([[.25], [.4], [.6]])
    np.testing.assert_allclose(upstream.rotate_back_from_Zaxis(upstream.rotate_to_Zaxis(check, ONE), ONE), check)
    records, board = equalizer(base, out, run_pair, reverse)
    lighting = {}
    for family in sorted(TARGETS, reverse=reverse):
        lighting[family] = capture(base, out, family, run_pair, reverse)
        print(family, lighting[family]["scores"]["complete"], flush=True)
    if monotonic() - start > 180:
        raise TimeoutError("Development budget exhausted")
    print({key: {arm: score["joint"] for arm, score in row["scores"].items()} for key, row in records.items()}, flush=True)
    result = {"equalizer": records, "lighting": lighting, "equalizer_board": board,
              "protocol": digest(PROTOCOL), "probe": digest(Path(__file__)), "revision": REVISION,
              "source_blobs": BLOBS, "controls": True}
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Trial {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("upstream_dir", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
