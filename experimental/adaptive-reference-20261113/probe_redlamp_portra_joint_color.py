"""Leave-source-out diagnostics for identifying an authored colour look."""

from argparse import ArgumentParser
from collections import Counter
from io import BytesIO
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from probe_ambient6k_portrait_transfer import landmarks
from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_photonica_gallery import actual, grade, json_to
from probe_redlamp_portra_gallery import SCENES
from probe_redlamp_portra_scene_log import load_table, replay
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, research13
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("redlamp-portra-joint-color-protocol.md")
TRAIN_SHA = "d77f64acc54aaca27852ea61fdf1d61a1c388dba049dcbc364ea39042eebc6e5"
GALLERY_SHA = "e511e35932c23ae0cb746999c0518c0c94b9147f4af7f89772e58a3e3cc04486"
EXPORT_SHA = "163499dadca97854ad651f07ca09d20010e28c8594e0eda846f2ed630fcb8726"
GOLD_SHA = "cad3a35d3e0aa4fec743ab4330627c07a021b84e8eab4899af7927b0ce5f8b73"
LABELS = ("default", "portra", "other")
MODES = ("marginal", "joint")
VIEWS = ("native", "jpeg85")
FAMILIES = ("ambient", "gros", "mit", "uw")
BINS = [-4., -1., 1., 4.]


def jpeg85(photo):
    buffer = BytesIO()
    Image.fromarray(photo).save(buffer, format="JPEG", quality=85, subsampling=2)
    return buffer.getvalue()


def descriptors(photo):
    working = Image.fromarray(photo).resize((256, 256), resample=Image.Resampling.BILINEAR)
    matrix = np.asarray(working).astype(float)
    marginal = [np.quantile(matrix / 255, (.1, .5, .9), axis=(0, 1)).ravel()]
    joints = []
    for step in (1, 4):
        across = matrix[:, step:-step] - (matrix[:, 2 * step:] + matrix[:, :-2 * step]) / 2
        down = matrix[step:-step] - (matrix[2 * step:] + matrix[:-2 * step]) / 2
        indexed = np.digitize(np.concatenate((across.reshape(-1, 3), down.reshape(-1, 3))), BINS)
        marginal.extend(np.bincount(indexed[:, c], minlength=5) / len(indexed) for c in range(3))
        joints.extend(np.bincount(5 * indexed[:, i] + indexed[:, j], minlength=25) / len(indexed)
                      for i, j in ((0, 1), (0, 2), (1, 2)))
    return {"marginal": np.concatenate(marginal), "joint": np.concatenate([*marginal, *joints])}


def pin_training(root, table):
    entries = checked_json(root / "inputs.json", TRAIN_SHA)["references"]
    prepared, lineage = [], {}
    for group, row in sorted(entries.items()):
        for light in ("base", "captured"):
            states = row["states"]["png"]
            pair = {}
            key = f"{group}/{light}"
            lineage[key] = {}
            for state in ("off", "on"):
                info = states[f"{light}-{state}"]
                pair[state] = checked_rgb(root / info["file"], info["sha256"])
                lineage[key][state] = info["sha256"]
            recipes = {"default": pair["off"], "other": pair["on"],
                       "portra": replay(pair["off"], table, "inverse_scene_log")}
            for label in LABELS:
                photo = recipes[label]
                with Image.open(BytesIO(jpeg85(photo))) as encoded:
                    decoded = np.array(encoded)
                for view, frame in zip(VIEWS, (photo, decoded), strict=True):
                    prepared.append({"sample": f"{key}/{view}", "family": row["family"], "label": label,
                                     "features": descriptors(frame)})
    return prepared, lineage


def fit(rows, mode, held):
    available = [row for row in rows if row["family"] != held]
    family_counts = Counter(row["family"] for row in available)
    w = np.array([1. / family_counts[row["family"]] for row in available])
    x = np.stack([row["features"][mode] for row in available])
    y = np.array([[float(label == row["label"]) for label in LABELS] for row in available])
    mean = np.average(x, weights=w, axis=0)
    scale = np.maximum(np.sqrt(np.average((x - mean)**2, weights=w, axis=0)), .02)
    design = np.c_[np.ones(len(x)), (x - mean) / scale]
    penalty = np.diag(np.r_[0., np.full(x.shape[1], .5)])
    estimator = np.linalg.solve(design.T @ (w[:, None] * design) + penalty,
                                design.T @ (w[:, None] * y))
    return {"mean": mean.tolist(), "scale": scale.tolist(), "coefficients": estimator.tolist(),
            "families": sorted(family_counts), "views": len(x)}


