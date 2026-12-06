"""Compare the output quantization of the same actual course sRGB CUBE files."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run
import sys
from time import monotonic, sleep

import numpy as np
from PIL import Image

from probe_jianying_course_paired import request, serving


PROTOCOL = Path(__file__).with_name("course-cube-output-quantization-protocol.md")
PHOTO = (
    ("cube-input-photo.png", "0a9dac8e75ddc7cc53bc7bba7a6b2764686b70e2281e77661d756583f9c582e7"),
    ("results.json", "276beb0b701e726992e71ee3359157735ea4c8ebc00bc7caeb8eb14a0fef3de5"),
    ("browser-photo.cube", "dc963cc534b44ccfcadfa5ace62810be9a986798206b4b14651f54dd4ce48de7"),
)
FULL_RANGE = "zscale=rangein=full:range=full:dither=none"
VIDEO_CUBE = ("browser-video.cube", "f560f7e621e61d91a138b1b3261eaa7ccee884227ba9dbd3b1dda51e8a0c93c3")
VIDEO_PAIRS = {
    0: ("89360f50864d3e7858991c6f6043e4311125ba83f40d97ffe5a6419d1e580ee5",
        "c40ad5a5cc853d05c5eceb64e1f28eb142db96053929c4e1079ed91eddbd3356"),
    25: ("383be9e1b1e682faddf36965e4bd3a81c3c71de4f0c65721c9dcb2e423ead1cb",
         "7502866d903cd1e7d48ca0a7bb32ab9916f50da12981e981ab0e851225e244ab"),
    74: ("7a8e803f36af3e84984e5d391d0d639118695cee394e8ba7128166ba09d2cf83",
         "f729ae5d42316efc098132dd219dbc8d8ffb7444c6d914a7e15a7c5d59ec6cdf"),
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked_path(folder, entry):
    name, expected = entry
    path = folder / name
    if digest(path) != expected:
        raise ValueError(f"Unexpected input: {path}")
    return path


def pixels(path):
    with Image.open(path) as image:
        if image.mode != "RGB":
            raise ValueError(f"Unexpected image mode: {path}")
        return np.array(image)


def error(actual, expected):
    delta = actual.astype(np.int16) - expected
    absolute = np.abs(delta)
    mae, p99, peak = float(absolute.mean()), float(np.percentile(absolute, 99)), int(absolute.max())
    return {"mae": mae, "p99": p99, "max": peak, "mean_signed": float(delta.mean()),
            "equal_fraction": float((absolute == 0).mean()),
            "passed": mae <= .5 and p99 <= 1 and peak <= 4}


def replay(ffmpeg, folder, pixels, size, lut, in_format, out_format, tail="", dtype="u1", before=""):
    width, height = size
    filters = before + f"lut3d=file={lut}:interp=trilinear" + tail
    args = [str(ffmpeg), "-v", "error", "-nostdin", "-filter_threads", "1",
            "-f", "rawvideo", "-pixel_format", in_format, "-video_size", f"{width}x{height}",
            "-i", "pipe:0", "-frames:v", "1", "-vf", filters, "-threads", "1",
            "-pix_fmt", out_format, "-f", "rawvideo", "pipe:1"]
    result = run(args, input=pixels.tobytes(), capture_output=True, check=True, timeout=60, cwd=folder)
    return np.frombuffer(result.stdout, dtype=dtype)


def to_rgb(planar):
    return planar[[2, 0, 1]].transpose(1, 2, 0)


def analyze(ffmpeg, out, name, source, expected, lut):
    h, w = source.shape[:2]
    size = (w, h)
    direct = replay(ffmpeg, out, source, size, lut, "rgb24", "rgb24").reshape(h, w, 3)
    wide_input = source.astype("<u2") * np.uint16(257)
    wide = replay(ffmpeg, out, wide_input, size, lut, "rgb48le", "rgb48le", dtype="<u2").reshape(h, w, 3)
    float_input = np.ascontiguousarray(source[..., [1, 2, 0]].astype("<f4").transpose(2, 0, 1) / 255)
    wide_float = to_rgb(replay(ffmpeg, out, float_input, size, lut, "gbrpf32le", "gbrpf32le",
                               dtype="<f4").reshape(3, h, w))
    wide_native = to_rgb(replay(ffmpeg, out, float_input, size, lut, "gbrpf32le", "gbrp",
                                f",{FULL_RANGE},format=gbrp").reshape(3, h, w))
    file_path = to_rgb(replay(ffmpeg, out, source, size, lut, "rgb24", "gbrp",
                              f",{FULL_RANGE},format=gbrp",
                              before=f"format=gbrp,{FULL_RANGE},format=gbrpf32le,").reshape(3, h, w))
    auto_float = to_rgb(replay(ffmpeg, out, source, size, lut, "rgb24", "gbrp",
                               f",{FULL_RANGE},format=gbrp",
                               before="format=gbrpf32le,").reshape(3, h, w))
    scaled = np.clip(wide_float, 0, 1) * 255
    images = {"direct8": direct, "wide16_round": np.rint(wide / 257).astype(np.uint8),
              "float_floor": scaled.astype(np.uint8), "float_round": np.rint(scaled).astype(np.uint8),
              "ffmpeg_zscale": wide_native, "ffmpeg_explicit_input_output": file_path,
              "ffmpeg_default_float_input": auto_float}
    for label, image in images.items():
        Image.fromarray(image).save(out / f"{name}-{label}.png")
    return {"image_size": [w, h], "cube_sha256": digest(out / lut),
            "against_expected": {label: error(image, expected) for label, image in images.items()},
            "direct_against_float_floor": error(direct, images["float_floor"]),
            "direct_against_float_round": error(direct, images["float_round"])}


def export_photo(reference, original, cube, receipt, candidate, out):
    revision = check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
    if revision != "c50a7a88d266cc84f4afcad01506c173f6de5f56":
        raise ValueError("Unexpected course candidate")
    sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(candidate))
    from spatial_workbench import make_spatial_workbench

    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    settings = json.loads(receipt.read_text(encoding="utf-8"))["browser"]["cube_photo"]["settings"]
    colors = {"strength": settings["strength"], "adjustments": settings["adjustments"]}
    with serving(server):
        source_id = request(server, "/api/media", original.read_bytes(), "target.png")["id"]
        reference_id = request(server, "/api/media", reference.read_bytes(), "reference.png")["id"]
        result = request(server, "/api/analyze", {"target_id": source_id, "reference_id": reference_id})
        mapping_id = result["mapping_id"]
        diagnostics = server.store.get_mapping_record(mapping_id)["diagnostics"]
        if not diagnostics["certified_aligned"]["accepted"]:
            raise ValueError("Photo no longer qualifies for the same-frame CUBE")
        for kind in ("png", "cube"):
            job = request(server, "/api/export", dict(colors, kind=kind, mapping_id=mapping_id, media_id=source_id))
            deadline = monotonic() + 60
            while job["status"] in ("queued", "running") and monotonic() < deadline:
                sleep(.1)
                job = request(server, f"/api/jobs/{job['id']}")
            if job["status"] != "done":
                raise RuntimeError(f"Could not save the matching photo {kind}: {job['status']}")
            data = request(server, job["result_url"])
            if kind == "cube":
                if sha256(data).hexdigest() != digest(cube):
                    raise ValueError("Candidate CUBE does not match the original download")
            else:
                (out / "photo-expected.png").write_bytes(data)
    return {"commit": revision, "settings": colors, "matched_cube": True, "source_sha256": digest(original),
            "reference_sha256": digest(reference), "png_sha256": digest(out / "photo-expected.png")}


def read_stream(ffmpeg, out, path, opts):
    command = [str(ffmpeg), "-v", "error", "-nostdin", "-filter_threads", "1", "-i", str(path), *opts, "pipe:1"]
    return run(command, capture_output=True, check=True, cwd=out, timeout=90).stdout


def full_clip(ffmpeg, video, out, receipt):
    from aligned_spatial import PreparedAligned
    from editing_movie import parse_timing, timing_command
    from reference_color_app.aligned_reference import fit_aligned, make_mapping
    from reference_color_app.media import decode_image
    from spatial_render import finish_spatial

    source = checked_path(video, ("input-audio.mp4",
                                   "2517228729b5b2296799034aa1a016f17fd823ccbb88e9a7a182ceaf4c5b1514")).resolve()
    reference = checked_path(video, ("video-reference.png",
                                      "301165fb1c095789db1e902ccf22dbab1dd260a5adf7e86b81212b877203bab1"))
    settings = json.loads(receipt.read_text(encoding="utf-8"))["browser"]["cube_from_video_frame"]["settings"]
    frame_spec = ["-map", "0:v:0", "-vf", "format=rgb24", "-fps_mode", "passthrough", "-threads", "1", "-f", "rawvideo"]
    original = np.frombuffer(read_stream(ffmpeg, out, source, frame_spec), dtype=np.uint8).reshape(-1, 360, 640, 3)
    if len(original) != 75 or not np.array_equal(original[25], pixels(video / "frame-025-original.png")):
        raise ValueError("Unexpected source frames or anchor")
    fit = fit_aligned(original[25], decode_image(reference))
    if not fit["accepted"]:
        raise ValueError("The video reference no longer qualifies for a fixed mapping")
    mapping = PreparedAligned(None, None, fit, make_mapping(fit))
    expected = np.stack([finish_spatial(frame, mapping.apply(frame), settings["strength"], settings["adjustments"])
                         for frame in original])
    for index in VIDEO_PAIRS:
        np.testing.assert_array_equal(expected[index], pixels(video / f"frame-{index:03d}-expected.png"))

    graph = ("format=rgb24,format=gbrp," + FULL_RANGE
             + ",format=gbrpf32le,lut3d=file=video.cube:interp=trilinear,"
             + FULL_RANGE + ",format=gbrp")
    audio_spec = ["-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "s16le"]
    source_audio = read_stream(ffmpeg, out, source, audio_spec)
    source_timing = parse_timing(check_output(timing_command(ffmpeg, source), text=True, timeout=30))
    clips = {}
    for name, audio_codec in (("video-aac-copy.mkv", "copy"), ("video-lossless.mkv", "pcm_s16le")):
        output = out / name
        command = [str(ffmpeg), "-v", "error", "-nostdin", "-filter_threads", "1", "-i", str(source),
                   "-map", "0:v:0", "-map", "0:a:0", "-vf", graph, "-fps_mode", "passthrough",
                   "-c:v", "ffv1", "-pix_fmt", "bgr0", "-c:a", audio_codec, "-threads", "1", name]
        run(command, capture_output=True, check=True, cwd=out, timeout=90)
        decoded = np.frombuffer(read_stream(ffmpeg, out, output.resolve(), frame_spec),
                                dtype=np.uint8).reshape(expected.shape)
        frames = [error(new, wanted) for new, wanted in zip(decoded, expected, strict=True)]
        result_audio = read_stream(ffmpeg, out, output.resolve(), audio_spec)
        timing_data = check_output(timing_command(ffmpeg, output.resolve()), text=True, timeout=30)
        try:
            exact_video_timing = parse_timing(timing_data) == source_timing
        except ValueError:
            exact_video_timing = False
        clips[name] = {"frames": len(frames), "passed_frames": sum(f["passed"] for f in frames),
                       "worst_frame_mae": max(f["mae"] for f in frames),
                       "worst_frame_p99": max(f["p99"] for f in frames), "max": max(f["max"] for f in frames),
                       "decoded_rgb_sha256": sha256(decoded.tobytes()).hexdigest(),
                       "video_timing_identical": exact_video_timing,
                       "audio_pcm16_identical": source_audio == result_audio,
                       "output_pcm16_sha256": sha256(result_audio).hexdigest(), "output_pcm16_bytes": len(result_audio)}
    return {"source_sha256": digest(source), "source_fps": str(source_timing.rate),
            "expected_rgb_sha256": sha256(expected.tobytes()).hexdigest(),
            "source_pcm16_sha256": sha256(source_audio).hexdigest(), "source_pcm16_bytes": len(source_audio),
            "clips": clips}


def main(photo, video, candidate, out, reverse):
    out.mkdir()
    target, receipt, cube = (checked_path(photo, part) for part in PHOTO)
    ref = checked_path(photo.parent / "certified-browser-fixtures-v1",
                       ("reference.png", "1a49e23f5995365a8f0ff08da903cdca2f0c5cf783a4f7f8ef36c4c433f29b49"))
    photo_export = export_photo(ref, target, cube, receipt, candidate, out)
    from reference_color_app.media import ffmpeg_path

    ffmpeg = ffmpeg_path()
    expected = out / "photo-expected.png"
    copyfile(cube, out / "photo.cube")
    copyfile(checked_path(video, VIDEO_CUBE), out / "video.cube")
    cases = {"photo": (pixels(target), pixels(expected), "photo.cube")}
    for frame, (input_hash, expected_hash) in VIDEO_PAIRS.items():
        source = checked_path(video, (f"frame-{frame:03d}-original.png", input_hash))
        wanted = checked_path(video, (f"frame-{frame:03d}-expected.png", expected_hash))
        cases[f"video-{frame:03d}"] = (pixels(source), pixels(wanted), "video.cube")
    ramp = np.tile(np.arange(256, dtype=np.uint8), (16, 1))
    control = np.stack((ramp, ramp[:, ::-1], np.roll(ramp, 19, axis=1)), axis=-1)
    rows = ["TITLE \"Identity\"", "LUT_3D_SIZE 2"]
    rows.extend(f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
    (out / "identity.cube").write_text("\n".join(rows) + "\n", encoding="ascii")
    cases["identity"] = (control, control, "identity.cube")

    results = {}
    for name in (reversed(cases) if reverse else cases):
        results[name] = analyze(ffmpeg, out, name, *cases[name])
    report = {"photo_product_export": photo_export, "ffmpeg_sha256": digest(ffmpeg), "protocol_sha256": digest(PROTOCOL), "results": results,
              "outputs_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    report["full_clip"] = full_clip(ffmpeg, video, out, receipt)
    (out / "evidence.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("full_clip", json.dumps(report["full_clip"]))
    for name, row in sorted(results.items()):
        print(name, {key: round(value["mae"], 6) for key, value in row["against_expected"].items()},
              "direct-floor-agreement", round(row["direct_against_float_floor"]["equal_fraction"], 5))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("photo", "video", "candidate", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    main(**vars(parser.parse_args()))
