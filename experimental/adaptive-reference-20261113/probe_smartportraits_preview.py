"""Check consecutive RGB frames in the publisher's SmartPortraits preview."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_multilum_gray_probe import valid
from probe_nle_grade_handoff import command
from warm_capture_preflight import registration


SOURCE_SHA = "68cb56925294fb92cdb74a0ec560d222a5cfbb1d98d980a383c1866dc2f87654"
FIRST, LAST = 96, 120
LANDMARKS = {"left_eye": (252, 281), "right_eye": (323, 285), "printer_corner": (550, 395)}
AREAS = {"left_cheek": (217, 292, 243, 312), "right_cheek": (312, 291, 339, 311),
         "light_printer": (566, 413, 614, 443)}


def colors(first, second):
    common = valid(first) & valid(second)
    coverage = float(common.mean())
    difference = np.median(second[common] - first[common], axis=0) if common.any() else None
    signal = float(np.abs(difference).mean()) if difference is not None else None
    return {"coverage": coverage, "count": int(common.sum()),
            "median_rgb8": difference.tolist() if difference is not None else None,
            "mean_abs_channel": signal, "passes": coverage >= .8 and signal is not None and signal >= 3}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    source = args.preview.resolve(strict=True)
    if source.stat().st_size != 2864506 or sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("Preview differs from the verified publisher file")
    args.out.mkdir(parents=True, exist_ok=False)
    decoded = command(args.out, [
        "-xerror", "-i", source, "-map", "0:v:0",
        "-vf", f"select=between(n\\,{FIRST}\\,{LAST}),crop=640:576:0:0",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "pipe:1",
    ])
    frames = np.frombuffer(decoded, np.uint8).reshape(-1, 576, 640, 3)
    if len(frames) != LAST - FIRST + 1:
        raise ValueError("Could not decode the complete frozen interval")
    per_pair = {}
    order = range(len(frames) - 1)
    for index in reversed(order) if args.reverse else order:
        first, second = frames[index:index + 2]
        similarity = {"full": registration(first, second)}
        for name, (x, y) in LANDMARKS.items():
            box = np.s_[y - 32:y + 33, x - 32:x + 33]
            similarity[name] = registration(first[box], second[box])
        registered = all(row["passed"] for row in similarity.values())
        regions = {}
        if registered:
            for name, (x0, y0, x1, y1) in AREAS.items():
                box = np.s_[y0:y1, x0:x1]
                regions[name] = colors(first[box].astype(np.int16), second[box].astype(np.int16))
        per_pair[f"{index + FIRST}-{index + FIRST + 1}"] = {
            "registration": similarity, "registered": registered, "regions": regions,
        }
    frame_hashes = {}
    for index, frame in enumerate(frames, FIRST):
        path = args.out / f"rgb-{index}.png"
        Image.fromarray(frame).save(path)
        frame_hashes[path.name] = sha256(path.read_bytes()).hexdigest()
    result = {
        "source_sha256": SOURCE_SHA,
        "published_file_size": source.stat().st_size,
        "landmark_centers": LANDMARKS,
        "areas": AREAS,
        "pairs": per_pair,
        "frame_hashes": frame_hashes,
        "registered_pairs": sum(pair["registered"] for pair in per_pair.values()),
        "all_three_regions_signal": sum(
            pair["registered"] and all(row["passes"] for row in pair["regions"].values())
            for pair in per_pair.values()
        ),
        "capture_metadata_available_in_preview": False,
    }
    (args.out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                         encoding="utf8", newline="\n")
    print(result["registered_pairs"], result["all_three_regions_signal"])


if __name__ == "__main__":
    main()