def classify(features, model):
    standardized = (features - model["mean"]) / model["scale"]
    scores = np.r_[1., standardized] @ np.asarray(model["coefficients"])
    order = np.argsort(-scores, kind="stable")
    confidence = float(scores[order[0]] - scores[order[1]])
    return {"decision": LABELS[order[0]] if confidence >= .15 else None,
            "score": dict(zip(LABELS, scores.tolist(), strict=True)), "margin": confidence}


def prepare_gallery(gallery, alternate, out):
    if alternate.stat().st_size != 324_096 or digest(alternate) != GOLD_SHA:
        raise ValueError("The published Gold sheet identity changed")
    metadata = checked_json(gallery / "results.json", GALLERY_SHA)
    with Image.open(alternate) as image:
        if image.size != (1272, 566) or image.mode != "RGB" or image.info.get("icc_profile"):
            raise ValueError("Unexpected Gold sheet dimensions or profile")
        grid = np.asarray(image)
    frozen, pictures, admission = {}, {}, {}
    root = out / "references"
    root.mkdir()
    for scene, x in zip(SCENES, (6, 432, 858), strict=True):
        images = {}
        for label, stage in (("default", "off"), ("portra", "on")):
            images[label] = checked_rgb(gallery / "inputs" / f"{scene}-{stage}.png", metadata["prepared"][scene][stage])
        gold_baseline = grid[6:274, x:x + 408]
        images["other"] = grid[292:560, x:x + 408].copy()
        base_geometry = geometry({"off": images["default"], "on": gold_baseline})
        gold_geometry = geometry({"off": gold_baseline, "on": images["other"]})
        keypoints = landmarks(gold_baseline, images["other"])
        admission[scene] = {"between_sheets": base_geometry, "gold_geometry": gold_geometry, "gold_keypoints": keypoints}
        if not (base_geometry["passed"] and gold_geometry["passed"] and keypoints["passed"]):
            raise ValueError(f"Gold layout did not pass unchanged admission: {scene}")
        frozen[scene], pictures[scene] = {}, {}
        for view in VIEWS:
            frozen[scene][view], pictures[scene][view] = {}, {}
            for label, frame in images.items():
                path = root / f"{scene}-{view}-{label}.{'png' if view == 'native' else 'jpg'}"
                if view == "native":
                    save(path, frame)
                else:
                    path.write_bytes(jpeg85(frame))
                sha = digest(path)
                frozen[scene][view][label] = checked_rgb(path, sha)
                pictures[scene][view][label] = Picture(path, sha)
    return frozen, pictures, admission


def render(target, reference, decision, styled, fallback):
    if np.array_equal(target, reference) or decision == "default":
        return target
    return styled if decision == "portra" else fallback


