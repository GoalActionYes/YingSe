"""Evaluate a per-reference 64-level shared CUBE on held-out blocks of whole frames."""
from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.sparse.linalg import lsmr
from scipy.spatial import cKDTree

from probe_jianying_practical_cube_witness import SIZE, NODES, sample_weights
from probe_jianying_shared_cube_bound import PROFILES, observations
from probe_target_mirror_chroma import digest, panel, save
from reference_color_app.lut import _sample
from reference_color_app.media import ffmpeg_path


PROTOCOL = Path(__file__).with_name("jianying-full-frame-cube-protocol.md")
BLOCK = 32
AXIS = np.linspace(0., 1., SIZE, dtype=np.float32)
IDENTITY = np.stack(np.meshgrid(AXIS, AXIS, AXIS, indexing="ij"), axis=-1)
GRADES = ("cyan", "warm")
PROXIES = ("mp4_off", "preview_off")
FILTER = (
    "format=rgb24,format=gbrp,zscale=rangein=full:range=full:dither=none,"
    "format=gbrpf32le,lut3d=file={name}:interp=trilinear,zscale=rangein=full:"
    "range=full:dither=none,format=gbrp"
)


def block_masks(interior):
    y, x = np.indices(interior.shape)
    blocks_wide = (interior.shape[1] + BLOCK - 1) // BLOCK
    groups = y // BLOCK * blocks_wide + x // BLOCK
    parity = (y // BLOCK + x // BLOCK) % 2 == 0
    training = interior & parity & (x % 3 == 1) & (y % 3 == 1)
    holdout = interior & ~parity
    return training, holdout, groups


def fit(pixels, target):
    weight, nodes = sample_weights(pixels)
    residual = target.astype(np.float64) - pixels
    density = np.zeros(NODES)
    density[nodes] = np.asarray(weight.sum(axis=0)).ravel()
    total_density = gaussian_filter(density.reshape((SIZE,) * 3), .9)
    prior = np.zeros((NODES, 3))
    for channel in range(3):
        votes = np.zeros(NODES)
        votes[nodes] = weight.T @ residual[:, channel]
        total_votes = gaussian_filter(votes.reshape((SIZE,) * 3), .9)
        spread = np.divide(total_votes, total_density, out=np.zeros_like(total_density), where=total_density > .01)
        prior[:, channel] = spread.ravel()
        response = residual[:, channel] - weight @ prior[nodes, channel]
        correction = lsmr(weight, response, damp=.65, atol=1e-7, btol=1e-7, maxiter=70)[0]
        prior[nodes, channel] += correction
    cube = np.clip(IDENTITY + prior.reshape(IDENTITY.shape) / 255., 0., 1.)
    return cube.astype(np.float32)


def render(cube, pixels):
    result = _sample(cube, pixels.astype(np.float32) / np.float32(255))
    return np.rint(np.clip(result, 0., 1.) * np.float32(255)).astype(np.uint8)


def controls():
    v = np.arange(40, 190, 3, dtype=np.uint8)
    frame = np.stack((v, v + 5, v + 13), axis=1)
    direct = render(fit(frame, frame), frame)
    np.testing.assert_array_equal(direct, frame)
    expected = frame + np.array((3, -4, 9), dtype=np.int16)
    common = render(fit(frame, expected), frame)
    np.testing.assert_array_equal(common, expected)
    conflict = render(fit(np.vstack((frame, frame)), np.vstack((expected, expected + 12))), frame)
    np.testing.assert_array_equal(conflict, expected + 6)


def export_cube(path, cube):
    with path.open("w", encoding="ascii", newline="\n") as stream:
        stream.write('TITLE "Whole-frame research witness"\nLUT_3D_SIZE 64\n'
                     'DOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        np.savetxt(stream, cube.transpose(2, 1, 0, 3).reshape((-1, 3)), fmt="%.9f")


def external(out, cube_file, source_file):
    command = [str(ffmpeg_path()), "-nostdin", "-v", "error", "-threads", "1",
               "-filter_threads", "1", "-i", source_file.name, "-vf", FILTER.format(name=cube_file.name),
               "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-threads", "1", "-pix_fmt", "rgb24", "-"]
    result = subprocess.check_output(command, cwd=out, timeout=30)
    with Image.open(BytesIO(result)) as image:
        return np.array(image.convert("RGB"))


def zone_metrics(delta, support, mask):
    selected = delta[mask]
    return {"rgb_mae": float(np.abs(selected).mean()),
            "red_blue_error": float(np.mean(selected[:, 0] - selected[:, 2])),
            "coverage": float(support[mask].mean()), "pixels": int(mask.sum())}


def collect_metrics(prediction, desired, support, holdout, groups, masks):
    delta = prediction.astype(np.int16) - desired
    tiles = {}
    for index in np.unique(groups[holdout]):
        active = holdout & (groups == index)
        if active.sum() >= 256:
            tiles[str(index)] = zone_metrics(delta, support, active)
    if not tiles:
        raise ValueError("No valid held-out tiles")
    overall = zone_metrics(delta, support, holdout)
    zones = {name: zone_metrics(delta, support, mask) for name, mask in masks.items() if name != "full_inner"}
    values = [tile["rgb_mae"] for tile in tiles.values()]
    overall.update({"max_tile_mae": max(values),
                    "tile_pass_fraction": float(np.mean(np.asarray(values) <= 3.)),
                    "at_least_half_tile_pixels_in_support": sum(tile["coverage"] >= .5 for tile in tiles.values())})
    quality = overall["rgb_mae"] <= 3. and overall["tile_pass_fraction"] >= .95 and max(values) <= 6.
    regions_pass = all(row["rgb_mae"] <= 3. and abs(row["red_blue_error"]) <= 2. for row in zones.values())
    coverage = overall["coverage"] >= .70 and all(row["coverage"] >= .70 for row in zones.values())
    return {"holdout": overall, "zones": zones, "tiles": tiles, "quality_pass": quality and regions_pass,
            "coverage_pass": coverage, "passes": quality and regions_pass and coverage}


def compare(photos, partitions, out, role, proxy):
    keys = sorted(photos)
    inputs = {key: photos[key][0][proxy] for key in keys}
    desired = {key: photos[key][1][role] for key in keys}
    training = {key: inputs[key][partitions[key][0]] for key in keys}
    sampled = {key: desired[key][partitions[key][0]] for key in keys}
    pool = np.concatenate([training[key] for key in keys])
    shared_cube = fit(pool, np.concatenate([sampled[key] for key in keys]))
    path = out / f"{role}-{proxy}-shared.cube"
    export_cube(path, shared_cube)
    notes = {"cube": digest(path), "shots": {}}
    boards = {}
    for key in keys:
        src, dst = inputs[key], desired[key]
        learn, unseen, layout = partitions[key]
        leaf = f"{role}-{proxy}-{key}"
        source_file = out / f"{leaf}-source.png"
        save(source_file, src)
        result = render(shared_cube, src)
        single = render(fit(training[key], sampled[key]), src)
        validation = external(out, path, source_file)
        err = np.abs(result.astype(np.int16) - validation)
        shot = {"external_max_delta": int(err.max()), "external_mae": float(err.mean()),
                "training_pixels": int(learn.sum()), "holdout_pixels": int(unseen.sum())}
        score_frames = {"shared": (result, pool), "per_shot": (single, training[key])}
        for name, (frame, colors) in score_frames.items():
            unique = np.unique(colors, axis=0)
            distances, _ = cKDTree(unique).query(src.reshape(-1, 3), k=1, workers=2)
            supported = (distances <= 4).reshape(unseen.shape)
            shot[name] = collect_metrics(frame, dst, supported, unseen, layout, photos[key][2])
            save(out / f"{leaf}-{name}.png", frame)
        save(out / f"{leaf}-external.png", validation)
        error = np.abs(result.astype(np.int16) - dst).mean(axis=2)
        heat = np.rint(np.clip(error / 12., 0., 1.) * 255).astype(np.uint8)
        error_rgb = np.stack((heat, heat // 3, np.zeros_like(heat)), axis=-1)
        boards[key] = {"original": src, "native": dst, "shared CUBE": result, "per-shot CUBE": single,
                       "shared error (12 RGB8 = red)": error_rgb}
        notes["shots"][key] = shot
        print(role, proxy, key, {arm: round(shot[arm]["holdout"]["rgb_mae"], 3) for arm in score_frames},
              "external max", shot["external_max_delta"], flush=True)
    panel(out / f"{role}-{proxy}-comparison.png", boards, columns=5)
    return notes


def run(base, docs, out, reverse):
    start = monotonic()
    controls()
    keys = list(sorted(PROFILES, reverse=reverse))
    photos = {name: observations(base, docs, name) for name in keys}
    if photos[keys[0]][3]["reference_sha256"] != photos[keys[1]][3]["reference_sha256"]:
        raise ValueError("Each shot must share the two exact source references")
    partitions = {k: block_masks(photo[2]["full_inner"]) for k, photo in photos.items()}
    out.mkdir()
    combos = [(r, p) for r in GRADES for p in PROXIES]
    readings = {}
    for role, proxy in reversed(combos) if reverse else combos:
        readings[f"{role}/{proxy}"] = compare(photos, partitions, out, role, proxy)
    output = {"protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "results": readings, "inputs": {k: photo[3] for k, photo in photos.items()},
              "png_sha256": {file.name: digest(file) for file in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError("Whole-frame CUBE comparison exceeded its budget")
    (out / "results.json").write_text(json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Whole-frame comparison completed in {elapsed:.2f} s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "docs", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
