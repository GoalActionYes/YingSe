"""Build aligned lighting-vs-digital-edit controls from public Light Stage demo samples."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct
import time
from zipfile import ZipFile
import zlib

import numpy as np
from PIL import Image


SAMPLES = ("emily", "paul")


def member(root, name):
    with ZipFile(root / f"{name}.zip-tail") as archive:
        info = archive.getinfo(f"faces/{name}/level0.map")
    raw = (root / f"{name}.member").read_bytes()
    assert raw[:4] == b"PK\x03\x04"
    method, = struct.unpack_from("<H", raw, 8)
    filename_size, extra_size = struct.unpack_from("<HH", raw, 26)
    assert method == 8 and raw[30:30 + filename_size].decode("ascii") == info.filename
    start = 30 + filename_size + extra_size
    assert len(raw) >= start + info.compress_size
    decoded = zlib.decompress(raw[start:start + info.compress_size], -15)
    assert len(decoded) == info.file_size and zlib.crc32(decoded) == info.CRC
    return decoded


def encode_light(light):
    height, width, _ = light.shape
    ix = np.arange(8)
    basis = np.cos(np.pi * (ix[:, None] + .5) * ix[None, :] / 8) / 2
    basis[:, 0] /= np.sqrt(2)
    positions = sorted(np.ndindex(8, 8), key=lambda xy: (sum(xy), xy[0] * (1 if sum(xy) % 2 else -1)))
    packed = []
    for y in range(0, height, 8):
        for x in range(0, width, 8):
            block = light[y:y+8, x:x+8]
            coeff = np.einsum("yxk,ya,xb->abk", block, basis, basis)
            packed.extend(coeff[i, j] for i, j in positions)
    for dc_count, position in enumerate(range(64, len(packed), 64), start=1):
        packed[dc_count], packed[position] = packed[position], packed[dc_count]
    return np.stack(packed)


def measurement(payload):
    width, height, cols, rows, packed_size = struct.unpack_from("<5I", payload)
    assert width % 8 == height % 8 == 0 and 0 < width * height <= 4096
    pixels = rows * cols
    channels = pixels * 3
    assert 0 < rows * cols <= 65536 and 20 + channels * 4 + packed_size == len(payload)
    offsets = np.frombuffer(payload, "<i4", channels, 20)
    stream = memoryview(payload)[20 + channels * 4:]
    signed = np.frombuffer(stream, np.int8)

    phi = np.pi * (np.arange(height) + .5) / height
    theta = 2 * np.pi * (np.arange(width) + .5) / width
    differential = np.sin(phi)[:, None, None] * np.ones((1, width, 3))
    left = np.sin(phi)[:, None] * np.cos(theta)[None, :]
    color = np.array([.31, .06, -.20])
    lights = [differential, differential * (1 + left[..., None] * color),
              differential * (1 - left[..., None] * color)]
    weights = np.stack([encode_light(light) for light in lights], axis=-1)
    size = width * height
    dcs = size // 64

    starts = sorted(set(map(int, offsets[offsets >= 0])))
    ends = dict(zip(starts, starts[1:] + [len(stream)], strict=True))
    energy = np.zeros((channels, len(lights)))
    for channel, pointer in enumerate(offsets):
        if pointer == -1:
            continue
        boundary = ends[pointer]
        assert 0 <= pointer <= boundary - dcs
        plane = weights[:, channel // pixels]
        energy[channel] = np.asarray(stream[pointer:pointer + dcs]) @ plane[:dcs]
        pointer += dcs
        pos = dcs
        while pos < size:
            assert pointer < boundary
            count = stream[pointer]
            pointer += 1
            stop = pos + count
            assert stop <= size and pointer + count <= boundary
            energy[channel] += signed[pointer:pointer + count] @ plane[pos:stop]
            pointer += count
            pos = stop
            if pos < size:
                assert pointer < boundary
                skip = stream[pointer]
                pointer += 1
                assert count or skip
                pos += skip
        assert pos >= size
    image = energy.reshape(3, rows, cols, -1).transpose(1, 2, 0, 3)[::-1]
    return np.maximum(image, 0.0), (width, height)


def display(linear):
    linear = np.clip(linear, 0, 1)
    rgb = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055)
    return np.rint(rgb * 255).astype(np.uint8)


def run(source, out, reverse):
    out.mkdir()
    reports, strips = {}, {}
    for name in sorted(SAMPLES, reverse=reverse):
        payload = member(source, name)
        energy, angles = measurement(payload)
        base, left, right = np.moveaxis(energy, -1, 0)
        base_max = np.quantile(base[base > 0], .995)
        norm = .70 / base_max
        magnitude = base.mean(axis=2)
        yy, xx = np.indices(magnitude.shape)
        box = ((yy > magnitude.shape[0] * .28) & (yy < magnitude.shape[0] * .64) &
               (xx > magnitude.shape[1] * .24) & (xx < magnitude.shape[1] * .76))
        face = box & (magnitude > np.max(magnitude) * .18)
        areas = [face & (xx < magnitude.shape[1] * .5), face & (xx >= magnitude.shape[1] * .5)]
        assert all(np.count_nonzero(area) >= 80 for area in areas), f"Face support too small: {name}"
        imgs = {"white": display(base * norm)}
        rows = {}
        for direction, optical in (("a", left), ("b", right)):
            ratios = optical[face].mean(axis=0) / base[face].mean(axis=0)
            physical = display(optical * norm)
            digital = display(base * ratios * norm)
            imgs.update({f"light-{direction}": physical, f"digital-{direction}": digital})
            difference = physical.astype(np.int16) - digital
            rows[direction] = {"digital_gains_linear": ratios.tolist(),
                               "physical_digital_mae": [float(np.abs(difference[area]).mean()) for area in areas],
                               "mean_red_minus_blue_residual": [float((difference[..., 0] - difference[..., 2])[area].mean())
                                                               for area in areas]}
        files = {}
        for label, img in imgs.items():
            file = out / f"{name}-{label}.png"
            Image.fromarray(img).save(file)
            files[label] = sha256(file.read_bytes()).hexdigest()
        strips[name] = np.concatenate(tuple(imgs.values()), axis=1)
        reports[name] = {"lighting_grid": angles, "image_shape": base.shape, "face_counts": [int(area.sum()) for area in areas],
                         "map_sha256": sha256(payload).hexdigest(), "output_png": files, "scores": rows}
    widths = [img.shape[1] for img in strips.values()]
    board = np.concatenate([np.pad(img, ((0, 0), (0, max(widths) - img.shape[1]), (0, 0)))
                            for _, img in sorted(strips.items())])
    Image.fromarray(board).save(out / "compare.png")
    (out / "evidence.json").write_text(json.dumps(reports, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    start = time.monotonic()
    run(args.source, args.output, args.reverse)
    print(f"{time.monotonic() - start:.2f} seconds")
