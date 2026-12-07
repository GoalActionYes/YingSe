"""Measure preview, MP4 and ProRes appearance through the complete spatial workbench."""

from argparse import ArgumentParser
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

import numpy as np

from probe_course_png_cicp import open_rgb, upload
from probe_jianying_course_paired import digest, request, serving
from probe_jianying_portrait_strength import decode
from probe_jianying_repid_authored import AUTHOR_SHA, COURSE, VIDEOS, export_clip


def read_as_srgb(ffmpeg, movie, output):
    command = [
        ffmpeg, "-v", "error", "-nostdin", "-ss", "1", "-i", movie, "-map", "0:v:0",
        "-frames:v", "1", "-vf",
        "zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:"
        "matrix=gbr:primaries=709:transfer=iec61966-2-1:range=full,format=gbrp",
        "-c:v", "png", "-f", "image2pipe", "pipe:1",
    ]
    output.write_bytes(subprocess.check_output(command, timeout=25))
    return open_rgb(output)


def reencode(ffmpeg, preview, movie):
    command = [
        ffmpeg, "-v", "error", "-nostdin", "-n", "-loop", "1", "-framerate", "30", "-i", preview,
        "-t", "2", "-an", "-vf",
        "format=gbrpf32le,zscale=matrixin=gbr:primariesin=709:transferin=iec61966-2-1:rangein=full:"
        "matrix=709:primaries=709:transfer=709:range=limited,format=yuv420p",
        "-c:v", "libx264", "-crf", "18", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", movie,
    ]
    subprocess.run(command, check=True, timeout=45)


def render(checkout, fixtures, out, reverse):
    if subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], text=True).strip() != COURSE:
        raise ValueError("Unexpected course revision")
    original_path = sys.path[:]
    sys.path[:0] = [str(checkout / "experimental/adaptive-reference-20261113"), str(checkout)]
    try:
        from reference_color_app import media
        from spatial_workbench import make_spatial_workbench

        assert Path(sys.modules["spatial_workbench"].__file__).resolve().is_relative_to(checkout)
        ffmpeg = media.ffmpeg_path()
        server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True,
                                        consistent_video_colors=True)
        metadata = {}
        with serving(server):
            for name in sorted(VIDEOS, reverse=reverse):
                other = next(key for key in VIDEOS if key != name)
                target = upload(server, fixtures / f"{name}-target.mp4")
                ref = upload(server, fixtures / f"{other}-plus25.png")
                mapping = request(server, "/api/analyze", {
                    "target_id": target, "reference_id": ref, "time_seconds": 1,
                })["mapping_id"]
                for strength in ((.8, 0.) if reverse else (0., .8)):
                    label = f"{name}-{int(strength * 100)}"
                    before = request(server, "/api/preview", {"mapping_id": mapping, "strength": strength})
                    png = out / f"{label}-preview.png"
                    png.write_bytes(b64decode(before["after"].split(",")[-1], validate=True))
                    row = {}
                    for kind in (("mov", "mp4") if reverse else ("mp4", "mov")):
                        movie = out / f"{label}.{kind}"
                        export_clip(server, target, mapping, strength, movie)
                        raw = out / f"{label}-{kind}-raw.png"
                        raw.write_bytes(decode(ffmpeg, movie))
                        read_as_srgb(ffmpeg, movie, out / f"{label}-{kind}-srgb.png")
                        row[kind] = media.probe_media(movie)
                    diagnostic = out / f"{label}-explicit.mp4"
                    reencode(ffmpeg, png, diagnostic)
                    read_as_srgb(ffmpeg, diagnostic, out / f"{label}-explicit-srgb.png")
                    row["explicit"] = media.probe_media(diagnostic)
                    metadata[label] = row
                    print(f"Actual MP4 and MOV decoded: {label}", flush=True)
        return metadata
    finally:
        sys.path[:] = original_path


def score(fixtures, out):
    from probe_commons_authored_portrait_replay import measure, regions
    from probe_reference_toned_monochrome import panel
    from segment import Segmenter

    rows, tiles = {}, {}
    segmenter = Segmenter()
    try:
        for name in sorted(VIDEOS):
            original = open_rgb(fixtures / f"{name}-original.png")
            masks = regions(segmenter, original)
            masks["dark"] = (original.max(axis=2) <= 90) & (original.min(axis=2) > 8)
            for level in (0, 80):
                label = f"{name}-{level}"
                preview = open_rgb(out / f"{label}-preview.png")
                states = ("mp4-srgb", "mov-srgb", "explicit-srgb", "mp4-raw", "mov-raw")
                frames = {name: open_rgb(out / f"{label}-{name}.png") for name in states}
                if any(frame.shape != original.shape for frame in [preview, *frames.values()]):
                    raise ValueError(f"Unexpected geometry or preview resize: {label}")
                rows[label] = {
                    state: {zone: measure(frame, preview, preview, area)
                            for zone, area in masks.items() if zone != "outside"}
                    for state, frame in frames.items()
                }
                tiles[label] = {"preview": preview, "MP4": frames["mp4-srgb"], "MOV": frames["mov-srgb"],
                                "explicit MP4": frames["explicit-srgb"]}
    finally:
        segmenter.close()
    panel(out / "compare.png", tiles, columns=4)
    return rows


def run(checkout, fixtures, out, reverse):
    started = monotonic()
    for name, sha in AUTHOR_SHA.items():
        if digest(fixtures / f"{name}.png") != sha:
            raise ValueError(f"Changed image: {name}")
    for name, sha in VIDEOS.items():
        if digest(fixtures / f"{name}-target.mp4") != sha:
            raise ValueError(f"Changed target video: {name}")
    out.mkdir()
    metadata = render(checkout.resolve(), fixtures, out, reverse)
    rows = score(fixtures, out)
    videos = {}
    for label, exports in metadata.items():
        videos[label] = {
            kind: {key: fields[key] for key in
                   ("width", "height", "has_audio", "duration_seconds", "video_stream", "pixel_format")}
            for kind, fields in exports.items()
        }
    evidence = {
        "revision": COURSE, "responses": rows, "videos": videos, "preview_and_sample_second": 1,
        "files_sha256": {p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()},
        "elapsed_seconds": round(monotonic() - started, 3),
    }
    (out / "evidence.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                       encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("checkout", "fixtures", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
