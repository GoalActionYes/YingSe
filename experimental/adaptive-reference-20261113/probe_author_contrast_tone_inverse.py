"""Restore an explicitly known display curve before replaying an authored contrast edit."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageCms
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
import tifffile

from probe_author_contrast_equalizer import contrast_only, read_source
from probe_author_contrast_precision import PARENT_SHA
from probe_author_contrast_resolution import CASES, PHASES
from probe_author_contrast_tone_order import PNG_SHA, module_orders, process_log, with_order
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_darktable_info_balance import output_metrics, passed_image
from probe_equalizer_hue_replay import regions_for
from probe_film_stock_working_state import TIFFFILE_SHA
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-tone-inverse-protocol.md")
PROFILE = "film-stock-working-state-20261205-frozen-a/profile/linear-profile.png"
PROFILE_SHA = "4d8ea10da1daced810d08c71e0a1d117c81d56b5feb9f3849012d553022ade8a"
WHEEL = "rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
PARAMS = "0000c03f000000000000c8426c09793c000000000000c8420000000000000000000000000000000000000000000000000000000000"
BLEND = "gz08eJxjYGBgYAFiCQYYOOHEgAZY0QWAgBGLGANDgz0Ej1Q+dlAx68oBEMbFxwX+AwGIBgCbGCeh"
SIDE = 65
LAST = SIDE - 1
WIDTH = 1024
REC2020_TO_SRGB = np.array([[1.660491, -.587641, -.072850], [-.124551, 1.132900, -.008349],
                           [-.018151, -.100579, 1.118730]], dtype=np.float32)


def declared_curve(packet, order):
    marker = b'darktable:history_end="1"'
    if packet.count(marker) != 1 or packet.count(b"</rdf:Seq>") != 1:
        raise ValueError("Expected a single authored operation")
    item = (f'<rdf:li darktable:num="1" darktable:operation="sigmoid" darktable:modversion="3" '
            f'darktable:enabled="1" darktable:params="{PARAMS}" darktable:blendop_version="14" '
            f'darktable:blendop_params="{BLEND}" darktable:multi_priority="0" darktable:multi_name="" />')
    return with_order(packet.replace(marker, b'darktable:history_end="2"')
                      .replace(b"</rdf:Seq>", item.encode("ascii") + b"</rdf:Seq>"), order)


def native(cli, source, settings, folder, contrast, full):
    folder.mkdir()
    config, cache = folder / "config", folder / "cache"
    config.mkdir()
    cache.mkdir()
    xmp, log = folder / "settings.xmp", folder / "cli.log"
    xmp.write_bytes(settings)
    output = folder / ("native.exr" if full else "native.png")
    size, color = ("0", "lin_rec2020") if full else ("1024", "srgb")
    flags = ["--width", size, "--height", size, "--hq", "true", "--icc-type", color,
             "--apply-custom-presets", "false", "--core", "--configdir", str(config), "--cachedir", str(cache),
             "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe",
             "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/exr/bpp=32",
             "--conf", "plugins/imageio/format/png/bpp=8"]
    with log.open("wb") as stdout:
        subprocess.run([*(p.as_posix() for p in (cli, source, xmp, output)), *flags],
                       stdout=stdout, stderr=subprocess.STDOUT, cwd=cli.parent, timeout=165, check=True)
    stages = process_log(log)
    expected = ["colorin"] + (["atrous"] if contrast else []) + ["sigmoid", "finalscale", "colorout"]
    if list(stages) != expected or stages["sigmoid"][2] != 1 or (contrast and stages["atrous"][2] != 1):
        raise ValueError(f"Unexpected calibrated pipeline: {stages}, {folder}")
    return output, {"executed": stages, "settings": digest(xmp)}


def working_profile(base):
    proof = base / PROFILE
    check(proof, PROFILE_SHA)
    check(base / WHEEL, TIFFFILE_SHA)
    with Image.open(proof) as image:
        profile = image.info["icc_profile"]
    label = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(profile))).strip()
    if "2020" not in label or "linear" not in label.lower():
        raise ValueError(f"Expected linear Rec.2020, got {label}")
    return profile


def working_file(path, rgb, profile):
    if rgb.dtype != np.float32 or rgb.ndim != 3 or rgb.shape[2] != 3 or not np.isfinite(rgb).all():
        raise ValueError("Expected finite float32 RGB")
    tifffile.imwrite(path, rgb, photometric="rgb", iccprofile=profile, metadata=None)


def scene_values(coordinates):
    return (.025 * np.expm1(np.float32(np.log1p(64 / .025) / LAST) * coordinates)).astype(np.float32)


def encoded_samples(cli, rgb, settings, profile, folder):
    folder.mkdir()
    n = len(rgb)
    shape = (int(np.ceil(n / WIDTH)), WIDTH, 3)
    chart = np.zeros(shape, dtype=np.float32)
    chart.reshape(-1, 3)[:n] = rgb
    path = folder / "chart.tif"
    working_file(path, chart, profile)
    out, _ = native(cli, path, settings, folder / "render", contrast=False, full=True)
    data = cv2.imread(str(out), cv2.IMREAD_UNCHANGED)
    if data is None or data.dtype != np.float32 or tuple(data.shape) != shape:
        raise ValueError("Calibration was resized or quantized")
    linear_rgb = data[..., ::-1].reshape(-1, 3)[:n] @ REC2020_TO_SRGB.T
    low = linear_rgb * np.float32(12.92)
    high = np.float32(1.055) * np.power(np.maximum(linear_rgb, 0), np.float32(1 / 2.4)) - np.float32(.055)
    return np.where(linear_rgb <= .0031308, low, high).astype(np.float32)


def interpolate(table, positions):
    return np.stack([map_coordinates(table[..., channel], positions.T, order=1, mode="nearest", prefilter=False)
                     for channel in range(3)], axis=1)


def solve(table, goal, initial):
    position = initial.astype(np.float32)
    basis = np.eye(3, dtype=np.float32)
    for _ in range(8):
        present = interpolate(table, position)
        error = goal - present
        jac = np.stack([(interpolate(table, position + .125 * axis) -
                         interpolate(table, position - .125 * axis)) / .25 for axis in basis], axis=-1)
        transposed = jac.transpose(0, 2, 1)
        normal = (transposed @ jac) + np.float32(1e-6) * basis
        step = np.linalg.solve(normal, transposed @ error[..., None])[..., 0]
        limit = np.maximum(1, np.max(np.abs(step), axis=1, keepdims=True) / 4)
        candidate = np.clip(position + step / limit, 0, LAST)
        current_error = np.square(error).sum(axis=1)
        for amendment in (candidate, (position + candidate) * np.float32(.5)):
            distance = np.square(goal - interpolate(table, amendment)).sum(axis=1)
            select = distance < current_error
            position[select] = amendment[select]
            current_error[select] = distance[select]
    return position


def calibration(cli, settings, profile, folder):
    folder.mkdir()
    grid = np.indices((SIDE, SIDE, SIDE), dtype=np.float32).reshape(3, -1).T
    points = encoded_samples(cli, scene_values(grid), settings, profile, folder / "forward")
    forward = points.reshape(SIDE, SIDE, SIDE, 3)
    tree = cKDTree(points)
    goal = grid / LAST
    closed = np.empty_like(grid)
    for start in range(0, len(goal), 32768):
        batch = goal[start:start + 32768]
        _, best = tree.query(batch, k=1, workers=2)
        closed[start:start + len(batch)] = solve(forward, batch, grid[best])
    inverse = closed.reshape(SIDE, SIDE, SIDE, 3)
    path = folder / "inverse.npy"
    np.save(path, inverse, allow_pickle=False)

    rng = np.random.default_rng(20261206)
    points = rng.uniform(0, LAST, size=(32768, 3)).astype(np.float32)
    true_display = encoded_samples(cli, scene_values(points), settings, profile, folder / "held")
    eligible = ((true_display >= .01) & (true_display <= .99)).all(axis=1)
    if int(eligible.sum()) < 1024:
        raise ValueError(f"Insufficient independent calibration swatches: {eligible.sum()}")
    known = true_display[eligible]
    recovered = scene_values(interpolate(inverse, known * LAST))
    result = encoded_samples(cli, recovered, settings, profile, folder / "recovered")
    errors = np.abs(result - known) * np.float32(255)
    evidence = {"held": int(eligible.sum()), "mae": float(errors.mean()), "p95": float(np.quantile(errors, .95)),
                "inverse": digest(path)}
    (folder / "calibration.json").write_text(json.dumps(evidence, sort_keys=True), encoding="utf-8")
    print("held chart", evidence, flush=True)
    if evidence["mae"] > .5 or evidence["p95"] > 2:
        raise ValueError("Held color chart failed the fixed round-trip gate")
    return inverse, evidence


def recover_target(source, inverse, profile, destination):
    png = cv2.imread(str(source), cv2.IMREAD_UNCHANGED)
    if png is None or png.dtype != np.uint16 or png.ndim != 3 or png.shape[2] != 3 or max(png.shape[:2]) < 4000:
        raise ValueError("Expected original-size 16-bit RGB PNG")
    reconstructed = np.empty(png.shape, dtype=np.float32)
    clipped = 0
    for start in range(0, len(png), 48):
        slab = png[start:start + 48, :, ::-1]
        values = slab.reshape(-1, 3).astype(np.float32) * np.float32(LAST / 65535)
        recovered = interpolate(inverse, values)
        clipped += int((np.max(recovered, axis=1) >= LAST - .01).sum())
        reconstructed[start:start + len(slab)] = scene_values(recovered).reshape(slab.shape)
    working_file(destination, reconstructed, profile)
    return {"input_size": list(png.shape[:2]), "scene_cap_pixels": clipped,
            "recovered": digest(destination), "source": digest(source)}


def render_target(cli, source, settings, profile, inverse, folder, reverse):
    folder.mkdir()
    work = folder / "inverse.tif"
    capture = recover_target(source, inverse, profile, work)
    phases = tuple(reversed(PHASES)) if reverse else PHASES
    images, proofs = {}, {}
    for phase in phases:
        output, proof = native(cli, work, settings[phase], folder / phase, phase == "on", full=False)
        images[phase] = pixels(output)
        proofs[phase] = proof
    return images, capture, proofs


def run(base, cli, parent, png, table, out, reverse):
    start = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, parent, png, table, out)):
        raise ValueError("Native renderer needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    profile = working_profile(base)
    png_rows = checked_json(png / "results.json", PNG_SHA)["cases"]
    out.mkdir()
    _, _, edit = read_source(base, out)
    order = module_orders(table)["native"]
    settings = {p: declared_curve(contrast_only(*edit, p == "on"), order) for p in PHASES}
    inverse, calibration_result = calibration(cli, settings["off"], profile, out / "calibration")
    names = tuple(reversed(CASES)) if reverse else CASES
    results, board = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {}
        for name in names:
            target = png / name / "16/source/input.png"
            check(target, png_rows[name]["native"]["16"]["input"]["sha256"])
            tasks[name] = pool.submit(render_target, cli, target, settings, profile, inverse, out / name, reverse)
        rendered = {name: tasks[name].result() for name in names}
    # The scoring images are opened after all candidates have been rendered.
    raw_rows = checked_json(parent / "results.json", PARENT_SHA)["targets"]
    for name in names:
        frames, capture, proof = rendered[name]
        raw = raw_rows[name]["native"]["raw"]["render"]
        original, edited = [checked_rgb(parent / name / "raw" / f"{p}.png", raw[p]["pixels_sha256"]) for p in PHASES]
        if any(frame.shape != original.shape for frame in frames.values()):
            raise ValueError(f"Candidate changed dimensions in {name}")
        expected = finish_spatial(original, edited, STRENGTH)
        result = {phase: finish_spatial(original, frames[phase], STRENGTH) for phase in PHASES}
        baseline = {phase: checked_rgb(png / name / f"16-{phase}.png", png_rows[name]["hashes"]["16"][phase])
                    for phase in PHASES}
        masks = regions_for(name, original, expected)
        scores = {arm: output_metrics(original, expected, items, masks) for arm, items in
                  (("direct", baseline), ("inverse", result))}
        losses = []
        for phase, rows in scores["direct"]["results"].items():
            for area in scores["direct"]["passing_regions"]:
                if passed_image({area: rows[area]}) and not passed_image({area: scores["inverse"]["results"][phase][area]}):
                    losses.append([phase, area])
        hashes = {p: save(out / name / f"inverse-{p}.png", result[p]) for p in PHASES}
        results[name] = {"capture": capture, "render": proof, "scores": scores, "new_failed_regions": losses, "output": hashes}
        board[name] = {"input": original, "direct 16-bit PNG": baseline["on"], "inverse before contrast": result["on"],
                       "RAW answer": expected}
        print(name, "joint", {arm: value["joint"] for arm, value in scores.items()},
              "off MAE", scores["inverse"]["results"]["off"]["whole"]["mae"], "new failures", losses, flush=True)
    elapsed = monotonic() - start
    if elapsed > 600:
        raise TimeoutError("Exceeded the fixed ten-minute development budget")
    evidence = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "calibration": calibration_result,
                "profile": PROFILE_SHA, "png_source": PNG_SHA, "raw_source": PARENT_SHA,
                "compare": panel(out / "compare.png", dict(sorted(board.items()))), "cases": results}
    (out / "results.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "parent", "png", "table", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
