"""Bake two previously verified unmasked color wheels into ordinary sRGB CUBEs."""

from argparse import ArgumentParser
import json
from pathlib import Path
import struct
import zlib

import cv2
import numpy as np
from PIL import Image
import PyOpenColorIO as ocio

from audit_variable_lighting_author_warmth import standard_xmp
from probe_arri_sdr_renderability import pixel_bound
from probe_darktable_author_wheel_portability import checked_render, color_row, REGION_FILE, standalone
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_lutbench_shared_look_coverage import measure
from probe_playraw_neighborhood_tone_replay import REGIONS, read_record
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmer_author_choice import access
from probe_warmth_development_workbench import STRENGTH
from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping, cube_text
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PORTRAIT_SHA = "a8c7327bf971a63cb7db03edf3bf3bf97d7cd03f974daef2bce0acaf483059ea"
SHADOWS_SHA = "a696a210db8e4d10a5e289cd1d5b3a3c132b20d010585dcad61360e7b4864c45"
ROLES = ("complex", "simple")


def read_cube(path, rgb):
    transform = ocio.FileTransform(src=path.as_posix(), interpolation=ocio.INTERP_LINEAR)
    cpu = ocio.Config().getProcessor(transform).getDefaultCPUProcessor()
    data = np.ascontiguousarray(rgb.astype(np.float32) / 255)
    cpu.applyRGB(data.reshape(-1, 3))
    return np.rint(np.clip(data, 0, 1) * 255).astype(np.uint8)


def bake(cli, folder, profiles, icc, reverse, proofs):
    axis = np.rint(np.linspace(0, 65535, 64)).astype(np.uint16)
    grid = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(512, 512, 3)
    atlas = folder / "atlas.png"
    ok, encoded = cv2.imencode(".png", np.ascontiguousarray(grid[..., ::-1]))
    if not ok:
        raise ValueError("Could not encode the RGB16 atlas")
    png = encoded.tobytes()
    if png[8:16] != b"\x00\x00\x00\rIHDR":
        raise ValueError("Unexpected PNG header")
    content = b"sRGB\0\0" + zlib.compress(icc)
    kind = b"iCCP"
    profile_chunk = struct.pack("!I", len(content)) + kind + content + struct.pack("!I", zlib.crc32(kind + content))
    atlas.write_bytes(png[:33] + profile_chunk + png[33:])
    with Image.open(atlas) as tagged:
        if tagged.info.get("icc_profile") != icc:
            raise ValueError("Could not attach the tested sRGB profile")
    ctrl = checked_render(cli, atlas, profiles["off"], folder, "atlas-off", proofs)
    ideal = np.rint(grid / 257).astype(np.int16)
    off_error = int(np.abs(ctrl.astype(np.int16) - ideal).max())
    identity = {"atlas_input_sha256": digest(atlas), "atlas_off_max_error": off_error}
    if off_error > 1:
        return {}, {}, identity
    maps, outputs = {}, {}
    rgb_grid = grid.reshape(64, 64, 64, 3).astype(np.float32) / 65535
    for role in ROLES[::(-1 if reverse else 1)]:
        chart = checked_render(cli, atlas, profiles[role], folder, f"atlas-{role}", proofs)
        graded_grid = chart.reshape(64, 64, 64, 3).astype(np.float32) / 255
        layer = rgb_grid * (1 - STRENGTH) + graded_grid * STRENGTH
        mapping = Mapping(np.stack((layer, layer)), {})
        path = folder / f"Tim-{role}-sRGB-80.cube"
        path.write_bytes(cube_text(mapping, 1.0).encode("ascii"))
        maps[role], outputs[role] = mapping, path
    return maps, outputs, identity


def discrepancies(actual, expected, masks):
    error = np.abs(actual.astype(np.int16) - expected)
    return {name: {"mae": float(error[mask].mean()), "p99": float(np.percentile(error[mask], 99)),
                   "max": int(error[mask].max())} for name, mask in masks.items()}


