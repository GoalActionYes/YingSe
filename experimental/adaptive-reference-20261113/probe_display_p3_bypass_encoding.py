"""Localize equivalent-color MP4 differences after the workbench's RGB decode."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_display_p3_video import CASES, REGIONS, SPACES, digest, ffmpeg_run, metrics, read_rgb
from probe_target_mirror_chroma import panel, save
from reference_color_app.media import ffmpeg_path


PROTOCOL = Path(__file__).with_name("display-p3-bypass-encoding-protocol.md")
ARCHIVE_SHA = "70db065e81a4baa0ad9fa2f4a3a32cef61760a2b8de654ca0145a01bfaaae567"
INPUT_SHA = "d5d74b446d65507815d0124a2289eec721a13769993d82dee86d5de2afc5dadd"
FILTER = "pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
TAG_RAW_YUV = "setparams=range=limited:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
COUNT = 12
SELECT = r"select=eq(n\,4)"


def input_pipe(fmt, w, h):
    return ["-f", "rawvideo", "-pix_fmt", fmt, "-s", f"{w}x{h}", "-r", "30", "-i", "pipe:0"]


def unpack_rgb(raw, h, w):
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)


def encode_mp4(ffmpeg, rgb, audio, path, quality):
    h, w = rgb.shape[:2]
    ffmpeg_run(ffmpeg, ["-y", *input_pipe("rgb24", w, h), "-i", audio, "-map", "0:v:0", "-map", "1:a:0?",
                       "-vf", FILTER, "-c:v", "libx264", "-crf", quality, "-c:a", "aac", *TAGS,
                       "-movflags", "+faststart", path], raw=rgb.tobytes() * COUNT)


def render_case(ffmpeg, rgb, audio, output, stem):
    h, w = rgb.shape[:2]
    if w % 2 or h % 2:
        raise ValueError(f"Frozen workbench RGB has an unexpected odd size: {stem}")
    source = input_pipe("rgb24", w, h)
    rgb_bytes = rgb.tobytes()
    raw_yuv = ffmpeg_run(ffmpeg, [*source, "-vf", FILTER, "-frames:v", "1", "-pix_fmt", "yuv420p",
                                  "-f", "rawvideo", "pipe:1"], raw=rgb_bytes)
    if len(raw_yuv) != w * h * 3 // 2:
        raise ValueError("Unexpected preprocessing size")
    yuv_input = input_pipe("yuv420p", w, h)
    rgb_round_trip = ffmpeg_run(ffmpeg, [*yuv_input, "-vf", "scale=in_color_matrix=bt709:in_range=tv",
                                         "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"],
                                raw=raw_yuv)
    lossless = output / f"{stem}-lossless.mkv"
    ffmpeg_run(ffmpeg, ["-y", *yuv_input, "-vf", TAG_RAW_YUV, "-c:v", "libx264", "-crf", "0", *TAGS, lossless],
               raw=raw_yuv * COUNT)
    uncompressed = ffmpeg_run(ffmpeg, ["-i", lossless, "-an", "-vf", SELECT, "-frames:v", "1",
                                       "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1"])
    if uncompressed != raw_yuv:
        raise ValueError("Decoded lossless YUV changed")
    compressed = output / f"{stem}-replay.mp4"
    encode_mp4(ffmpeg, rgb, audio, compressed, 18)
    readings = {"source": rgb, "420": unpack_rgb(rgb_round_trip, h, w)}
    for label, path in (("lossless", lossless), ("replay", compressed)):
        saved = output / f"{stem}-{label}.png"
        ffmpeg_run(ffmpeg, ["-i", path, "-vf", SELECT, "-frames:v", "1", "-update", "1", saved])
        readings[label] = read_rgb(saved)
    np.testing.assert_array_equal(readings["420"], readings["lossless"])
    save(output / f"{stem}-420.png", readings["420"])
    return readings


def from_archive(root, claim, key):
    source = root / key
    if digest(source) != claim["png_sha256"][key]:
        raise ValueError(f"Archived frame identity changed: {key}")
    return read_rgb(source)


def run(base, out, reverse):
    started = monotonic()
    artifact = base / "display-p3-video-20261207-native-depth"
    inputs = base / "display-p3-video-20261207-controls"
    if digest(artifact / "results.json") != ARCHIVE_SHA or digest(inputs / "inputs.json") != INPUT_SHA:
        raise ValueError("Archived decode receipt or input manifest changed")
    claim = json.loads((artifact / "results.json").read_bytes())
    inputs_record = json.loads((inputs / "inputs.json").read_bytes())["generated"]
    out.mkdir()
    ffmpeg = ffmpeg_path()
    scores, views = {}, {}
    for case in sorted(CASES, reverse=reverse):
        frames, replay_errors = {}, {}
        boxes = CASES[case][2]
        for cs in reversed(SPACES) if reverse else SPACES:
            key = f"{case}-mkv-{cs}"
            audio = inputs / f"{case}-{cs}.mkv"
            if digest(audio) != inputs_record[audio.name]:
                raise ValueError("The original audio fixture changed")
            original = from_archive(artifact, claim, key + "-source.png")
            frames[cs] = render_case(ffmpeg, original, audio, out, key)
            archived = from_archive(artifact, claim, key + "-bypass-export.png")
            frames[cs]["archive"] = archived
            replay_errors[cs] = metrics(archived, frames[cs]["replay"], boxes)
        stage = {label: metrics(frames["srgb"][label], frames["p3"][label], boxes)
                 for label in frames["srgb"]}
        if stage["archive"] != claim["scores"][f"{case}-mkv"]["mae"]["bypass-export"]:
            raise ValueError("Archived bypass metrics changed")
        scores[case] = {"between_encodings": stage, "replay_error_per_encoding": replay_errors}
        views[case] = {label: frames["p3"][label] for label in ("source", "420", "lossless", "replay", "archive")}
    panel(out / "comparison.png", dict(sorted(views.items())))
    elapsed = monotonic() - started
    if elapsed > 90:
        raise TimeoutError("Fixed codec attribution check exceeded its budget")
    report = {"protocol_sha256": digest(PROTOCOL), "archive_sha256": ARCHIVE_SHA, "input_sha256": INPUT_SHA,
              "cases": scores, "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print({name: row["between_encodings"]["replay"]["left_cheek"] for name, row in scores.items()},
          f"{elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
