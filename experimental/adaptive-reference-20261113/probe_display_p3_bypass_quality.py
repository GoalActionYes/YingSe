"""Screen one fixed higher-quality Display P3 bypass MP4 configuration."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_display_p3_bypass_encoding import ARCHIVE_SHA, COUNT, INPUT_SHA, encode_mp4, from_archive
from probe_display_p3_video import CASES, REGIONS, digest, ffmpeg_run, metrics
from probe_target_mirror_chroma import save
from reference_color_app.media import ffmpeg_path


PROTOCOL = Path(__file__).with_name("display-p3-bypass-quality-protocol.md")


def video(ffmpeg, path, shape):
    raw = ffmpeg_run(ffmpeg, ["-i", path, "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
    hashes = ffmpeg_run(ffmpeg, ["-i", path, "-an", "-f", "framehash", "pipe:1"])
    timebase, = (row for row in hashes.splitlines() if row.startswith(b"#tb "))
    stamps = [row.split(b",")[:4] for row in hashes.splitlines() if row and not row.startswith(b"#")]
    if len(stamps) != COUNT:
        raise ValueError("Expected 12 video frames")
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(COUNT, *shape)
    track = ffmpeg_run(ffmpeg, ["-i", path, "-map", "0:a:0", "-f", "s16le", "pipe:1"])
    if not track:
        raise ValueError("Expected the original sound")
    return frames, (timebase, stamps, track)


def run(base, out, reverse):
    started = monotonic()
    archive = base / "display-p3-video-20261207-native-depth"
    inputs = base / "display-p3-video-20261207-controls"
    if digest(archive / "results.json") != ARCHIVE_SHA or digest(inputs / "inputs.json") != INPUT_SHA:
        raise ValueError("Prior workbench and inputs changed")
    workbench = json.loads((archive / "results.json").read_bytes())
    checksums = json.loads((inputs / "inputs.json").read_bytes())["generated"]
    out.mkdir()
    ffmpeg = ffmpeg_path()
    scores = {}
    for case in sorted(CASES, reverse=reverse):
        source = from_archive(archive, workbench, f"{case}-mkv-p3-source.png")
        audio = inputs / f"{case}-p3.mkv"
        if digest(audio) != checksums[audio.name]:
            raise ValueError(f"Input changed: {audio.name}")
        anchor, previous = (archive / f"{case}-mkv-{color}-bypass.mp4" for color in ("srgb", "p3"))
        path = out / f"{case}-p3-crf15.mp4"
        encode_mp4(ffmpeg, source, audio, path, 15)
        a, time_a = video(ffmpeg, anchor, source.shape)
        b, time_b = video(ffmpeg, previous, source.shape)
        c, time_c = video(ffmpeg, path, source.shape)
        if time_a != time_b or time_a != time_c:
            raise ValueError(f"Decoded timestamps or audio changed: {case}")
        boxes = CASES[case][2]
        old = [metrics(x, y, boxes) for x, y in zip(a, b, strict=True)]
        new = [metrics(x, y, boxes) for x, y in zip(a, c, strict=True)]
        if old[4] != workbench["scores"][f"{case}-mkv"]["mae"]["bypass-export"]:
            raise ValueError("Archived comparison changed")
        regressions = [{"frame": i, "zone": zone} for i, (before, after) in enumerate(zip(old, new, strict=True))
                       for zone in before if before[zone] <= (1.25 if zone == "all" else 1.50)
                       and after[zone] > before[zone] + 1]
        limits = (1.25, 1.50, 1.50)
        above_limit = [{"frame": i, "zone": zone} for i, reading in enumerate(new)
                       for zone, limit in zip(("all", *REGIONS[:2]), limits, strict=True) if reading[zone] > limit]
        png = out / f"{case}-p3-crf15.png"
        save(png, c[4])
        scores[case] = {"prior": old, "candidate": new, "regressions": regressions, "above_limit": above_limit,
                        "admit": not (regressions or above_limit),
                        "mp4_bytes": {"prior": previous.stat().st_size, "candidate": path.stat().st_size},
                        "fifth_frame_sha256": digest(png)}
    elapsed = monotonic() - started
    if elapsed > 90:
        raise TimeoutError("The fixed quality screen exceeded its budget")
    report = {"protocol_sha256": digest(PROTOCOL), "archive_sha256": ARCHIVE_SHA, "cases": scores,
              "admit": all(row["admit"] for row in scores.values())}
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"admit={report['admit']}; {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
