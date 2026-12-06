"""Measure existing grading output against interchange files using an independent decoder."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from time import perf_counter

import numpy as np
from PIL import Image

from reference_color_app import media
from reference_color_app.adjustments import transform
from reference_color_app.aligned_reference import fit_aligned, make_mapping
from reference_color_app.contracts import Mapping
from reference_color_app.lut import cube_text


FIXTURES = Path("spatial-workbench/certified-browser-fixtures-v1")
MANUAL = {
    "basic": {"brightness": 10, "temperature": 12},
    "hsl": {"red": [8, -10, 6]},
    "curves": {"rgb": [[0, 0], [.35, .39], [1, 1]]},
}
FRAME = (360, 640, 3)
FPS = 25
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
FROM_SRGB = ("format=gbrpf32le,zscale=matrixin=gbr:primariesin=709:transferin=iec61966-2-1:rangein=full:"
             "matrix=709:primaries=709:transfer=709:range=limited")
TO_SRGB = ("zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:"
           "matrix=gbr:primaries=709:transfer=iec61966-2-1:range=full,format=gbrp,format=rgb24")


def command(root, args, *, payload=None):
    return subprocess.run(
        [str(media.ffmpeg_path().resolve()), "-nostdin", "-hide_banner", "-v", "error",
         "-filter_threads", "1", "-threads", "2", *map(str, args)],
        cwd=root, input=payload, capture_output=True, check=True, timeout=120,
    ).stdout


def decode_video(root, source, filters="format=rgb24"):
    data = command(root, [
        "-xerror", "-i", source, "-map", "0:v:0", "-vf", filters, "-fps_mode", "passthrough",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "pipe:1",
    ])
    return np.frombuffer(data, dtype=np.uint8).reshape((-1, *FRAME))


def decode_audio(root, source):
    return command(root, ["-xerror", "-i", source, "-map", "0:a:0", "-f", "s16le",
                          "-acodec", "pcm_s16le", "-ar", "48000", "-ac", "1", "pipe:1"])


def cube_for_aligned(prepared, strength, adjustments):
    source_mapping = prepared.mapping
    if strength == 1 and not adjustments:
        return cube_text(source_mapping, 1)
    axis = np.linspace(0, 1, 64, dtype=np.float32)
    originals = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    color = originals * (1 - strength) + source_mapping.layers[1] * strength
    layer = transform(color, adjustments)
    return cube_text(Mapping(np.stack([layer, layer]), {}), 1)


def cube_error(expected, actual):
    if expected.shape != actual.shape:
        raise ValueError("Lookup reader changed frame dimensions or count")
    diff = np.abs(expected.astype(np.int16) - actual)
    flat = diff.reshape((len(diff), -1))
    average = float(flat.mean(axis=1).max())
    p99 = float(np.quantile(flat, .99, axis=1).max())
    maximum = int(flat.max())
    return {"frames": len(diff), "worst_mean": average, "worst_p99": p99, "max": maximum,
            "pass": average <= .5 and p99 <= 2 and maximum <= 4}


def run_cubes(root, paths, frames, reverse):
    from aligned_spatial import PreparedAligned
    from spatial_render import finish_spatial

    photo = media.decode_image(paths / "target.png")
    reference = media.decode_image(paths / "reference.png")
    anchor = media.decode_frame(paths / "input-audio.mp4", 1.)[0]
    clip_ref = media.decode_image(paths / "video-reference.png")
    negative = fit_aligned(anchor, reference)
    assert not negative["accepted"], "Unrelated reference unexpectedly passed alignment"
    cases = [("photo", photo, reference, photo[None]), ("clip", anchor, clip_ref, frames)]
    settings = [("full", 1., None), ("manual", .5, MANUAL), ("identity", 0., None)]
    report = {"unrelated_reference_gate": negative, "cases": {}}
    for label, target, match, samples in (reversed(cases) if reverse else cases):
        fit = fit_aligned(target, match)
        prepared = PreparedAligned(None, None, fit, make_mapping(fit))
        data = {"fit": fit, "exports": {}}
        for name, strength, adjustments in (reversed(settings) if reverse else settings):
            stem = f"{label}-{name}"
            cube = root / f"{stem}.cube"
            cube.write_text(cube_for_aligned(prepared, strength, adjustments), encoding="ascii", newline="\n")
            expected = np.stack([finish_spatial(frame, prepared.apply(frame, 1), strength, adjustments)
                                 for frame in samples])
            Image.fromarray(expected[0]).save(root / f"{stem}-workbench.png")
            checked = {"sha256": sha256(cube.read_bytes()).hexdigest()}
            for method in ("trilinear", "tetrahedral"):
                result = command(root, [
                    "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{target.shape[1]}x{target.shape[0]}",
                    "-framerate", str(FPS), "-i", "pipe:0", "-vf", f"lut3d=file={cube.name}:interp={method}",
                    "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "pipe:1",
                ], payload=samples.tobytes())
                actual = np.frombuffer(result, dtype=np.uint8).reshape(expected.shape)
                checked[method] = cube_error(expected, actual)
                if name == "identity":
                    checked[method]["pass"] &= checked[method]["max"] == 0
                checked[method]["decoded_sha256"] = sha256(result).hexdigest()
                Image.fromarray(actual[0]).save(root / f"{stem}-{method}.png")
            data["exports"][name] = checked
        report["cases"][label] = data
    return report


def encode(root, source, raw, name, encoding, sampling):
    output = root / name
    start = perf_counter()
    command(root, [
        "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "640x360", "-framerate", str(FPS),
        "-i", "pipe:0", "-i", source, "-map", "0:v:0", "-map", "1:a:0",
        "-vf", f"{FROM_SRGB},format={sampling}", *encoding, *TAGS, "-movflags", "+faststart", output,
    ], payload=raw)
    return output, perf_counter() - start


def video_measure(input_frames, rendered, actual):
    assert input_frames.shape == rendered.shape == actual.shape, "Changed native frame sequence"
    error = actual.astype(np.int16) - rendered
    dark = np.max(rendered, axis=-1) <= 64
    whole = np.abs(error).mean(axis=(1, 2, 3))
    dark_counts = dark.sum(axis=(1, 2))
    dark_error = np.abs(error).sum(axis=-1)
    dark_scores = (dark_error * dark).sum(axis=(1, 2))[dark_counts > 0] / (3 * dark_counts[dark_counts > 0])
    stable = np.all(np.abs(input_frames[1:].astype(np.int16) - input_frames[:-1]) <= 2, axis=-1)
    stable_counts = stable.sum(axis=(1, 2))
    temporal = (np.abs(error[1:] - error[:-1]).sum(axis=-1) * stable).sum(axis=(1, 2))
    temporal = temporal[stable_counts >= 1000] / (3 * stable_counts[stable_counts >= 1000])
    return {"frames": len(rendered), "max_whole_mean": float(whole.max()),
            "max_dark_mean": float(dark_scores.max()), "frames_with_dark_samples": len(dark_scores),
            "measurable_transitions": len(temporal), "max_adjacent_residual": float(temporal.max()),
            "transitions_exceed_1_5": int((temporal > 1.5).sum())}


def run_video(root, paths, frames, reverse):
    from spatial_jobs import grade_video_frame
    from spatial_render import SpatialEngine
    from temporal_grid import TemporalGrid

    reference = media.decode_image(paths / "reference.png")
    start = perf_counter()
    engine = SpatialEngine("multiref-v1")
    temporal = TemporalGrid(relative_cut=True)
    rendered = np.stack([grade_video_frame(engine, frame, reference, .8, None, temporal) for frame in frames])
    grade_seconds = perf_counter() - start
    raw = rendered.tobytes()
    (root / "graded-before-encode.rgb").write_bytes(raw)
    Image.fromarray(rendered[25]).save(root / "spatial-graded-frame.png")
    source = paths / "input-audio.mp4"
    comparison = [
        ("spatial-review.mp4", ["-c:v", "libx264", "-crf", "18", "-c:a", "aac"], "yuv420p"),
        ("spatial-editing.mov", ["-c:v", "prores_ks", "-profile:v", "3", "-c:a", "pcm_s24le"], "yuv422p10le"),
    ]
    expected_audio = decode_audio(root, source)
    report = {"grade_and_model_initialization_seconds": grade_seconds, "pre_encode_sha256": sha256(raw).hexdigest(),
              "weights_sha256": engine.checkpoint_sha, "source_audio_samples": len(expected_audio) // 2,
              "delivery": {}}
    for name, settings, sampling in (reversed(comparison) if reverse else comparison):
        output, elapsed = encode(root, source, raw, name, settings, sampling)
        metadata = media.probe_media(output)
        assert (metadata["width"], metadata["height"], metadata["pixel_format"], metadata["has_audio"]) == (
            640, 360, sampling, True
        )
        assert ", 25 fps," in metadata["video_stream"] and "bt709" in metadata["video_stream"]
        actual = decode_video(root, output, TO_SRGB)
        audio = decode_audio(root, output)
        measure = video_measure(frames, rendered, actual)
        assert abs(len(expected_audio) - len(audio)) / (2 * 48000) <= 1 / FPS
        Image.fromarray(actual[25]).save(root / (Path(name).stem + ".png"))
        report["delivery"][name] = {
            **measure, "video_stream": metadata["video_stream"], "decoded_audio_samples": len(audio) // 2,
            "pcm_s16_48000_mono_same_as_source": audio == expected_audio, "encode_seconds": elapsed,
            "bytes": output.stat().st_size, "sha256": sha256(output.read_bytes()).hexdigest(),
            "decoded_video_sha256": sha256(actual).hexdigest(),
        }
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cube", "video"))
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    paths = args.base.resolve() / FIXTURES
    root = args.output.resolve()
    root.mkdir()
    source = paths / "input-audio.mp4"
    start = perf_counter()
    frames = decode_video(root, source)
    assert len(frames) == 75, "Native-frame fixture changed"
    report = {"mode": args.mode, "input_video_decode_seconds": perf_counter() - start, "source_media": {
        name: sha256((paths / name).read_bytes()).hexdigest()
        for name in ("target.png", "reference.png", "video-reference.png", "input-audio.mp4")
    }, "source_stream": media.probe_media(source)["video_stream"]}
    run = run_cubes if args.mode == "cube" else run_video
    report.update(run(root, paths, frames, args.reverse))
    (root / "evidence.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(root / "evidence.json", flush=True)


if __name__ == "__main__":
    main()