def score(original, plain, maps, cubes, masks, label, folder):
    compared, frames = {}, {}
    for role in ROLES:
        expected = finish_spatial(original, plain[role], STRENGTH)
        frame = read_cube(cubes[role], original)
        product = apply_mapping(original, maps[role], 1.0)
        scores = discrepancies(frame, expected, masks)
        match_app = int(np.abs(frame.astype(np.int16) - product).max())
        compared[role] = {"regions": scores, "product_vs_cube_max": match_app,
                          "passed": match_app <= 1 and all(row["mae"] <= 1 and row["p99"] <= 2 for row in scores.values()),
                          "cube_png_sha256": save(folder / f"{label}-{role}-cube.png", frame),
                          "direct_png_sha256": save(folder / f"{label}-{role}-direct.png", expected)}
        frames[role] = (expected, frame)
    changes = {name: measure(frames["simple"][1], frames["complex"][0], frames["simple"][0], mask,
                             before=frames["complex"][1]) for name, mask in masks.items()}
    passed = all(row["passed"] for row in compared.values()) and all(
        row["available"] and (row["projection"] is None or .75 <= row["projection"] <= 1.25) for row in changes.values())
    pictures = {"target": original, "first direct": frames["complex"][0], "first CUBE": frames["complex"][1],
                "second direct": frames["simple"][0], "second CUBE": frames["simple"][1]}
    return {"roles": compared, "revision_delta": changes, "passed": passed}, pictures


def run(base, cli, folder, reverse):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, folder)):
        raise ValueError("Use absolute ASCII CLI paths")
    author_run = base / "darktable-author-wheel-20261204-c"
    shadows_run = base / "playraw-shadows-resized-20261204-c"
    earlier = read_record(author_run / "evidence.json", PORTRAIT_SHA)
    shadows = read_record(shadows_run / "evidence.json", SHADOWS_SHA)
    check(cli, CLI_SHAS["5.6.2"])
    source = base / "warmer-author-choice-source"
    access(source)
    packets = {role: standard_xmp((source / f"portrait-{role}.jpg").read_bytes())[0] for role in ROLES}
    colors = {role: color_row(packet)[1:] for role, packet in packets.items()}
    profiles = {role: standalone(params, blend, True) for role, (params, blend) in colors.items()}
    profiles["off"] = standalone(*colors["complex"], False)
    folder.mkdir()
    proofs = {}
    with Image.open(author_run / "raw-off/native.png") as previous_input:
        icc = previous_input.info["icc_profile"]
    maps, cubes, chart = bake(cli, folder, profiles, icc, reverse, proofs)
    receipt = {"chart": chart, "native": proofs, "cases": {}, "strength": STRENGTH,
               "source_receipts": {"portrait": PORTRAIT_SHA, "shadows": SHADOWS_SHA}, "cli_sha256": CLI_SHAS["5.6.2"]}
    if not maps:
        json_to(folder / "evidence.json", receipt)
        print(chart, flush=True)
        return
    receipt["cube_sha256"] = {role: digest(path) for role, path in sorted(cubes.items())}
    boards, spatial_bounds = {}, {}
    home = checked_rgb(author_run / "raw-off.png", earlier["native"]["raw-off"]["png_sha256"])
    home_outputs = {role: checked_rgb(author_run / f"sdr-{role}.png", earlier["native"][f"sdr-{role}"]["png_sha256"])
                    for role in ROLES}
    boxes = json.loads(REGIONS.read_bytes())
    boxes["home"] = json.loads(REGION_FILE.read_bytes())["home"]
    for name in ("home", "wedding", "hill")[::(-1 if reverse else 1)]:
        if name == "home":
            original, direct = home, home_outputs
        else:
            source_png = shadows_run / f"{name}-input.png"
            info = shadows["cases"][name]["inputs"]["png"]
            check(source_png, info["input_sha256"])
            original = pixels(source_png)
            direct = {role: checked_render(cli, source_png, profiles[role], folder, f"{name}-{role}", proofs)
                      for role in ROLES[::(-1 if reverse else 1)]}
            spatial = checked_rgb(shadows_run / f"{name}-png-scaled-direct.png", info["arms"]["scaled"]["direct_sha256"])
            spatial_bounds[name] = pixel_bound(original.reshape(-1, 3), spatial.reshape(-1, 3))
        receipt["cases"][name], boards[name] = score(original, direct, maps, cubes, areas_for(original, boxes[name]), name, folder)
    receipt["spatial_bounds"] = dict(sorted(spatial_bounds.items()))
    receipt["cases"] = dict(sorted(receipt["cases"].items()))
    receipt["native"] = dict(sorted(proofs.items()))
    receipt["board_sha256"] = panel(folder / "compare.png", dict(sorted(boards.items())))
    json_to(folder / "evidence.json", receipt)
    print(chart, {name: case["passed"] for name, case in receipt["cases"].items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.cli.absolute(), args.output.absolute(), args.reverse)
