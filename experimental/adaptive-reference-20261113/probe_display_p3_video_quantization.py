"""Separate workbench RGB8 quantization from Display P3 gamut conversion."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_display_p3_video import CASES, digest, encode, ffmpeg_run, metrics, read_rgb, rgb_to_xyz
from reference_color_app import media


PROTOCOL = Path(__file__).with_name("display-p3-video-quantization-protocol.md")
COLOR_FILTER = "zscale=primaries=bt709:transfer=iec61966-2-1:matrix=gbr:range=full"
PRIMARIES = {
    "srgb": ((.64, .33), (.30, .60), (.15, .06)),
    "p3": ((.68, .32), (.265, .69), (.15, .06)),
}
RGB_TO_XYZ = {key: rgb_to_xyz(value) for key, value in PRIMARIES.items()}


def rgb_frame(ffmpeg, path, shape, video_filter, *, export_decode=False):
    h, w = shape[:2]
    filters = ["fps=30"] if export_decode else [r"select=eq(n\,4)"]
    if video_filter:
        filters.append(video_filter)
    if export_decode:
        filters.append(f"scale={w}:{h}")
    raw = ffmpeg_run(ffmpeg, ["-i", path, "-an", "-vf", ",".join(filters), "-frames:v",
                              "5" if export_decode else "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
    return np.frombuffer(raw, np.uint8).reshape(-1, *shape)[-1]


def independent_frame(ffmpeg, path, shape, space):
    raw = ffmpeg_run(ffmpeg, ["-i", path, "-an", "-frames:v", "1",
                              "-pix_fmt", "gbrp10le", "-f", "rawvideo", "pipe:1"])
    color = np.frombuffer(raw, "<u2").reshape(3, *shape[:2])[[2, 0, 1]].transpose(1, 2, 0) / 1023
    linear = np.where(color <= .04045, color / 12.92, ((color + .055) / 1.055) ** 2.4)
    transform = np.linalg.solve(RGB_TO_XYZ["srgb"], RGB_TO_XYZ[space])
    converted = np.clip(linear @ transform.T, 0, 1)
    srgb = np.where(converted <= .0031308, converted * 12.92, 1.055 * converted ** (1 / 2.4) - .055)
    return np.rint(srgb * 255).astype(np.uint8)


def verify_pair(ffmpeg, paths, original, boxes, archived=None):
    shape = original.shape
    outputs = {
        "existing_srgb": rgb_frame(ffmpeg, paths["srgb"], shape, None),
        "existing_p3": rgb_frame(ffmpeg, paths["p3"], shape, COLOR_FILTER + ",format=gbrp10le"),
        "direct_srgb": rgb_frame(ffmpeg, paths["srgb"], shape, COLOR_FILTER + ",format=gbrp"),
        "direct_p3": rgb_frame(ffmpeg, paths["p3"], shape, COLOR_FILTER + ",format=gbrp"),
    }
    if archived is not None:
        for label, expected in archived.items():
            np.testing.assert_array_equal(outputs[label], expected)
    replays = {}
    for space in PRIMARIES:
        reference = independent_frame(ffmpeg, paths[space], shape, space)
        outputs["independent_" + space] = reference
        direct = COLOR_FILTER + ",format=gbrp"
        replays[space] = np.array_equal(outputs["direct_" + space],
                                        rgb_frame(ffmpeg, paths[space], shape, direct, export_decode=True))
    reports = {
        "current_pair": metrics(outputs["existing_srgb"], outputs["existing_p3"], boxes),
        "direct_p3_vs_current_srgb": metrics(outputs["existing_srgb"], outputs["direct_p3"], boxes),
        "direct_pair": metrics(outputs["direct_srgb"], outputs["direct_p3"], boxes),
        "vs_original": {name: metrics(frame, original, boxes) for name, frame in outputs.items()},
        "vs_independent": {name: metrics(frame, outputs["independent_" + name.split("_")[1]], boxes)
                           for name, frame in outputs.items() if not name.startswith("independent_")},
        "direct_preview_equal_to_video_decoder": replays,
    }
    tolerance = reports["current_pair"]
    candidate = reports["direct_p3_vs_current_srgb"]
    reports["moves_to_export_test"] = (candidate["all"] < tolerance["all"] and
                                        all(candidate[cheek] <= tolerance[cheek] for cheek in
                                            ("left_cheek", "right_cheek")) and replays["p3"])
    return reports, outputs


def synthetic():
    gradient = np.tile(np.arange(256, dtype=np.uint8), (64, 1))
    low = gradient // 8
    warm = np.stack((gradient, np.roll(gradient, 27, axis=1), np.roll(gradient, 49, axis=1)), axis=-1)
    return np.concatenate((np.repeat(gradient[:, :, None], 3, axis=2), np.repeat(low[:, :, None], 3, axis=2), warm))


def run(base, out, reverse):
    started = monotonic()
    fixtures = base / "display-p3-video-20261207-controls"
    archived = base / "display-p3-video-20261207-native-depth"
    manifest = fixtures / "inputs.json"
    recorded = json.loads(manifest.read_bytes())
    out.mkdir()
    ffmpeg = media.ffmpeg_path()
    results = {}
    for name in sorted(CASES, reverse=reverse):
        folder, name_original, boxes = CASES[name]
        original = base / folder / name_original
        if digest(original) != recorded["originals"][f"{name}/original"]:
            raise ValueError(f"Original image changed: {name}")
        paths = {space: fixtures / f"{name}-{space}.mkv" for space in PRIMARIES}
        for path in paths.values():
            if digest(path) != recorded["generated"][path.name]:
                raise ValueError(f"Encoded input changed: {path.name}")
        reference = {f"existing_{s}": read_rgb(archived / f"{name}-mkv-{s}-source.png") for s in PRIMARIES}
        pixels = read_rgb(original)
        pixels = np.pad(pixels, ((0, pixels.shape[0] % 2), (0, pixels.shape[1] % 2), (0, 0)), mode="edge")
        results[name], frames = verify_pair(ffmpeg, paths, pixels, boxes, reference)
        for name_output, rgb in frames.items():
            Image.fromarray(rgb).save(out / f"{name}-{name_output}.png")

    patch = synthetic()
    paths = {space: out / f"chart-{space}.mkv" for space in PRIMARIES}
    for space, path in paths.items():
        encode(ffmpeg, patch, space, path)
    # The existing metrics helper supplies four fixed rectangular measurements.
    boxes = ((0, 0, 256, 64), (0, 64, 256, 128), (0, 128, 128, 192), (128, 128, 256, 192))
    chart, frames = verify_pair(ffmpeg, paths, patch, boxes)
    for name, rgb in frames.items():
        Image.fromarray(rgb).save(out / f"chart-{name}.png")
    eligible = all(row["moves_to_export_test"] for row in results.values())
    if monotonic() - started > 90:
        raise TimeoutError("Fixed quantization comparison exceeded its budget")
    receipt = {"protocol_sha256": digest(PROTOCOL), "inputs_sha256": digest(manifest), "eligible": eligible,
               "results": results, "chart": chart, "output_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("eligible", eligible, f"{monotonic()-started:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
