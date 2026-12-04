"""Compare the old workbench and the bundled FFmpeg scene rules, before any integration."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace

import numpy as np
import torch

from reference_color_app.media import ffmpeg_path
from temporal_grid import TemporalGrid


SIZE = (360, 640, 3)
CASES = {
    "similar-cut": ("spatial-video-history-v1/cut-input.mp4", "ec9cc266aac2dfecfe4b6759bcc85e1935a15e7ccfa05928e3347baaa87df72b", 120, (30,)),
    "bedroom-to-street": ("srgb-cube-video-transfer-20261204-c/input-bt709.mp4", "ec1e07e4cc5d88671224f817e71dc2e74d833d734f5ae7808c5b79f3d3524f10", 190, (104,)),
    "continuous-motion": ("spatial-video-history-v1/clean-input.mp4", "6a3b208229c566bdecc6c76f9b05516ce0b01be8dd7e2a1a348d954a3cd4e2d3", 90, ()),
    "controlled-occlusion": ("spatial-occlusion-episode-v1/occluded-input.mp4", "60d77d631d4c52f6683187a0e4fef6e3ca12331301f223a63c78166ff73329f1", 90, ()),
    "controlled-relight": ("spatial-occlusion-episode-v1/relit-input.mp4", "aea51440d593ab194c89d10b8dc11883c6fc3ddb7cefe8d3c6a36008a0e7463b", 90, ()),
    "people-occlusion": ("real-occlusion-intake-v1/bedroom.mp4", "1be76d5d19b066e8ad7c565d88a98e11a8f8d456a707508a7aa35390def70e30", 200, ()),
    "street-occlusion": ("real-occlusion-intake-v1/xiph-pedestrian-30fps.mp4", "aeba09546f01df7d14964f809592fb0d603cdf1e593eff6b35cdc4f3e9bf73e5", 86, ()),
}


def ffmpeg(*args, data=None):
    return subprocess.run([str(ffmpeg_path()), "-nostdin", "-v", "error", *map(str, args)],
                          input=data, capture_output=True, check=True, timeout=75).stdout


def stock_events(frames):
    state = TemporalGrid(relative_cut=True)
    prepared = SimpleNamespace(grid=torch.zeros((1, 13, 8, 16, 16)), diagnostics={}, engine=object())
    events, diagnostics = [], []
    for index, frame in enumerate(frames):
        row = state.smooth(prepared, frame).diagnostics
        if row["temporal_reset_reason"] in ("scene_cut", "scene_cut_relative"):
            events.append(index)
        diagnostics.append({"rgb_difference": row["temporal_scene_difference"],
                            "relative_difference": row["temporal_relative_difference"]})
    return events, diagnostics


def software_events(raw, count):
    output = ffmpeg("-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "640x360",
                    "-framerate", "30", "-i", "pipe:0", "-vf",
                    "format=yuv444p,scdet,metadata=mode=print:file=-",
                    "-an", "-f", "null", "-", data=raw)
    scores, events = {}, []
    for line in output.decode("ascii").splitlines():
        start = re.match(r"frame:(\d+)\s", line)
        if start:
            current = int(start.group(1))
        elif line.startswith("lavfi.scd.score="):
            scores[current] = float(line.split("=", 1)[1])
        elif line.startswith("lavfi.scd.time="):
            events.append(current)
    if list(scores) != list(range(count)):
        raise ValueError("External scores and decoded frame positions differ")
    return events, scores


def native_frame_hashes(path):
    report = ffmpeg("-i", path, "-an", "-pix_fmt", "rgb24", "-f", "framemd5", "-")
    return [line.rsplit(b",", 1)[1].strip() for line in report.splitlines() if not line.startswith(b"#")]


def check_splice(base):
    joined = native_frame_hashes(base / CASES["similar-cut"][0])
    clean = native_frame_hashes(base / CASES["continuous-motion"][0])
    if len(joined) != 120 or len(clean) != 90:
        raise ValueError("Unexpected native frame count for material identity check")
    return {
        "prefix_matches_first_30_clean_frames": sum(a == b for a, b in zip(joined[:30], clean[:30], strict=True)),
        "suffix_matches_all_90_clean_frames": sum(a == b for a, b in zip(joined[30:], clean, strict=True)),
    }


def run(base, reverse):
    report = {}
    ordered = list(CASES.items())
    for name, (relative, expected_hash, count, truth) in reversed(ordered) if reverse else ordered:
        source = base / relative
        with source.open("rb") as stream:
            hash_value = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hash_value.update(chunk)
        if hash_value.hexdigest() != expected_hash:
            raise ValueError(f"Changed source: {name}")
        raw = ffmpeg("-i", source, "-an", "-vf", "fps=30,scale=640:360",
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1")
        frames = np.frombuffer(raw, np.uint8).reshape((count, *SIZE))
        old, old_values = stock_events(frames)
        external, scores = software_events(raw, count)
        known = sorted(set(truth) | set(old) | set(external))
        report[name] = {
            "input_sha256": expected_hash, "frames": count, "expected_cut_indices": list(truth),
            "old_rule_indices": old, "ffmpeg_default_indices": external,
            "selected_scores": {i: {"old": old_values[i], "ffmpeg": scores[i]} for i in known},
            "ffmpeg_peak": max(scores.values()),
        }
        print(name, "known", list(truth), "old", old, "FFmpeg", external, flush=True)
    return {
        "cases": report, "native_frame_identity": check_splice(base),
        "admitted": all(row["expected_cut_indices"] == row["ffmpeg_default_indices"]
                        for row in report.values()),
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    torch.set_num_threads(2)
    evidence = run(args.source, args.reverse)
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
