"""Measure cross-scene replay of one isolated edit in the native working space."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from time import monotonic
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
import tifffile

from probe_commons_authored_portrait_replay import regions
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_darktable_info_balance import output_metrics
from probe_film_stock_working_state import digest, guard, read_pfm, workspace
from probe_target_mirror_chroma import checked_json, checked_rgb, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from segment import Segmenter
from spatial_render import finish_spatial


ARCHIVE = "darktable-info-balance-20261205-b"
ARCHIVE_SHA = "b48676082ed12c080be59ad403d1c62f8869adfbf3eb87de03fc255fd4612019"
PROFILE_PATH = "film-stock-working-state-20261205-frozen-b/profile/linear-profile.png"
PROFILE_SHA = "accd4c4726edf30bbdd520a2f5275999c242ac50e6206ae4d0447ba064064050"
PROTOCOL = Path(__file__).with_name("native-balance-transfer-protocol.md")
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DT = "http://darktable.sf.net/"
GRID = 33
MIN_TOTAL = 1e-5


def native(cli, source, settings, where, stage=None, *, limit=1024, bit_depth=8):
    workspace(where)
    xmp = where / "settings.xmp"
    xmp.write_bytes(settings)
    output = where / "native.png"
    library = where / "library.db"
    args = [cli.as_posix(), source.as_posix(), xmp.as_posix(), output.as_posix(), "--width", str(limit), "--height", str(limit),
            "--hq", "true", "--apply-custom-presets", "false", "--icc-type", "srgb",
            "--core", "--configdir", (where / "config").as_posix(), "--cachedir", (where / "cache").as_posix(),
            "--tmpdir", (where / "temp").as_posix(), "--library", library.as_posix(), "--disable-opencl", "-t", "2",
            "-d", "pipe", "--conf", "write_sidecar_files=never", "--conf", f"plugins/imageio/format/png/bpp={bit_depth}"]
    if stage:
        args.extend(("--dump-pipe", stage, "--dumpdir", (where / "dump").as_posix()))
    log = where / "cli.log"
    with log.open("wb") as stream:
        subprocess.run(args, cwd=cli.parent, check=True, timeout=110, stdout=stream,
                       stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    return read_native(where, bit_depth=bit_depth)


def read_native(where, *, bit_depth=8):
    output = where / "native.png"
    log = where / "cli.log"
    counts = Counter(re.findall(r"process\s+CPU \[export\]\s+(\w+)(?:\.\d+)?\s+", log.read_text(
        encoding="utf-8", errors="replace")))
    if not counts or not output.exists():
        raise ValueError(f"Native output unavailable: {log}")
    if bit_depth == 8:
        return pixels(output), counts
    import cv2

    decoded = cv2.imdecode(np.fromfile(output, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if decoded is None or decoded.dtype != np.uint16 or decoded.ndim != 3 or decoded.shape[2] not in (3, 4):
        raise ValueError(f"Expected a 16-bit color PNG: {output}")
    return decoded[..., 2::-1], counts


def tail_settings(library, operations, original):
    with closing(sqlite3.connect(library)) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM history ORDER BY num")
        selected = {row["operation"]: dict(row) for row in cursor if row["operation"] in operations}
    if set(selected) != set(operations) or any(not row["enabled"] for row in selected.values()):
        raise ValueError(f"Missing active downstream settings in {library.name}: {list(selected)}")
    orig = ET.fromstring(original)
    order, = [item.get(f"{{{DT}}}iop_order_version") for item in orig.iter()
              if item.get(f"{{{DT}}}iop_order_version") is not None]
    ET.register_namespace("rdf", RDF)
    ET.register_namespace("darktable", DT)
    xmp_namespace = "adobe:ns:meta/"
    ET.register_namespace("x", xmp_namespace)
    wrapper = ET.Element(f"{{{xmp_namespace}}}xmpmeta")
    root = ET.SubElement(wrapper, f"{{{RDF}}}RDF")
    description = ET.SubElement(root, f"{{{RDF}}}Description", {
        f"{{{RDF}}}about": "", f"{{{DT}}}history_end": str(len(selected)), f"{{{DT}}}xmp_version": "5",
        f"{{{DT}}}iop_order_version": order,
    })
    history = ET.SubElement(ET.SubElement(description, f"{{{DT}}}history"), f"{{{RDF}}}Seq")
    for index, key in enumerate(operations):
        row = selected[key]
        attributes = dict(num=str(index), operation=key, modversion=str(row["module"]), enabled="1",
                          params=bytes(row["op_params"]).hex(), blendop_version=str(row["blendop_version"]),
                          blendop_params=bytes(row["blendop_params"]).hex(), multi_priority="0",
                          multi_name=row.get("multi_name") or "")
        ET.SubElement(history, f"{{{RDF}}}li", {f"{{{DT}}}{k}": v for k, v in attributes.items()})
    return ET.tostring(wrapper, encoding="utf-8", xml_declaration=True)


def capture(base, cli, archive, receipt, out, reverse):
    sources = {
        "olympus": ("olympus-own-off", "olympus-own-on", "agx",
                    archive / "raw/olympus/darktable.info sample - 09.ORF", ()),
        "sony": ("sony-own-off", "sony-cross-on", "agx", archive / "raw/sony/DSC02775.ARW", ("watermark",)),
        "portrait": ("portrait-cross-off", "portrait-cross-on", "sigmoid",
                     base / "pixls-creator-gold200-source-a/home.ARW", ()),
    }
    shots, results = {}, {}
    phases = [(name, index, role) for name, (off, on, _, _, _) in sources.items()
              for index, role in enumerate((off, on))]
    for name, index, role in phases[::(-1 if reverse else 1)]:
        stage, raw, downstream = sources[name][2:]
        hash_expected = receipt["home"] if name == "portrait" else receipt["media"][name]["raw_sha256"]
        if digest(raw) != hash_expected:
            raise ValueError(f"Changed raw input: {name}")
        prior = receipt["native"][role]
        xmp = archive / "native" / role / "settings.xmp"
        if digest(xmp) != prior["settings_sha256"]:
            raise ValueError(f"Changed archived settings: {role}")
        settings = xmp.read_bytes()
        place = out / "capture" / role
        if (place / "native.png").is_file():
            if digest(place / "settings.xmp") != prior["settings_sha256"]:
                raise ValueError("Capture settings changed on resume")
            frame, counts = read_native(place)
        else:
            frame, counts = native(cli, raw, settings, place, stage)
        expected = checked_rgb(archive / "native" / f"{role}.png", prior["png_sha256"])
        np.testing.assert_array_equal(frame, expected)
        if counts[stage] != 1 or counts["colorbalancergb"] != index:
            raise ValueError(f"Unexpected active signal: {role}")
        files = [p for p in (place / "dump/export").glob("*in*.pfm") if stage in p.name]
        stage_in, = files
        shots.setdefault(name, {})[index] = (stage_in, frame)
        if name != "olympus":
            tail = tail_settings(place / "library.db", (stage, *downstream), settings)
            if "tail" in shots[name] and shots[name]["tail"] != tail:
                raise ValueError(f"Downstream settings changed between states: {name}")
            shots[name]["tail"] = tail
        results[role] = dict(stage=stage, stage_sha256=digest(stage_in), frame_sha256=prior["png_sha256"],
                             shape=list(read_pfm(stage_in).shape), stages=dict(counts))
        print(f"Captured {role}, {stage}", flush=True)
    return shots, results


def display(cli, frame, profile, settings, where, *, limit=1024, bit_depth=8):
    where.parent.mkdir(parents=True, exist_ok=True)
    inputs = where.parent / (where.name + "-linear.tif")
    tifffile.imwrite(inputs, np.ascontiguousarray(frame), photometric="rgb", iccprofile=profile, metadata=None)
    picture, counts = native(cli, inputs, settings, where, limit=limit, bit_depth=bit_depth)
    if counts["agx"] + counts["sigmoid"] != 1 or counts["colorbalancergb"]:
        raise ValueError(f"Unexpected downstream modules: {counts}")
    return picture.copy(), dict(counts)


def features(pixels):
    amount = pixels.sum(axis=-1)
    safe = np.maximum(amount, MIN_TOTAL)
    return np.stack((np.log2(safe) * .25, pixels[..., 0] / safe, pixels[..., 2] / safe), axis=-1), amount


def fitted_field(before, after):
    if before.shape != after.shape:
        raise ValueError("The reference working states must share coordinates")
    left, left_sum = features(before[::8, ::8])
    right, right_sum = features(after[::8, ::8])
    rows, cols = np.indices(left_sum.shape)
    train = (rows // 8 + cols // 8) % 2 == 0
    valid = (left_sum >= MIN_TOTAL) & (right_sum >= MIN_TOTAL)
    source = left[valid & train]
    residual = (right - left)[valid & train]
    low, high = source.min(axis=0), source.max(axis=0)
    if len(source) < 64 or np.any(high - low <= 1e-5):
        raise ValueError("Reference has too little working-space coverage")
    axes = [np.linspace(low[k], high[k], GRID) for k in range(3)]
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    distance, index = cKDTree(source).query(grid.reshape(-1, 3), k=8, workers=2)
    weights = 1 / np.maximum(distance, 1e-5)**2
    interpolated = np.sum(residual[index] * weights[..., None], axis=1) / weights.sum(axis=1, keepdims=True)
    predicted = interpolated.reshape(GRID, GRID, GRID, 3)
    model = (low, high, predicted.astype(np.float32))
    holdout, _ = apply_field(left[valid & ~train], model)
    error = np.abs(holdout - (right-left)[valid & ~train]).mean(axis=0)
    return model, dict(training_samples=int(len(source)), validation_samples=int(len(holdout)),
                       validation_component_mae=error.tolist(), min_feature=low.tolist(), max_feature=high.tolist())


def apply_field(coordinates, model):
    low, high, grid = model
    scaled = (coordinates - low) / (high - low) * (GRID - 1)
    outside = int(np.any((scaled < 0) | (scaled > GRID - 1), axis=-1).sum())
    axes = np.clip(scaled, 0, GRID - 1).T
    shifts = np.stack([map_coordinates(grid[..., c], axes, order=1, mode="nearest") for c in range(3)], axis=-1)
    return shifts, outside


def transform_working(frame, model):
    output = np.empty(frame.shape, dtype=np.float32)
    outside, unchanged = 0, 0
    for top in range(0, len(frame), 64):
        band = frame[top:top+64]
        shape = band.shape
        flattened = band.reshape(-1, 3)
        coordinates, amount = features(flattened)
        valid = amount >= MIN_TOTAL
        shift, count = apply_field(coordinates[valid], model)
        values = coordinates[valid] + shift
        r, b = values[:, 1:].T
        shares = np.column_stack((r, 1-r-b, b))
        adjusted = shares * np.exp2(values[:, :1] * 4)
        result = flattened.copy()
        result[valid] = adjusted
        output[top:top+64] = result.reshape(shape)
        outside += count
        unchanged += int((~valid).sum())
    if not np.isfinite(output).all():
        raise ValueError("Working transform produced invalid values")
    return output, dict(outside_grid=outside, zero_total_unchanged=unchanged, pixels=frame.shape[0]*frame.shape[1])


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Expected absolute ASCII CLI paths")
    if digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Wrong darktable version")
    archive = base / ARCHIVE
    receipt = checked_json(archive / "results.json", ARCHIVE_SHA)
    with Image.open(base / PROFILE_PATH) as img:
        profile = img.info["icc_profile"]
    if sha256(profile).hexdigest() != PROFILE_SHA:
        raise ValueError("Wrong linear ICC")
    out.mkdir(exist_ok=True)
    shots, captured = capture(base, cli, archive, receipt, out, reverse)
    source = shots["olympus"]
    model, model_receipt = fitted_field(*(read_pfm(source[i][0]) for i in (0, 1)))
    control, results, boards = {}, {}, {}
    segmenter = Segmenter()
    try:
        for name in ("sony", "portrait")[::(-1 if reverse else 1)]:
            target = shots[name]
            original, raw_edited = (target[i][1] for i in (0, 1))
            directory = out / "downstream" / name
            control[name] = {}
            for index in (0, 1)[::(-1 if reverse else 1)]:
                restored, counts = display(cli, read_pfm(target[index][0]), profile, target["tail"],
                                           directory / f"control-{index}")
                control[name][str(index)] = dict(guard(restored, target[index][1]), counts=counts)
            cand, diagnostic = transform_working(read_pfm(target[0][0]), model)
            candidate, counts = display(cli, cand, profile, target["tail"], directory / "candidate")
            expected = finish_spatial(original, raw_edited, STRENGTH)
            candidate = finish_spatial(original, candidate, STRENGTH)
            mask = {k: v for k, v in regions(segmenter, original).items() if k in ("whole", "face", "pale")}
            compared = output_metrics(original, expected, {"off": original, "on": candidate}, mask)
            admitted = all(v["mae"] <= .5 and v["p99"] <= 2 for v in control[name].values())
            results[name] = dict(admitted=admitted, score=compared, diagnostic=diagnostic, counts=counts,
                                 candidate_sha=save(out / f"{name}-candidate.png", candidate))
            boards[name] = {"target": original, "native expected": expected, "from working reference": candidate}
            print(name, "guard", admitted, "pass", compared["joint"], flush=True)
    finally:
        segmenter.close()
    panel(out / "compare.png", dict(sorted(boards.items())))
    report = dict(capture=captured, control=control, results=results, field=model_receipt,
                  archive=ARCHIVE_SHA, profile=PROFILE_SHA, cli=CLI_SHAS["5.6.2"],
                  protocol=digest(PROTOCOL), code=digest(Path(__file__)))
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if monotonic() - start > 480:
        raise TimeoutError("Exceeded the preregistered time cap")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.cli, args.out, args.reverse)
