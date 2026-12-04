"""Offline colour-only replay of the fixed Redlamp v2 film look from rendered JPEGs."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
from struct import pack
from time import monotonic

import numpy as np

from probe_fuji_classic_chrome import areas
from probe_photonica_gallery import grade, json_to
from probe_redlamp_portra_gallery import SCENES
from probe_target_mirror_chroma import STRENGTH, checked_rgb, digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("redlamp-portra-scene-log-protocol.md")
SOURCE = "a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f"
ASSET = "e23471fbfcedf6466db01c7fe5e5c0de0b93f271a0a11e8dcc752ed394ea12d5"
BLOB = "b03aad1bbb259007ab420dce65fb716c69c34ade"
CONTENT = "3f3760c00c1a40a378606f86186a807d418a2b139400a3dbb64c0fbbffdc2573"
MODES = ("display", "inverse_scene_log")
PANEL_GIT = "Redlamp gallery checked at 56687e215f4d9b7105e0b3cee2772cc1edf20dd1"


def load_table(path):
    if path.stat().st_size != 287_938 or digest(path) != ASSET:
        raise ValueError("The published Portra asset identity changed")
    asset = json.loads(path.read_bytes())
    fields = asset["table"]
    size = fields["size"]
    if (asset["id"], asset["version"], size, fields["space"]) != ("redlamp/stock/portra-400/look", 2, 33, "sceneLog"):
        raise ValueError("Unexpected published look")
    raw = b64decode(fields["data"], validate=True)
    tag = b"redlamp.looktable.v1\x00sceneLog\x00" + pack("<I", size)
    if sha256(tag + raw).hexdigest() != CONTENT or fields["sha256"] != CONTENT:
        raise ValueError("Published table hash does not match its decoded data")
    table = np.frombuffer(raw, dtype="<f2").astype(np.float64).reshape(size, size, size, 3)
    if not np.isfinite(table).all() or table.min() < -.5 or table.max() > 1.5:
        raise ValueError("Look table outside publisher range")
    return table


def xyz_matrix(primaries):
    xy = np.asarray(primaries)
    basis = np.stack((xy[:, 0] / xy[:, 1], np.ones(3), (1 - xy.sum(axis=1)) / xy[:, 1]))
    white = np.array([.3127, .3290, .3583]) / .3290
    return basis * np.linalg.solve(basis, white)


SRGB_XYZ = xyz_matrix(((.64, .33), (.30, .60), (.15, .06)))
REC2020_XYZ = xyz_matrix(((.708, .292), (.170, .797), (.131, .046)))
FROM_SRGB = np.linalg.solve(REC2020_XYZ, SRGB_XYZ)
TO_SRGB = np.linalg.inv(FROM_SRGB)


def decode(code):
    x = np.maximum(code, 0.)
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def encode(rgb):
    x = np.maximum(rgb, 0.)
    return np.where(x <= .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055)


def remap_endpoints(rgb, mapping):
    low = rgb.min(axis=-1, keepdims=True)
    high = rgb.max(axis=-1, keepdims=True)
    span = high - low
    lo, hi = mapping(low), mapping(high)
    position = (rgb - low) / np.where(span >= 1e-7, span, 1.)
    return np.where(span >= 1e-7, lo + position * (hi - lo), mapping(rgb))


def tone_curve(value):
    knee = .54358851
    lower = (value * (2.51 * value + .03)) / ((value * (2.43 * value + .59) + .14) * .80379747)
    stops = np.log2(np.maximum(value, knee) / knee)
    upper = 1. - .2 * (1. - np.minimum(stops / 2.40548194, 1.)) ** 3.25537943
    return np.where(value <= knee, lower, upper)


def inverse_curve(value):
    # Solve the monotone forward curve numerically in the bounded scene range.
    target = np.clip(value, 0, 1)
    low = np.zeros_like(target)
    high = np.full_like(target, .54358851 * 2. ** 2.40548194)
    for _ in range(36):
        middle = (low + high) / 2
        increase = tone_curve(middle) < target
        low = np.where(increase, middle, low)
        high = np.where(increase, high, middle)
    return np.where(target == 0, 0., (low + high) / 2)


def tetra_sample(table, points):
    size = table.shape[0]
    scaled = np.clip(points, 0., 1.) * (size - 1)
    cell = np.minimum(np.floor(scaled).astype(int), size - 2)
    fraction = scaled - cell
    order = np.argsort(-fraction, axis=-1, kind="stable")
    ranked = np.take_along_axis(fraction, order, axis=-1)
    corners = np.cumsum(np.eye(3, dtype=int)[order], axis=-2) + cell[..., None, :]
    corners = np.concatenate((cell[..., None, :], corners), axis=-2)
    weights = np.concatenate((1. - ranked[..., :1], ranked[..., :-1] - ranked[..., 1:], ranked[..., -1:]), axis=-1)
    values = table[corners[..., 2], corners[..., 1], corners[..., 0]]
    return np.sum(values * weights[..., None], axis=-2)


def to_output(linear_rec2020):
    displayed = linear_rec2020 @ TO_SRGB.T
    bounded = remap_endpoints(displayed, lambda x: x.clip(0, 1))
    return np.rint(encode(bounded) * 255).astype(np.uint8)


def replay(rgb, table, mode):
    linear = decode(rgb / 255.) @ FROM_SRGB.T
    if mode == "inverse_scene_log":
        inverse = remap_endpoints(linear, inverse_curve)
        coords = (np.log2(np.maximum(inverse, 1e-9) / .18) + 10) / 16.5
    else:
        coords = encode(linear)
    result = tetra_sample(table, coords)
    return to_output(decode(result))


def controls():
    colors = np.array(list(permutations((.05, .45, 1.3))) + [(.18, .18, .18), (.64, .64, .64)])
    recovered = remap_endpoints(remap_endpoints(colors, tone_curve), inverse_curve)
    np.testing.assert_allclose(recovered, colors, atol=2e-9, rtol=0)
    coordinates = np.array(list(permutations((.11, .52, .78))) + [(0., 0., 0.), (1., 1., 1.), (.4, .4, .4)])
    grid = np.indices((3, 3, 3))[::-1].transpose(1, 2, 3, 0) / 2.
    matrix = np.array(((.9, .1, -.05), (.2, .7, .1), (-.01, .2, .8)))
    offset = np.array((.02, .01, -.01))
    np.testing.assert_allclose(tetra_sample(grid @ matrix.T + offset, coordinates),
                               coordinates @ matrix.T + offset, atol=1e-13, rtol=0)
    samples = np.random.default_rng(20261204).integers(0, 256, (4096, 3), dtype=np.uint8)
    np.testing.assert_array_equal(to_output(decode(samples / 255.) @ FROM_SRGB.T), samples)
    return {"analytic_curve_max_error": float(np.max(np.abs(recovered - colors))),
            "lookup_vectors": len(coordinates), "sRGB_round_trips": len(samples)}


def run(asset, gallery, out, reverse):
    start = monotonic()
    analytic = controls()
    table = load_table(asset)
    parent = json.loads((gallery / "results.json").read_bytes())
    if parent["layout"] != "author" or parent["strength"] != STRENGTH or set(parent["prepared"]) != set(SCENES):
        raise ValueError("Missing the final authored gallery")
    out.mkdir()
    scenes = tuple(reversed(SCENES)) if reverse else SCENES
    renders = {}
    for scene in scenes:
        sha = parent["prepared"][scene]["off"]
        original = checked_rgb(gallery / "inputs" / f"{scene}-off.png", sha)
        row = {"input": sha, "known_off": save(out / f"{scene}-known-off.png", original)}
        for mode in MODES:
            changed = replay(original, table, mode)
            row[mode] = save(out / f"{scene}-{mode}.png", finish_spatial(original, changed, STRENGTH))
        renders[scene] = row
    json_to(out / "predictions.json", renders)

    result, boards = {}, {}
    for scene in SCENES:
        folder = gallery / "inputs"
        original = checked_rgb(folder / f"{scene}-off.png", parent["prepared"][scene]["off"])
        truth = checked_rgb(folder / f"{scene}-on.png", parent["prepared"][scene]["on"])
        want = finish_spatial(original, truth, STRENGTH)
        fixed_off = checked_rgb(out / f"{scene}-known-off.png", renders[scene]["known_off"])
        np.testing.assert_array_equal(fixed_off, original)
        masks = areas(original, scene)
        arms = {mode: checked_rgb(out / f"{scene}-{mode}.png", renders[scene][mode]) for mode in MODES}
        result[scene] = {mode: grade(original, want, fixed_off, image, masks) for mode, image in arms.items()}
        boards[scene] = {"default JPEG": original, **arms, "author at 80%": want}
    board_hash = panel(out / "compare.png", boards)
    if monotonic() - start > 180:
        raise TimeoutError("Exceeded the frozen CPU budget")
    json_to(out / "results.json", {
        "source": SOURCE, "asset_sha256": ASSET, "asset_git_blob": BLOB, "decoded_table_id": CONTENT,
        "source_gallery_commit": PANEL_GIT, "source_gallery_sha256": digest(gallery / "results.json"),
        "driver": digest(Path(__file__)), "protocol": digest(PROTOCOL), "controls": analytic,
        "strength": STRENGTH, "board": board_hash, "scores": result,
    })
    print({scene: {mode: scores["passed"] for mode, scores in row.items()} for scene, row in result.items()},
          f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("asset", type=Path)
    cli.add_argument("gallery", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.asset, args.gallery, args.out, args.reverse)
