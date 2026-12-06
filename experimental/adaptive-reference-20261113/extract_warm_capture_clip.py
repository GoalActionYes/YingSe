"""Extract three reviewable frames from a timed SDR capture."""
from argparse import ArgumentParser
from hashlib import file_digest, sha256
from itertools import combinations
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from reference_color_app import media
from warm_capture_preflight import registration


NAMES = ("settling", "A", "B", "A2")
LANDMARK_RADIUS = 24


def frame_windows(receipt, warm_start):
    if not isinstance(receipt, dict) or receipt.get("outcome") != "complete":
        raise ValueError("Use the receipt from a complete screen-light session")
    phases = receipt.get("phases")
    if not isinstance(phases, list) or any(not isinstance(phase, dict) for phase in phases):
        raise ValueError("Invalid screen-light phases")
    if tuple(phase.get("name") for phase in phases) != NAMES:
        raise ValueError("Expected settling, A, B and A2")
    timestamps = [phase.get("elapsedMs") for phase in phases] + [receipt.get("elapsedMs")]
    if any(type(time) is not int or time < 0 for time in timestamps):
        raise ValueError("The receipt must contain nonnegative milliseconds")
    if any(stop <= start for start, stop in zip(timestamps[:-1], timestamps[1:], strict=True)):
        raise ValueError("The receipt must list strictly increasing phases")
    if not math.isfinite(warm_start):
        raise ValueError("Warm start must be a finite video time in seconds")
    bounds = [warm_start + (time - timestamps[2]) / 1000 for time in timestamps[1:]]
    if bounds[0] < 0:
        raise ValueError("A starts before the video; check the video's warm-start time")
    windows = {}
    for name, start, stop in zip(NAMES[1:], bounds[:-1], bounds[1:], strict=True):
        interval = stop - start
        windows[name] = tuple(start + part * interval for part in (.25, .5, .75))
    return windows


def extract(video, receipt, warm_start, out, landmarks):
    windows = frame_windows(receipt, warm_start)
    if len(set(tuple(point) for point in landmarks)) < 2:
        raise ValueError("Register at least two distinct landmark centers")
    if out.exists():
        raise FileExistsError(f"Output directory already exists: {out}")
    _, first = media.decode_frame(video, 0)
    origin = first["actual_frame_pts_seconds"]
    frames, times = {}, {}
    for name, (lower, center, upper) in windows.items():
        frame, details = media.decode_frame(video, center)
        pts = details["actual_frame_pts_seconds"]
        relative = pts - origin
        if details["final_frame_fallback"] or not lower <= relative <= upper:
            raise ValueError(f"{name} decoded outside its stable window; check the recorded switch time")
        frames[name] = frame
        times[name] = {"requested_seconds": center, "pts_seconds": pts, "relative_seconds": relative,
                       "allowed_seconds": [lower, upper]}
    height, width = frames["A"].shape[:2]
    if any(frame.shape != frames["A"].shape for frame in frames.values()):
        raise ValueError("Video geometry changed between the captured phases")
    radius = LANDMARK_RADIUS
    if any(not (radius <= x < width - radius and radius <= y < height - radius) for x, y in landmarks):
        raise ValueError("Each landmark window must fit inside the decoded frames")

    pairs = list(combinations(frames, 2))
    duplicates = [[a, b] for a, b in pairs if np.array_equal(frames[a], frames[b])]
    alignment = {}
    for a, b in pairs:
        first, second = frames[a], frames[b]
        regions = {"full": registration(first, second)}
        for index, (x, y) in enumerate(landmarks, start=1):
            box = np.s_[y - radius:y + radius + 1, x - radius:x + radius + 1]
            regions[f"landmark_{index}"] = registration(first[box], second[box])
        alignment[f"{a}-{b}"] = regions

    out.mkdir(parents=True, exist_ok=False)
    files = {}
    for name, frame in frames.items():
        path = out / f"{name}.png"
        Image.fromarray(frame).save(path)
        files[path.name] = sha256(path.read_bytes()).hexdigest()
    with video.open("rb") as source:
        video_sha256 = file_digest(source, "sha256").hexdigest()
    report = {
        "video_sha256": video_sha256,
        "receipt_sha256_of_sorted_json": sha256(json.dumps(receipt, sort_keys=True).encode("utf8")).hexdigest(),
        "video_origin_pts_seconds": origin,
        "observed_warm_start_seconds": warm_start,
        "frame_times": times,
        "dimensions": [width, height],
        "landmark_centers": landmarks,
        "alignment": alignment,
        "files_sha256": files,
        "duplicate_images": duplicates,
        "ready_for_photo_preflight": not duplicates and all(
            region["passed"] for pair in alignment.values() for region in pair.values()
        ),
        "capture_settings_and_lighting_not_verified": True,
    }
    (out / "extraction.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8", newline="\n")
    return report


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--warm-start", type=float, required=True, help="Observed start of B in video seconds")
    parser.add_argument("--landmark", nargs=2, type=int, metavar=("X", "Y"), action="append", required=True)
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text(encoding="utf-8-sig"))
    report = extract(args.video, receipt, args.warm_start, args.out, args.landmark)
    if not report["ready_for_photo_preflight"]:
        raise SystemExit("Duplicate frames or failed registration. Inspect extraction.json.")


if __name__ == "__main__":
    main()
