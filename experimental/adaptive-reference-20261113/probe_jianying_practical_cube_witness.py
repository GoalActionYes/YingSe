"""Fit shared 64-level trilinear LUTs to archived development ROIs."""

from argparse import ArgumentParser
from itertools import product
import json
from pathlib import Path
from time import monotonic

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

from probe_jianying_shared_cube_bound import PROFILES, observations
from probe_jianying_portrait_strength import digest
from probe_target_mirror_chroma import panel, save
from reference_color_app.lut import _sample


PROTOCOL = Path(__file__).with_name("jianying-practical-cube-witness-protocol.md")
SIZE = 64
NODES = SIZE ** 3


def sample_weights(pixels):
    rgb = pixels.astype(np.float32) / np.float32(255) * np.float32(SIZE - 1)
    lower = np.floor(rgb).astype(int)
    upper = np.minimum(lower + 1, SIZE - 1)
    fraction = rgb - lower.astype(np.float32)
    columns, weights = [], []
    for bits in product((0, 1), repeat=3):
        ids = np.where(bits, upper, lower)
        columns.append(np.ravel_multi_index(ids.T, (SIZE,) * 3))
        weights.append(np.prod(np.where(bits, fraction, 1 - fraction), axis=1))
    columns = np.stack(columns, axis=1).ravel()
    weights = np.stack(weights, axis=1).ravel()
    rows = np.repeat(np.arange(len(pixels)), 8)
    keep = weights > 0
    used, nodes = np.unique(columns[keep], return_inverse=True)
    return sparse.csr_matrix((weights[keep], (rows[keep], nodes)), shape=(len(pixels), len(used))), used


def fit(pixels, target, groups, regions, node_file=None):
    weight, used = sample_weights(pixels)
    color = sparse.block_diag([weight] * 3, format="csr")
    rgb_count = 3 * len(pixels)
    identity = sparse.eye(rgb_count, format="csr")
    qualities = sparse.csr_matrix(
        (np.tile(1. / (3 * np.bincount(groups)[groups]), 3),
         (np.tile(groups, 3), np.arange(rgb_count))), shape=(regions, rgb_count))
    constraints = sparse.bmat([[color, -identity, None],
                               [-color, -identity, None],
                               [None, qualities, -np.ones((regions, 1))]], format="csc")
    observed = target.astype(float).T.ravel()
    limit = np.r_[observed, -observed, np.zeros(regions)]
    objective = np.r_[np.zeros(color.shape[1] + rgb_count), 1.]
    result = linprog(objective, A_ub=constraints, b_ub=limit,
                     bounds=[(0, 255)] * color.shape[1] + [(0, None)] * (rgb_count + 1),
                     method="highs", options={"time_limit": 45.})
    if not result.success:
        return None, {"solver_status": int(result.status), "message": result.message}
    vertices = result.x[:color.shape[1]].reshape(3, -1).T
    if node_file is not None:
        np.savez_compressed(node_file, indices=used, rgb=vertices)
        with np.load(node_file, allow_pickle=False) as stored:
            np.testing.assert_array_equal(stored["indices"], used)
            np.testing.assert_array_equal(stored["rgb"], vertices)
            used, vertices = stored["indices"], stored["rgb"]
    axis = np.linspace(0, 1, SIZE, dtype=np.float32)
    cube = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    cube.reshape(NODES, 3)[used] = vertices / 255.
    render = _sample(cube, pixels.astype(np.float32) / 255.) * 255
    weighted = weight @ vertices
    if np.abs(weighted - render).max() > .001:
        raise AssertionError("64-level fitting weights differ from the product sampler")
    prediction = np.rint(render).astype(np.uint8)
    mae = np.abs(prediction.astype(np.int16) - target).mean(axis=1)
    per_group = np.bincount(groups, weights=mae) / np.bincount(groups)
    return prediction, {"solver_status": 0, "float_optimum": float(result.fun),
                        "rounded_worst_mae": float(per_group.max()),
                        "rounded_region_mae": per_group.tolist(), "active_nodes": len(used)}


def controls():
    pixels = np.arange(20, 220, 3, dtype=np.uint8)
    inputs = np.stack([pixels, pixels + 4, pixels + 8], axis=1)
    regions = np.r_[np.zeros(len(inputs), dtype=int), np.ones(len(inputs), dtype=int)]
    targets = inputs + np.array([4, 6, 2], dtype=np.uint8)
    _, common = fit(np.vstack([inputs, inputs]), np.vstack([targets, targets]), regions, 2)
    _, opposed = fit(np.vstack([inputs, inputs]), np.vstack([targets, targets + 12]), regions, 2)
    if common["rounded_worst_mae"] != 0 or not np.isclose(opposed["float_optimum"], 6):
        raise AssertionError("Unexpected fixed-shift CUBE control result")


def run(base, docs, out):
    started = monotonic()
    controls()
    names = sorted(PROFILES)
    photos = [observations(base, docs, name) for name in names]
    out.mkdir()
    scores = {}
    for role in ("cyan", "warm"):
        for proxy in ("mp4_off", "preview_off"):
            regions = [(name, zone, photo[2][zone], photo[0][proxy], photo[1][role])
                       for name, photo in zip(names, photos, strict=True)
                       for zone in sorted(photo[2]) if zone != "full_inner"]
            source = np.concatenate([before[mask] for _, _, mask, before, _ in regions])
            target = np.concatenate([after[mask] for _, _, mask, _, after in regions])
            groups = np.concatenate([np.full(int(mask.sum()), i) for i, (_, _, mask, _, _) in enumerate(regions)])
            node_file = out / f"{role}-{proxy}-nodes.npz"
            prediction, result = fit(source, target, groups, len(regions), node_file)
            scores.setdefault(role, {})[proxy] = result
            if prediction is not None:
                rendered = {name: photo[0][proxy].copy() for name, photo in zip(names, photos, strict=True)}
                for i, (name, _, mask, _, _) in enumerate(regions):
                    rendered[name][mask] = prediction[groups == i]
                result["regions"] = {f"{name}/{zone}": reading
                                     for (name, zone, *_), reading in zip(regions, result["rounded_region_mae"], strict=True)}
                boards = {}
                for name, photo in zip(names, photos, strict=True):
                    boards[name] = {"original": photo[0][proxy], "native": photo[1][role],
                                    "cube ROI only": rendered[name]}
                    save(out / f"{role}-{proxy}-{name}-cube.png", rendered[name])
                panel(out / f"{role}-{proxy}-compare.png", boards, columns=3)
            print(role, proxy, result["solver_status"], result.get("rounded_worst_mae"), flush=True)
    if monotonic() - started > 240:
        raise TimeoutError("The 64-level CUBE experiment exceeded its budget")
    receipt = {"protocol_sha256": digest(PROTOCOL), "scores": scores,
               "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "docs", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
