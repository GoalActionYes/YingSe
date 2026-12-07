"""Exercise shared ten-bit RGB quantization through a frozen video workbench."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic
from unittest.mock import patch

import numpy as np

from probe_display_p3_video import CASES, REGIONS, SPACES, digest, ffmpeg_run, metrics, read_rgb, render


PROTOCOL = Path(__file__).with_name("display-p3-shared-rgb8-product-protocol.md")
COURSE = "afd2a3f2ca0c9cfbb4dbd39144943958e8673521"
ARCHIVE_SHA = "70db065e81a4baa0ad9fa2f4a3a32cef61760a2b8de654ca0145a01bfaaae567"
INPUT_SHA = "d5d74b446d65507815d0124a2289eec721a13769993d82dee86d5de2afc5dadd"
VIDEO_EXTENSIONS = (".mp4", ".mov")


def rgb8_filter(metadata, original, color_filter):
    if (metadata.get("kind") == "video" and max(metadata.get("component_bit_depths") or (0,)) == 10
            and re.search(r"\(pc, gbr/(?:bt709|smpte432)/iec61966-2-1(?=[,)\s]|$)",
                          metadata.get("video_stream", ""))):
        return color_filter + ",format=gbrp"
    return original(metadata)


def timing_and_audio(ffmpeg, path):
    report = ffmpeg_run(ffmpeg, ["-i", path, "-an", "-f", "framehash", "pipe:1"]).splitlines()
    timebases = tuple(line for line in report if line.startswith(b"#tb "))
    stamps = tuple(tuple(line.split(b",")[:4]) for line in report if line and not line.startswith(b"#"))
    audio = ffmpeg_run(ffmpeg, ["-i", path, "-map", "0:a:0", "-f", "s16le", "pipe:1"])
    if not audio or not stamps:
        raise ValueError(f"Expected actual timestamps and sound: {path.name}")
    return timebases, stamps, audio


def compare_videos(ffmpeg, path, case, prefix, stem, frame_count):
    h, w = read_rgb(path / f"{prefix}-srgb-source.png").shape[:2]
    images = []
    for space in SPACES:
        file = path / f"{prefix}-{space}-{stem}"
        raw = ffmpeg_run(ffmpeg, ["-i", file, "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
        images.append(np.frombuffer(raw, np.uint8).reshape(frame_count, h, w, 3))
    scores = [metrics(x, y, CASES[case][2]) for x, y in zip(*images, strict=True)]
    return {zone: max(frame[zone] for frame in scores) for zone in scores[0]}


def assess(ffmpeg, old, new):
    prior = json.loads((old / "results.json").read_bytes())
    current = json.loads((new / "results.json").read_bytes())
    if prior["inputs"] != current["inputs"] or current["course"] != COURSE:
        raise ValueError("Unexpected workbench or input identity")
    old_files = {p.name for p in old.iterdir() if p.is_file() and p.suffix in (".png", *VIDEO_EXTENSIONS)}
    new_files = {p.name for p in new.iterdir() if p.is_file() and p.suffix in (".png", *VIDEO_EXTENSIONS)}
    if old_files != new_files:
        raise ValueError("Workflows did not produce the same set of artifacts")
    srgb_files = sorted(name for name in old_files if "-srgb-" in name)
    if len(srgb_files) != 52:
        raise ValueError("Expected all 52 locked sRGB outputs")
    changed = [name for name in srgb_files if digest(old / name) != digest(new / name)]
    timing_equal = []
    for name in sorted(old_files):
        if Path(name).suffix in VIDEO_EXTENSIONS:
            if timing_and_audio(ffmpeg, old / name) == timing_and_audio(ffmpeg, new / name):
                timing_equal.append(name)
    video_files = sum(Path(name).suffix in VIDEO_EXTENSIONS for name in old_files)
    if video_files != 32:
        raise ValueError("Expected 32 exported videos")
    worst_frames, quality_failures = {}, []
    for key, outcome in current["scores"].items():
        case, input_format = key.split("-")
        limit_all, limit_cheek = (1.25, 1.50) if input_format == "mkv" else (2.50, 3.0)
        worst_frames[key] = {stem: compare_videos(ffmpeg, new, case, key, stem, 10 if stem.endswith(".mov") else 12)
                             for stem in ("bypass.mp4", "cyan.mp4", "warm.mp4", "warm.mov")}
        for stage, reading in {**outcome["mae"], **worst_frames[key]}.items():
            if reading["all"] > limit_all or any(reading[name] > limit_cheek for name in REGIONS[:2]):
                quality_failures.append([key, stage])
        for stage in ("preview", "export"):
            other = outcome["warm_response"]["p3-" + stage]
            baseline = outcome["warm_response"]["srgb-" + stage]
            for zone in REGIONS:
                if abs(other[zone] - baseline[zone]) > 2:
                    quality_failures.append([key, f"warm direction {stage}", zone])
    return {"protocol_sha256": digest(PROTOCOL), "archive_sha256": ARCHIVE_SHA,
            "render_sha256": digest(new / "results.json"), "changed_srgb": changed,
            "unchanged_srgb": len(srgb_files) - len(changed), "all_timelines_audio_match": len(timing_equal) == video_files,
            "timelines_audio_unchanged_count": len(timing_equal), "worst_exported_frames": worst_frames,
            "scores": current["scores"], "quality_failures": quality_failures,
            "admitted": not changed and not quality_failures and len(timing_equal) == video_files}


def run(course, base, out, reverse):
    started = monotonic()
    inputs = base / "display-p3-video-20261207-controls"
    archive = base / "display-p3-video-20261207-native-depth"
    actual = subprocess.check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    if actual != COURSE or digest(archive / "results.json") != ARCHIVE_SHA or digest(inputs / "inputs.json") != INPUT_SHA:
        raise ValueError("Expected the frozen workbench and evidence")
    sys.path[:0] = [str(course / "experimental/adaptive-reference-20261113"), str(course)]
    import spatial_video_color
    from probe_display_p3_video_quantization import COLOR_FILTER
    from reference_color_app.media import ffmpeg_path

    original = spatial_video_color.display_p3_filter
    def select(metadata):
        return rgb8_filter(metadata, original, COLOR_FILTER)

    with (patch.object(spatial_video_color, "display_p3_filter", select),
          patch.object(spatial_video_color.CourseVideoColorStore, "video_color_filter", staticmethod(select))):
        render(course, inputs, out, reverse)
    elapsed = monotonic() - started
    if elapsed > 300:
        raise TimeoutError("Fixed workbench comparison exceeded five minutes")
    result = assess(ffmpeg_path(), archive, out)
    (out / "compatibility.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                           encoding="utf-8")
    print(f"admitted={result['admitted']}, {result['unchanged_srgb']}/52 sRGB files identical, "
          f"{len(result['quality_failures'])} quality failures, render {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("course", "base", "out"):
        parser.add_argument(name, type=lambda value: Path(value).resolve())
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
