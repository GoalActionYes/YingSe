"""Run the course app's same-frame PNG and CUBE exports on the verified S24 preferences."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import check_output
from time import monotonic, sleep
from urllib.error import HTTPError
import json
import sys

import numpy as np
from PIL import Image

from probe_jianying_course_paired import digest, request, serving


PARENT_SHA = "eac4bd5aeacf262a73fcd0c1cee6f532288080d823e0a205d91942b0e885ac40"
COURSE = "ef945360b13f17ba465cf646a68210cfd7c93844"
DONORS = ("img_0004", "img_0007", "img_0027")
STRENGTH = .8


def download(server, mapping, asset, output):
    result = request(server, "/api/export", {"mapping_id": mapping, "media_id": asset,
                                             "kind": output.suffix.lstrip("."), "strength": STRENGTH})
    limit = monotonic() + 90
    while result["status"] in ("queued", "running"):
        if monotonic() > limit:
            raise TimeoutError(f"Export timed out: {output.name}.")
        sleep(.075)
        result = request(server, f"/api/jobs/{result['id']}")
    if result["status"] != "done":
        raise RuntimeError(f"{output.name}: {result.get('error', 'unknown export failure')}")
    output.write_bytes(request(server, result["result_url"]))


def checked(parent, receipt, name):
    path = parent / name
    if digest(path) != receipt["artifacts"][name]:
        raise ValueError(f"Changed frozen input: {name}.")
    return path


def export_luts(parent, receipt, course, out, reverse):
    from spatial_workbench import make_spatial_workbench

    if not Path(sys.modules["spatial_workbench"].__file__).resolve().is_relative_to(course.resolve()):
        raise RuntimeError("Repro must run the requested product checkout.")
    rows = {}
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        assets = {}
        for case in DONORS:
            for role in ("neutral", "preference"):
                path = checked(parent, receipt, f"reference-{case}-{role}.png")
                assets[case, role] = request(server, "/api/media", path.read_bytes(), path.name)["id"]
        for case in reversed(DONORS) if reverse else DONORS:
            main, look = (assets[case, role] for role in ("neutral", "preference"))
            detected = request(server, "/api/analyze", {"target_id": main, "reference_id": look})
            mapping = detected["mapping_id"]
            info = server.store.get_mapping_record(mapping)["diagnostics"]["certified_aligned"]
            rows[case] = {"certification": info, "fixed_cube_supported": detected["fixed_cube_supported"]}
            download(server, mapping, main, out / f"{case}-native.png")
            if rows[case]["fixed_cube_supported"]:
                download(server, mapping, main, out / f"{case}-native.cube")
        target = assets["img_0004", "neutral"]
        cross = request(server, "/api/analyze", {"target_id": target, "reference_id": assets["img_0007", "preference"]})
        if cross["fixed_cube_supported"]:
            raise AssertionError("Cross-scene spatial grade incorrectly advertised a fixed CUBE.")
        try:
            download(server, cross["mapping_id"], target, out / "cross-scene.cube")
        except HTTPError as failure:
            if failure.code != 400:
                raise
        else:
            raise AssertionError("Cross-scene grade could export a misleading fixed CUBE.")
    return rows



def verify_video(parent_record, out, source):
    from subprocess import run
    from probe_cl3an_real_light_global_fit import encode, linearize
    from probe_course_cube_output_quantization import FULL_RANGE, error, read_stream
    from editing_movie import parse_timing, timing_command
    from reference_color_app.media import ffmpeg_path

    if digest(source) != "2517228729b5b2296799034aa1a016f17fd823ccbb88e9a7a182ceaf4c5b1514":
        raise ValueError("The 75-frame reference video changed.")
    if not (out / "img_0007-native.cube").is_file():
        raise ValueError("Video check requires a certified export from the candidate.")
    matrix = np.asarray(parent_record["cases"]["portrait-img_0007"]["exact_matrix"])
    ffmpeg = ffmpeg_path().resolve()
    output = out / "native-cube-video.mkv"
    graph = (f"format=rgb24,format=gbrp,{FULL_RANGE},format=gbrpf32le,"
             f"lut3d=file=img_0007-native.cube:interp=trilinear,{FULL_RANGE},format=gbrp")
    started = monotonic()
    run([str(ffmpeg), "-nostdin", "-v", "error", "-filter_threads", "1", "-i", str(source.resolve()),
         "-map", "0:v:0", "-map", "0:a:0", "-vf", graph, "-fps_mode", "passthrough",
         "-c:v", "ffv1", "-pix_fmt", "bgr0", "-c:a", "pcm_s16le", "-threads", "1", output.name],
        cwd=out, check=True, timeout=90)
    print(f"Complete FFmpeg decode/LUT/encode pass: {monotonic() - started:.2f} seconds.", flush=True)
    frame_spec = ["-map", "0:v:0", "-vf", "format=rgb24", "-fps_mode", "passthrough", "-threads", "1", "-f", "rawvideo"]
    audio_spec = ["-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "s16le"]
    originals, finals = [
        np.frombuffer(read_stream(ffmpeg, out, item.resolve(), frame_spec), dtype=np.uint8).reshape((-1, 360, 640, 3))
        for item in (source, output)
    ]
    if len(originals) != 75 or finals.shape != originals.shape:
        raise ValueError("Unexpected video frame count after CUBE processing.")
    timings = [parse_timing(check_output(timing_command(ffmpeg, item.resolve()), text=True, timeout=30))
               for item in (source, output)]
    audio = [read_stream(ffmpeg, out, item.resolve(), audio_spec) for item in (source, output)]
    frames = []
    for original, result in zip(originals, finals):
        recolored = encode(linearize(original.astype(np.float64) / 255) @ matrix)
        expected = np.rint(original * (1 - STRENGTH) + recolored * 255 * STRENGTH).astype(np.uint8)
        frames.append(error(result, expected))
    return {"frames": len(frames), "fps": str(timings[0].rate),
            "frames_under_existing_thresholds": sum(frame["passed"] for frame in frames),
            "worst_frame_mae": max(frame["mae"] for frame in frames),
            "worst_frame_p99": max(frame["p99"] for frame in frames),
            "max": max(frame["max"] for frame in frames), "exact_video_timing": timings[0] == timings[1],
            "exact_pcm_audio": audio[0] == audio[1], "pcm_bytes": len(audio[1])}


def run(parent, course, out, reverse, revision, video):
    from time import monotonic
    start = monotonic()
    if check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip() != revision:
        raise ValueError("Expected the recorded course revision.")
    receipt = parent / "evidence.json"
    if digest(receipt) != PARENT_SHA:
        raise ValueError("The previous experiment identity changed.")
    frozen = json.loads(receipt.read_bytes())
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    out.mkdir()
    rows = export_luts(parent, frozen, course, out, reverse)
    from probe_course_cube_output_quantization import FULL_RANGE, error, pixels, replay, to_rgb
    from reference_color_app.media import ffmpeg_path

    ffmpeg = ffmpeg_path().resolve()
    for donor, row in rows.items():
        neutral = pixels(checked(parent, frozen, f"reference-{donor}-neutral.png"))
        preference = pixels(checked(parent, frozen, f"reference-{donor}-preference.png"))
        native = pixels(out / f"{donor}-native.png")
        expected = np.rint(neutral * (1 - STRENGTH) + preference * STRENGTH).astype(np.uint8)
        row["native_same_frame"] = error(native, expected)
        row["external_transfer"] = {}
        if not row["fixed_cube_supported"]:
            continue
        for target in ("portrait", "s24"):
            key = f"{target}-{donor}"
            if key not in frozen["cases"]:
                continue
            original = pixels(checked(parent, frozen, f"identical-{target}.png"))
            desired = pixels(checked(parent, frozen, f"expected-{key}.png"))
            height, width = original.shape[:2]
            readback = replay(ffmpeg, out, original, (width, height), f"{donor}-native.cube", "rgb24", "gbrp",
                              f",{FULL_RANGE},format=gbrp",
                              before=f"format=gbrp,{FULL_RANGE},format=gbrpf32le,")
            output = to_rgb(readback.reshape(3, height, width))
            Image.fromarray(output).save(out / f"{key}-external.png")
            row["external_transfer"][target] = error(output, desired)
    evidence = {"course": revision, "source_sha256": PARENT_SHA, "strength": STRENGTH,
                "spatial_cube_denied": True, "cases": rows,
                "hashes": {path.name: digest(path) for path in sorted(out.iterdir()) if path.is_file()}}
    if video is not None:
        evidence["video"] = verify_video(frozen, out, video)
    (out / "results.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Replayed normal PNG and CUBE exports in {monotonic() - start:.2f} seconds.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("parent", "course", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--revision", default=COURSE)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--video", type=Path)
    run(**vars(parser.parse_args()))
