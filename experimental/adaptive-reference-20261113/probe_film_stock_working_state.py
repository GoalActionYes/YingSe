"""Test reference-pair replay in the real working space ahead of Filmic."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from hashlib import file_digest
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from time import monotonic

import numpy as np
from PIL import Image, ImageCms
import tifffile

from probe_darktable_embedded_history_replay import CLI_SHAS, pixels as native_pixels
from probe_film_stock_atlas import ARCHIVE, ARCHIVE_SHA, STRENGTH
from probe_leniwiec_film_stock import NAME, OPERATIONS, RAW_SHAS, STYLE_SHA, insert_style
from probe_leniwiec_paired_replay import BOUNDS, VIEWS
from probe_leniwiec_single_mapper import score
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from spatial_render import finish_spatial


ATLAS = "film-stock-atlas-20261205-a"
ATLAS_SHA = "52c45747115f16bcb4f2cf85a83b2b3c0f63d670877ab7f9ced6a7b1f386e623"
AUTHORED = "leniwiec-single-mapper-20261205-a/native"
RAW = "leniwiec-film-stock-20261205-a/native"
TIFFFILE_SHA = "e37147123c0542d67bc37ba5cdd67e12ea6fbe6e86c52bee037a9eb6a064e5ad"
POWERS = [(r, g, b) for r in range(4) for g in range(4-r) for b in range(4-r-g)]


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def workspace(folder, archive=None):
    folder.mkdir(parents=True)
    for name in ("config", "cache", "temp", "dump"):
        (folder / name).mkdir()
    if archive:
        for name in ("darktablerc", "darktablerc-common", "data.db"):
            shutil.copyfile(archive / "config" / name, folder / "config" / name)
        shutil.copyfile(archive / "library.db", folder / "library.db")


def native(cli, source, place, name, *, styled=True, capture=False, profile="srgb", size=1024):
    output = place / f"{name}.png"
    command = [cli.as_posix(), source.as_posix(), output.as_posix(), "--width", str(size), "--height", str(size),
               "--icc-type", profile, "--library", (place / "library.db").as_posix()]
    if styled:
        command += ["--style", NAME]
    command += ["--core", "--configdir", (place / "config").as_posix(), "--cachedir", (place / "cache").as_posix(),
                "--tmpdir", (place / "temp").as_posix(), "--disable-opencl", "-t", "2", "-d", "pipe",
                "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/png/bpp=8"]
    if capture:
        command += ["--dump-pipe", "filmicrgb", "--dumpdir", (place / "dump").as_posix()]
    log = place / f"{name}.log"
    with log.open("wb") as stream:
        subprocess.run(command, cwd=cli.parent, check=True, timeout=95, stdout=stream,
                       stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    text = log.read_text(encoding="utf-8", errors="replace")
    counts = Counter(re.findall(r"process\s+CPU \[export\]\s+(\w+)(?:\.\d+)?\s+", text))
    if not output.is_file() or not counts:
        raise ValueError(f"Native pipeline output unavailable: {log}")
    return output, counts


def camera_state(cli, base, target, mode, place, expected):
    source, = (base / RAW).glob(f"{target}.*[2g]")
    if digest(source) != RAW_SHAS[target]:
        raise ValueError(f"Changed raw source: {source}")
    archive = (base / ARCHIVE / "native" if mode == "off" else base / AUTHORED) / target
    workspace(place, archive)
    library = place / "library.db"
    with closing(sqlite3.connect(library.as_uri() + "?mode=rw", uri=True)) as db, db:
        saved, = db.execute(
            "SELECT film_rolls.id, film_rolls.folder FROM images "
            "JOIN film_rolls ON film_rolls.id=images.film_id WHERE images.filename=?",
            (source.name,),
        ).fetchall()
        if Path(saved[1]).parts[1:] != source.parent.parts[1:]:
            raise ValueError("The saved RAW points to a different source")
        db.execute("UPDATE film_rolls SET folder=? WHERE id=?", (source.parent.as_posix(), saved[0]))
    image, counts = native(cli, source, place, "native", capture=True)
    if counts["filmicrgb"] != 1 or counts["sigmoid"]:
        raise ValueError(f"Unexpected native tone stages: {counts}")
    if mode == "on":
        if counts["channelmixerrgb"] != 2 or OPERATIONS - counts:
            raise ValueError(f"The full author grade was not verified: {counts}")
    else:
        if counts["channelmixerrgb"] != 1 or counts["grain"]:
            raise ValueError(f"The unedited camera grade changed: {counts}")
    np.testing.assert_array_equal(native_pixels(image), expected)
    stage, = (place / "dump/export").glob("*filmicrgb*in*.pfm")
    return stage, dict(module_counts=dict(counts), stage_sha256=digest(stage),
                       matched_native_pixels=True)


def read_pfm(path):
    with path.open("rb") as stream:
        if stream.readline().strip() != b"PF":
            raise ValueError("Expected an RGB PFM")
        width, height = map(int, stream.readline().split())
        if float(stream.readline()) != -1. or width < 1024 or height < 1024:
            raise ValueError("Unexpected float precision or pre-Filmic dimensions")
        offset = stream.tell()
    if path.stat().st_size != offset + width * height * 3 * 4:
        raise ValueError("Partial float dump")
    return np.memmap(path, dtype="<f4", mode="r", offset=offset, shape=(height, width, 3))[::-1]


def profile_for(cli, base, place, atlas):
    workspace(place)
    chart = base / ATLAS / "chart.exr"
    if digest(chart) != atlas["chart_sha256"]:
        raise ValueError("Frozen calibration chart changed")
    tagged, _ = native(cli, chart, place, "linear-profile", styled=False, profile="lin_rec2020", size=32)
    with Image.open(tagged) as image:
        data = image.info["icc_profile"]
    description = ImageCms.getProfileDescription(ImageCms.getOpenProfile(BytesIO(data))).strip()
    if "2020" not in description:
        raise ValueError(f"Wrong floating TIFF profile: {description}")
    return data, description


def tail(cli, frame, out, profile, style, grain):
    workspace(out)
    path = out / "working-linear.tif"
    if not np.isfinite(frame).all() or frame.dtype != np.float32:
        raise ValueError("Nonfinite or non-float32 working image")
    tifffile.imwrite(path, np.ascontiguousarray(frame), photometric="rgb", iccprofile=profile, metadata=None)
    native(cli, path, out, "bootstrap", styled=False, size=32)
    library = out / "config/data.db"
    insert_style(library, style)
    allowed = ("filmicrgb", "grain") if grain else ("filmicrgb",)
    sql = "DELETE FROM style_items WHERE operation NOT IN (" + ",".join("?" for _ in allowed) + ")"
    with closing(sqlite3.connect(library.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute(sql, allowed)
    native_path, counts = native(cli, path, out, "tail")
    wanted = Counter(colorin=1, colorout=1, finalscale=1, filmicrgb=1, grain=int(grain))
    if counts != +wanted:
        raise ValueError(f"Float replay applied additional adjustments: {counts}")
    return native_pixels(native_path)


def polynomial(rgb, scale):
    channels = np.asarray(rgb.T / scale, dtype=np.float64)
    powers = [[np.ones(len(rgb)), channel, channel * channel, channel ** 3] for channel in channels]
    return np.stack([powers[0][r] * powers[1][g] * powers[2][b] for r, g, b in POWERS], axis=1)


def fit(reference_before, reference_after, target):
    before, after = read_pfm(reference_before), read_pfm(reference_after)
    if before.shape != after.shape:
        raise ValueError("Reference stage positions do not align")
    yi, xi = np.ogrid[:before.shape[0]:8, :before.shape[1]:8]
    train = (yi // 64 + xi // 64) % 2 == 0
    x = before[::8, ::8]
    y = after[::8, ::8]
    scale = max(float(np.quantile(np.abs(x[train]), .99)), .05)
    coefficients, _, rank, _ = np.linalg.lstsq(polynomial(x[train], scale), y[train], rcond=1e-10)
    if rank != len(POWERS) or not np.isfinite(coefficients).all():
        raise ValueError("Unstable native linear fit")
    prediction = polynomial(x[~train], scale) @ coefficients
    result = np.empty(target.shape, dtype=np.float32)
    outside = 0
    for start in range(0, target.shape[0], 64):
        segment = target[start:start+64]
        values = polynomial(segment.reshape(-1, 3), scale) @ coefficients
        outside += int(((values < -.25) | (values > 8)).sum())
        result[start:start+64] = np.clip(values, -.25, 8).reshape(segment.shape)
    return result, dict(reference_linear_mae=float(np.abs(prediction - y[~train]).mean()),
                        sample_count=int(train.sum()), held_count=int((~train).sum()),
                        coefficient_scale=scale, clamped_fraction=outside/result.size)


def guard(actual, expected):
    if actual.shape != expected.shape:
        raise ValueError(f"Wrong output dimensions: {actual.shape}")
    err = np.abs(actual.astype(np.int16) - expected)
    mae, p99 = float(err.mean()), float(np.quantile(err, .99))
    return dict(mae=mae, p99=p99, maximum=int(err.max()), passed=mae <= .5 and p99 <= 2)


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, out)):
        raise ValueError("Use absolute ASCII paths for native execution")
    out.mkdir()
    archive = checked_json(base / ARCHIVE / "results.json", ARCHIVE_SHA)
    atlas = checked_json(base / ATLAS / "results.json", ATLAS_SHA)
    style = base / "leniwiec-film-stock-intake-20261205/creator-style.dtstyle"
    wheel = base / "rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
    for item, identity in ((style, STYLE_SHA), (cli, CLI_SHAS["5.6.2"]), (wheel, TIFFFILE_SHA)):
        if digest(item) != identity:
            raise ValueError(f"Changed dependency: {item.name}")
    profile, description = profile_for(cli, base, out / "profile", atlas)
    order = sorted(BOUNDS, reverse=reverse)
    original, expected, stages, proofs, figures, results = {}, {}, {}, {}, {}, {}
    for target in order:
        source = archive["native"][target]
        original[target] = checked_rgb(base / ARCHIVE / "native" / target / "filmic-base-app.png",
                                       source["base_sha256"])
        native_on = checked_rgb(base / AUTHORED / target / "on-app.png", source["styled_sha256"])
        expected[target] = native_on
        stages[target], proofs[target] = {}, {}
        for mode in sorted(("off", "on"), reverse=reverse):
            path, proof = camera_state(cli, base, target, mode, out / target / f"raw-{mode}",
                                       original[target] if mode == "off" else native_on)
            stages[target][mode], proofs[target][mode] = path, proof
        replay = tail(cli, read_pfm(stages[target]["off"]), out / target / "off-check", profile, style, False)
        proofs[target]["off_replay"] = guard(replay, original[target])
        if not proofs[target]["off_replay"]["passed"]:
            json_to(out / "off-replay-failure.json", proofs)
            raise ValueError(f"Working space identity did not survive: {target}")

    candidates = {}
    for target in order:
        reference, = (name for name in order if name != target)
        linear, coefficients = fit(stages[reference]["off"], stages[reference]["on"], read_pfm(stages[target]["off"]))
        replay = tail(cli, linear, out / target / "candidate", profile, style, True)
        output = finish_spatial(original[target], replay, STRENGTH)
        off = original[target]
        images = {"off": off, "on": output}
        candidates[target] = images
        proofs[target]["fit"] = coefficients
        proofs[target]["outputs"] = {state: save(out / target / f"{state}.png", frame)
                                      for state, frame in images.items()}

    for target in sorted(order):
        truth = finish_spatial(original[target], expected[target], STRENGTH)
        exact = tail(cli, read_pfm(stages[target]["on"]), out / target / "author-control", profile, style, True)
        proofs[target]["on_replay"] = guard(exact, expected[target])
        areas = areas_for(original[target], BOUNDS[target])
        masks = {zone: areas[zone] for zone in VIEWS}
        results[target] = score(original[target], truth, candidates[target], masks, proofs[target]["on_replay"]["passed"])
        old = archive["cases"][target]["outputs"]["paired"]["on"]
        input_atlas = atlas["cases"][target]["png"]["on"]
        figures[target] = {
            "original": original[target],
            "after-display fit": checked_rgb(base / ARCHIVE / "paired" / f"{target}-paired-on.png", old),
            "atlas": checked_rgb(base / ATLAS / f"{target}-on.png", input_atlas),
            "before-display fit": candidates[target]["on"],
            "expected": truth,
        }
    evidence = dict(archive_sha256=ARCHIVE_SHA, atlas_sha256=ATLAS_SHA, tifffile_sha256=TIFFFILE_SHA,
                    renderer_sha256=CLI_SHAS["5.6.2"], style_sha256=STYLE_SHA, working_profile=description,
                    strength=STRENGTH, native=proofs, results=results,
                    passes=sum(report["passed"] for report in results.values()),
                    panel_sha256=panel(out / "compare.png", figures))
    json_to(out / "results.json", json.loads(json.dumps(evidence, sort_keys=True, allow_nan=False)))
    elapsed = monotonic() - start
    if elapsed > 360:
        raise TimeoutError("Exceeded runtime budget")
    print(f"{evidence['passes']}/2 complete passes after linear replay; {elapsed:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
