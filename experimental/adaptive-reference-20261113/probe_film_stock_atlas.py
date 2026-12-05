"""Calibrate a known full Film Stock render on a synthetic linear color cube."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_leniwiec_common_filmic import keep_only_filmic
from probe_leniwiec_film_stock import OPERATIONS, STYLE_SHA, insert_style
from probe_leniwiec_paired_replay import BOUNDS, VIEWS
from probe_leniwiec_single_mapper import disable_default_sigmoid, export_native, score
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from reference_color_app.media import ffmpeg_path
from spatial_render import finish_spatial


ARCHIVE = "leniwiec-common-filmic-20261205-checked-a"
ARCHIVE_SHA = "bb4a6cf9e69b89b9d510b78ac85a1be104419ee4e3148756d2cdeb65f0323f53"
SIDE = 343
STRENGTH = .8


def make_chart(out):
    axis = np.expm1(np.linspace(0, np.log1p(64 * 3.2), 49)) / 64
    colors = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(SIDE, SIDE, 3)
    planes = np.ascontiguousarray(colors[..., [1, 2, 0]].transpose(2, 0, 1), dtype="<f4")
    chart = out / "chart.exr"
    ffmpeg = str(ffmpeg_path())
    compress = ["-frames:v", "1", "-c:v", "exr", "-format", "float", "-compression", "none"]
    args = [ffmpeg, "-v", "error", "-f", "rawvideo", "-pixel_format", "gbrpf32le",
            "-video_size", f"{SIDE}x{SIDE}", "-i", "pipe:0", *compress, str(chart)]
    subprocess.run(args, check=True, input=planes.tobytes(), timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    decoded = subprocess.run([ffmpeg, "-v", "error", "-i", str(chart), "-pix_fmt", "gbrpf32le",
                              "-f", "rawvideo", "pipe:1"], check=True, capture_output=True, timeout=30,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout
    np.testing.assert_array_equal(np.frombuffer(decoded, dtype="<f4"), planes.reshape(-1))
    return chart


def chart_render(cli, chart, out, style, full):
    folder = out / ("full" if full else "filmic")
    for name in ("config", "cache", "temp"):
        (folder / name).mkdir(parents=True)
    _, operations = export_native(cli, chart, folder, "bootstrap")
    if operations.get("sigmoid") == 1:
        disable_default_sigmoid(folder / "library.db")
    elif operations.get("sigmoid"):
        raise ValueError("Unexpected default tone mapping")
    data = folder / "config/data.db"
    insert_style(data, style)
    if not full:
        keep_only_filmic(data)
    path, counts = export_native(cli, chart, folder, "on")
    expected = OPERATIONS if full else Counter(filmicrgb=1)
    if any(counts[name] != count for name, count in expected.items()) or counts.get("sigmoid", 0):
        raise ValueError(f"Unexpected chart pipeline: {counts}")
    with Image.open(path) as image:
        icc = image.info["icc_profile"]
    frame = native_pixels(path)
    if frame.shape != (SIDE, SIDE, 3) or frame.dtype != np.uint8:
        raise ValueError("Chart did not preserve the registered RGB8 geometry")
    return frame, icc, dict(operations=dict(counts), pixel_sha256=save(folder / "pixels.png", frame))


def interpolate(before, after, input_frame):
    keys, inverse, counts = np.unique(before.reshape(-1, 3), axis=0, return_inverse=True, return_counts=True)
    sum_channels = [np.bincount(inverse, weights=channel, minlength=len(keys))
                    for channel in after.reshape(-1, 3).T]
    color_table = np.stack(sum_channels, axis=-1) / counts[:, None]
    unique, codes = np.unique(input_frame.reshape(-1, 3), axis=0, return_inverse=True)
    distances, neighbors = cKDTree(keys).query(unique, k=8, workers=1)
    weights = 1 / np.maximum(distances, 1e-6) ** 2
    recovered = np.sum(weights[..., None] * color_table[neighbors], axis=1) / weights.sum(axis=1, keepdims=True)
    exact = distances[:, 0] == 0
    recovered[exact] = color_table[neighbors[exact, 0]]
    output = np.rint(recovered[codes]).astype(np.uint8).reshape(input_frame.shape)
    nearest = distances[codes, 0].reshape(input_frame.shape[:2])
    return output, nearest, len(keys)


def run(base, cli, out, reverse):
    started = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, out)):
        raise ValueError("Native execution requires absolute ASCII paths")
    source = base / ARCHIVE
    record = checked_json(source / "results.json", ARCHIVE_SHA)
    style = base / "leniwiec-film-stock-intake-20261205/creator-style.dtstyle"
    if digest(style) != STYLE_SHA or digest(cli) != CLI_SHAS["5.6.2"] or record["strength"] != STRENGTH:
        raise ValueError("Frozen renderer, grade or blend settings changed")
    out.mkdir()
    chart = make_chart(out)
    chart_records = {name: chart_render(cli, chart, out, style, full=full)
                     for name, full in sorted({"off": False, "on": True}.items(), reverse=reverse)}
    before, icc, off_stamp = chart_records["off"]
    after, after_icc, on_stamp = chart_records["on"]
    if icc != after_icc:
        from io import BytesIO
        from PIL import ImageCms
        a, b = (ImageCms.getProfileDescription(ImageCms.getOpenProfile(BytesIO(p))) for p in (icc, after_icc))
        if a != b:
            raise ValueError("Chart versions use different display profiles")
    for op in set(off_stamp["operations"]) | set(on_stamp["operations"]):
        if op not in OPERATIONS and off_stamp["operations"].get(op, 0) != on_stamp["operations"].get(op, 0):
            raise ValueError(f"Non-style pipeline changed: {op}")

    frames, receipts, cases, boards = {}, {}, {}, {}
    for name in sorted(BOUNDS, reverse=reverse):
        native = record["native"][name]
        plain = checked_rgb(source / "native" / name / "filmic-base-app.png", native["base_sha256"])
        predicted, distance, distinct = interpolate(before, after, plain)
        rendered = {"off": plain, "on": finish_spatial(plain, predicted, STRENGTH)}
        receipts[name] = {role: save(out / f"{name}-{role}.png", rgb) for role, rgb in rendered.items()}
        frames[name] = rendered, distance

    for name in sorted(frames):
        rendered, distance = frames[name]
        original = rendered["off"]
        target = base / "leniwiec-single-mapper-20261205-a/native" / name / "on-app.png"
        edited = checked_rgb(target, record["native"][name]["styled_sha256"])
        expected = finish_spatial(original, edited, STRENGTH)
        areas = areas_for(original, BOUNDS[name])
        masks = {zone: areas[zone] for zone in VIEWS}
        case = record["cases"][name]
        paired = checked_rgb(source / "paired" / f"{name}-paired-on.png", case["outputs"]["paired"]["on"])
        previous = checked_rgb(source / "13/cases" / name / "on.png", case["outputs"]["13"]["on"])
        cases[name] = {
            "chart": score(original, expected, rendered, masks, True),
            "paired": case["matched_filmic"]["paired"],
            "nearest_rgb8": {zone: {"mean": float(distance[mask].mean()),
                                     "p95": float(np.quantile(distance[mask], .95)),
                                     "within_two": float((distance[mask] <= 2).mean())}
                             for zone, mask in masks.items()},
            "png": receipts[name],
        }
        boards[name] = {"target": original, "13": previous, "paired": paired,
                        "chart": rendered["on"], "expected": expected}
    evidence = dict(source_sha256=ARCHIVE_SHA, style_sha256=STYLE_SHA, strength=STRENGTH,
                    renderer_sha256=CLI_SHAS["5.6.2"], chart_sha256=digest(chart), unique_display_rgb=distinct,
                    operations={"off": off_stamp, "on": on_stamp}, cases=cases,
                    picture=panel(out / "compare.png", boards),
                    passes=sum(row["chart"]["passed"] for row in cases.values()))
    json_to(out / "results.json", json.loads(json.dumps(evidence, sort_keys=True, allow_nan=False)))
    seconds = monotonic() - started
    if seconds > 360:
        raise TimeoutError("Exceeded the pre-registered budget")
    print(f"chart after Filmic: {distinct} colors; {evidence['passes']}/2 cases pass; {seconds:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
