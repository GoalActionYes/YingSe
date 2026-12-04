"""Measure where a matched-colour RAW detail reading survives sampling and encoding."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw
import rawpy


SOURCE_SHA = "fd0f302e257e80e3bb1389261a7dadff881133c24c384ffe44448df4e0ff07d2"
REGION_SHA = "1d4cf4f718f20e589d33b7e27511289a1ed5062582487da9a42fedbfedb55d3a"
REGIONS = Path(__file__).with_name("mit-raw-crossed-opposed-regions.json")
PROTOCOL = Path(__file__).with_name("raw-detail-camera-stage-protocol.md")
STAGES = ("native", "half", "rgb8", "jpeg85")
TILE = 32


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked(path, stamp):
    if digest(path) != stamp:
        raise ValueError(f"Changed research input: {path.name}")
    return json.loads(path.read_bytes())


def read_sensor(directory, row):
    path = directory / row["file"]
    if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
        raise ValueError(f"Unexpected sensor file: {path.name}")
    with rawpy.imread(str(path)) as source:
        cfa = source.raw_image_visible
        pattern = source.raw_pattern.tolist()
        if not (cfa.shape == (4024, 6024) and source.sizes.flip == 0 and pattern == [[0, 1], [3, 2]]
                and source.black_level_per_channel == [512] * 4 and source.white_level == 16383
                and list(source.camera_whitebalance) == [2980, 1024, 1584, 1024]):
            raise ValueError("Unexpected fixed camera decoding")
        red, green1, green2, blue = [cfa[y::2, x::2].astype(np.float32)
                                     for y, x in ((0, 0), (0, 1), (1, 0), (1, 1))]
        proxy = np.stack((red, (green1 + green2) / 2, blue), axis=-1)
    proxy -= 512
    proxy *= np.array([2980, 1024, 1584], np.float32) / (1024 * (16383 - 512))
    return proxy


def tiled(frame, box):
    height, width = frame.shape[:2]
    left, top, right, bottom = np.rint(np.array(box) * [width/1024, height/683, width/1024, height/683]).astype(int).tolist()
    count_y, count_x = (bottom - top) // TILE, (right - left) // TILE
    crop = frame[top:top+count_y*TILE, left:left+count_x*TILE]
    chunks = crop.reshape(count_y, TILE, count_x, TILE, 3).transpose(0, 2, 1, 3, 4)
    return chunks.reshape(-1, TILE, TILE, 3).astype(np.float64), [left, top, count_x, count_y]


def flat_support(tiles, means):
    greens = tiles[..., 1].reshape(-1, 4, 8, 4, 8).mean(axis=(2, 4))
    tone = ((means >= .01) & (means <= .67)).all(axis=1)
    exposed = ((tiles >= .002) & (tiles <= .97)).mean(axis=(1, 2, 3)) >= .99
    uniform = np.ptp(greens, axis=(1, 2)) <= .10 * means[:, 1]
    return tone & exposed & uniform


def score(tiles):
    high = ((tiles[:, ::2, ::2] - tiles[:, ::2, 1::2]) - (tiles[:, 1::2, ::2] - tiles[:, 1::2, 1::2]))
    means = tiles.mean(axis=(1, 2))
    energy = np.mean(high**2, axis=(1, 2))
    usable = (means[:, (0, 2)] > 0).all(axis=1) & (energy[:, (0, 2)] > 1e-14).all(axis=1)
    result = np.full(len(tiles), np.nan)
    red, blue = (energy[usable][:, (0, 2)] / means[usable][:, (0, 2)]).T
    result[usable] = np.log(red / blue)
    return result


def half(tiles):
    count, height, width, _ = tiles.shape
    return tiles.reshape(count, height//2, 2, width//2, 2, 3).mean(axis=(2, 4))


def encode(values):
    bounded = np.clip(values, 0, 1)
    signal = np.where(bounded <= .0031308, 12.92 * bounded, 1.055 * np.power(bounded, 1/2.4) - .055)
    return np.rint(signal * 255).astype(np.uint8)


def inverse_display(pixels):
    srgb = np.asarray(pixels, dtype=np.float64) / 255
    return np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055)**2.4)


def jpeg_pixels(codes):
    restored = []
    for tile in codes:
        file = BytesIO()
        Image.fromarray(tile).save(file, format="JPEG", quality=85, subsampling=2, optimize=False)
        with Image.open(file) as decoded:
            restored.append(np.asarray(decoded.convert("RGB")))
    return np.asarray(restored, dtype=np.uint8).reshape(codes.shape)


def stages(tiles):
    reduced = half(tiles)
    codes = encode(reduced)
    jpeg = jpeg_pixels(codes)
    return dict(zip(STAGES, (tiles, reduced, inverse_display(codes), inverse_display(jpeg)), strict=True)), jpeg


def round_list(values):
    return [round(float(v), 8) if np.isfinite(v) else None for v in values]


def summarize(real, digital, signs):
    real_score, digital_score = score(real), score(digital)
    directional = signs * (digital_score - real_score)
    supported = np.isfinite(directional)
    counts = int(supported.sum())
    positive = float((directional[supported] > 0).mean()) if counts else None
    median = float(np.median(directional[supported])) if counts else None
    real_codes, digital_codes = [encode(view).astype(np.float64) for view in (real, digital)]
    colors = np.abs(real_codes.mean(axis=(1, 2)) - digital_codes.mean(axis=(1, 2))).mean(axis=1)
    color_error = float(colors.mean()) if len(colors) else None
    passed = counts >= 8 and positive >= .75 and median >= .10 and color_error <= 1
    return dict(usable=counts, positive_fraction=positive, signed_median=median, equal_rgb8_mae=color_error,
                real_endpoints=int(((real <= 0) | (real >= 1)).sum()),
                digital_endpoints=int(((digital <= 0) | (digital >= 1)).sum()), passed=passed,
                signed_by_tile=round_list(directional), equal_color_by_tile=round_list(colors))


def controls():
    rng = np.random.default_rng(8164)
    levels = np.array([600, 800, 1000])
    gain = np.array([1.6, 1., .7])
    raw = rng.poisson(levels, (64, 32, 32, 3)) / 8192
    real = rng.poisson(levels * gain, raw.shape) / 8192
    means = real.mean(axis=(1, 2)) / raw.mean(axis=(1, 2))
    measured = summarize(real, raw * means[:, None, None, :], np.ones(len(raw)))
    if measured["signed_median"] < .45 or not measured["passed"] or np.isfinite(score(np.ones((1,32,32,3))*.25)).any():
        raise ValueError("Failed simulated controls")
    return measured


def comparison(path, real, digital):
    height = 16 * 4
    board = Image.new("RGB", (max(len(real), 1) * height, 24 + 2 * height), "#23272e")
    names = ("Actual lighting", "Matched digital gain")
    draw = ImageDraw.Draw(board)
    if len(real):
        for y, (name, tiles) in enumerate(zip(names, (real, digital), strict=True)):
            top = y * (height + 12)
            draw.text((2, top), name, fill="white")
            for index, tile in enumerate(tiles):
                panel = Image.fromarray(tile).resize((height, height), Image.Resampling.NEAREST)
                board.paste(panel, (height * index, top + 12))
    else:
        draw.text((2, 2), "No support", fill="white")
    board.save(path)
    return digest(path)


def compare(out, name, base, captured, box):
    first, geometry = tiled(base, box)
    second, check_geometry = tiled(captured, box)
    if geometry != check_geometry:
        raise ValueError("Changed frame geometry")
    a, b = (view.mean(axis=(1, 2)) for view in (first, second))
    flat = flat_support(first, a) & flat_support(second, b)
    gains = b[flat] / a[flat]
    directions = np.log(gains[:, 0] / gains[:, 2])
    admitted = np.abs(directions) >= .12
    index = np.flatnonzero(flat)[admitted]
    digital = first[index] * gains[admitted, None, None, :]
    actual = second[index]
    np.testing.assert_allclose(digital.mean((1, 2)), actual.mean((1, 2)), rtol=0, atol=1e-12)
    actual_stages, actual_jpeg = stages(actual)
    digital_stages, digital_jpeg = stages(digital)
    readings = {stage: summarize(actual_stages[stage], digital_stages[stage], np.sign(directions[admitted]))
                for stage in STAGES}
    folder = out / name
    folder.mkdir(parents=True)
    if len(actual_jpeg):
        for label, decoded in (("captured", actual_jpeg), ("digital", digital_jpeg)):
            Image.fromarray(np.concatenate(decoded, axis=1)).save(folder / f"{label}.png")
    board = comparison(folder / "compare.png", actual_jpeg, digital_jpeg)
    return dict(sensor_bounds=geometry, flat_tiles=int(flat.sum()), retained_indices=index.tolist(),
                gain_ratio_log=round_list(directions[admitted]), stages=readings, board=board)


def run(base, out, reverse):
    started = monotonic()
    if rawpy.__version__ != "0.28.0":
        raise ValueError("Unexpected RawPy version")
    source = base / "mit-raw-crossed-opposed-source-a"
    source_rows = {row["key"]: row for row in checked(source / "sources.json", SOURCE_SHA)}
    regions = checked(REGIONS, REGION_SHA)
    control = controls()
    out.mkdir()
    results = {}
    for scene, walls in sorted(regions.items(), reverse=reverse):
        first, second = (read_sensor(source, source_rows[f"{scene}-{key}"]) for key in ("0", "4"))
        for wall, boxes in sorted(walls.items(), reverse=reverse):
            box, = boxes
            name = f"{scene}/{wall}"
            results[name] = compare(out, name, first, second, box)
        del first, second
    elapsed = monotonic() - started
    if elapsed > 180:
        raise TimeoutError("Exceeded frozen raw-detail budget")
    passed = {stage: sum(item["stages"][stage]["passed"] for item in results.values()) for stage in STAGES}
    data = dict(source_sha256=SOURCE_SHA, region_sha256=REGION_SHA, script_sha256=digest(Path(__file__)),
                protocol_sha256=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                camera_file_hashes={k: v["sha256"] for k, v in source_rows.items()},
                rawpy=rawpy.__version__, libraw=list(rawpy.libraw_version), synthetic=control,
                stages_passing=passed, regions=results)
    (out / "results.json").write_bytes((json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode())
    print(f"Per-stage pass counts {passed}. Time {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