def compare_outputs(out, gallery, sources, photos, decisions, table, reverse):
    baselines = checked_json(gallery / "exports.json", EXPORT_SHA)["13"]
    directions = sorted(baselines["outputs"], reverse=reverse)
    found = {}
    for name in directions:
        target, donor = name.split("-from-")
        refs = photos[donor]["jpeg85"]
        found[name] = Case(photos[target]["native"]["default"], {"off": refs["default"], "on": refs["portra"]}, {})
    jpeg_root = out / "jpeg85-baseline"
    jpeg_root.mkdir()
    with serving(research13(jpeg_root)) as server:
        jpeg_baselines = export_cases(server, jpeg_root, found)
    json_to(out / "jpeg85-exports.json", jpeg_baselines)
    versions = {"native": (gallery / "13", baselines), "jpeg85": (jpeg_root, jpeg_baselines)}
    compiled, images, boards = {}, {}, {}
    for name in directions:
        target, donor = name.split("-from-")
        original = sources[target]["native"]["default"]
        styled = finish_spatial(original, replay(original, table, "inverse_scene_log"), STRENGTH)
        place = out / name
        place.mkdir()
        compiled[name], images[name] = {}, {}
        for view in VIEWS:
            root, baseline = versions[view]
            actual_output = actual(root, name, original, baseline)
            expected_shas = {key: photos[donor][view][label].sha256
                             for key, label in (("off", "default"), ("on", "portra"))}
            if view == "jpeg85" and expected_shas != {key: row["reference"] for key, row in
                                                      baseline["outputs"][name].items()}:
                raise ValueError("Recompressed reference identity mismatch")
            images[name][view] = {}
            for mode in MODES:
                rendered = {}
                for role, label in (("off", "default"), ("on", "portra")):
                    guess = decisions[donor][view][label][mode]["decision"]
                    frame = render(original, sources[donor][view][label], guess, styled, actual_output[role])
                    rendered[role] = save(place / f"{view}-{mode}-{role}.png", frame)
                images[name][view][mode] = rendered
            for mode in MODES:
                state = classify(descriptors(original)[mode], decisions["trained"][mode])["decision"]
                np.testing.assert_array_equal(render(original, original, state, styled, actual_output["on"]), original)
            compiled[name][view] = actual_output
    json_to(out / "render_receipts.json", images)

    results = {}
    for name, modes_by_view in sorted(images.items()):
        target, donor = name.split("-from-")
        original = sources[target]["native"]["default"]
        truth = finish_spatial(original, sources[target]["native"]["portra"], STRENGTH)
        mask = areas(original, target)
        results[name] = {}
        for view, render_modes in modes_by_view.items():
            previous = compiled[name][view]
            outputs = {mode: {role: checked_rgb(out / name / f"{view}-{mode}-{role}.png", sha)
                              for role, sha in states.items()} for mode, states in render_modes.items()}
            arms = {"13": previous, "13 half": {role: finish_spatial(original, current, .5)
                                               for role, current in previous.items()}, **outputs}
            results[name][view] = {mode: grade(original, truth, states["off"], states["on"], mask)
                                   for mode, states in arms.items()}
            boards[f"{name}/{view}"] = {"reference": sources[donor][view]["portra"], "13": previous["on"],
                                        **{key: rows["on"] for key, rows in outputs.items()}, "author": truth}
    return results, panel(out / "compare.png", boards)


def run(base, out, reverse):
    started = monotonic()
    cv2.setNumThreads(2)
    torch.set_num_threads(2)
    table = load_table(base / "redlamp-portra-scene-log-source-20261204" / "stock-portra-400-v2.json")
    training, hashes = pin_training(base / "warm-codec-training-input", table)
    fits = {mode: {family: fit(training, mode, family) for family in (*FAMILIES, "none")} for mode in MODES}
    leave = {mode: {} for mode in MODES}
    for mode in MODES:
        for row in training:
            result = classify(row["features"][mode], fits[mode][row["family"]])
            case = f"{row['sample']}/{row['label']}"
            leave[mode][case] = result["decision"]
    out.mkdir()
    gallery = base / "redlamp-portra-gallery-author-a"
    sources, photos, admission = prepare_gallery(gallery, base / "redlamp-portra-source-20261204" / "look-gold-200.jpg", out)
    decisions = {"trained": {mode: fits[mode]["none"] for mode in MODES}}
    for scene, views in sources.items():
        decisions[scene] = {}
        for view, data in views.items():
            decisions[scene][view] = {}
            for label, frame in data.items():
                desc = descriptors(frame)
                decisions[scene][view][label] = {mode: classify(desc[mode], fits[mode]["none"]) for mode in MODES}
    json_to(out / "predictions.json", decisions)
    scores, board = compare_outputs(out, gallery, sources, photos, decisions, table, reverse)
    counts, grades = {}, {}
    for mode in MODES:
        counts[mode] = {label: sum(decisions[scene][view][label][mode]["decision"] == label
                                   for scene in SCENES for view in VIEWS) for label in LABELS}
        counts[mode]["gold_as_portra"] = sum(decisions[scene][view]["other"][mode]["decision"] == "portra"
                                            for scene in SCENES for view in VIEWS)
        grades[mode] = {view: sum(rows[view][mode]["passed"] for rows in scores.values()) for view in VIEWS}
    forward = (all(counts["joint"][label] >= max(5, counts["marginal"][label]) for label in LABELS)
               and counts["joint"]["gold_as_portra"] == 0 and min(grades["joint"].values()) >= 4)
    if monotonic() - started > 180:
        raise TimeoutError("Exceeded fixed runtime budget")
    json_to(out / "results.json", {"counts": counts, "grades": grades, "advance": forward,
                                   "gallery": admission, "scores": scores, "compare": board,
                                   "leave_source_out": leave, "source_hashes": hashes,
                                   "protocol": digest(PROTOCOL), "driver": digest(Path(__file__))})
    print(counts, grades, forward, f"{monotonic()-started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    params = parser.parse_args()
    run(params.base.absolute(), params.out.absolute(), params.reverse)
