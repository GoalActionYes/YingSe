"""Check unmodified TransNet V2 scene starts on fixed workbench videos."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
import tensorflow as tf

from probe_default_ffmpeg_cut import CASES, ffmpeg
from transnetv2 import TransNetV2


NATIVE_CUTS = (46, 264, 622, 730)
NATIVE_WINDOWS = ((80, 115), (700, 727))
NATIVE_CLIP = (
    "douka-native-cuts-a/douka-window-input.mp4",
    "b77389bdd2306ba8af712d8bfed1e22577077725e851b6e33cd60263a737a86e",
    900,
    NATIVE_CUTS,
)
WEIGHTS = {
    "saved_model.pb": "8ac2a52c5719690d512805b6eaf5ce12097c1d8860b3d9de245dcbbc3100f554",
    "variables/variables.data-00000-of-00001": "b8c9dc3eb807583e6215cabee9ca61737b3eb1bceff68418b43bf71459669367",
    "variables/variables.index": "8b99e28b4ad11372d9a1ad9703298c2e370df14859da4245fdbe818e92dd403f",
}


def inspect(model, path, frames, expected):
    started = monotonic()
    raw = ffmpeg(
        "-i", path, "-an", "-vf", "fps=30,scale=48:27",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    )
    decoded = np.frombuffer(raw, np.uint8).reshape((-1, 27, 48, 3))
    decoded_at = monotonic()
    if len(decoded) != frames:
        raise ValueError(f"Unexpected frame count in {path}: {len(decoded)}")
    single, many = model.predict_frames(decoded)
    end = monotonic()
    if single.shape != (frames,) or many.shape != (frames,):
        raise ValueError("Unexpected model output size")
    scene_starts = model.predictions_to_scenes(single)[:, 0]
    cuts = scene_starts[scene_starts != 0].tolist()
    marked = np.flatnonzero(single > 0.5).tolist()
    positions = sorted(set(cuts) | set(marked) | set(expected))
    result = {
        "expected": list(expected),
        "scene_starts": cuts,
        "raw_above_threshold": marked,
        "scores": {i: [float(single[i]), float(many[i])] for i in positions},
        "score_peak_index": int(single.argmax()),
        "score_peak": float(single.max()),
        "model_rgb24_sha256": sha256(raw).hexdigest(),
    }
    return result, {"decode_seconds": decoded_at - started, "inference_seconds": end - decoded_at}


def run(base, weights, reverse=False):
    tf.config.threading.set_inter_op_parallelism_threads(2)
    tf.config.threading.set_intra_op_parallelism_threads(2)
    for path, expected_hash in WEIGHTS.items():
        if sha256((weights / path).read_bytes()).hexdigest() != expected_hash:
            raise ValueError(f"Changed TransNet V2 weight file: {path}")
    started = monotonic()
    model = TransNetV2(str(weights))
    load_seconds = monotonic() - started

    cases = dict(CASES, douka=NATIVE_CLIP)
    order = sorted(cases, reverse=reverse)
    results = {}
    times = {}
    for name in order:
        relative, wanted_hash, frames, expected = cases[name]
        source = base / relative
        if sha256(source.read_bytes()).hexdigest() != wanted_hash:
            raise ValueError(f"Changed source: {name}")
        result, elapsed = inspect(model, source, frames, expected)
        results[name] = dict(result, input_sha256=wanted_hash, frames=frames)
        times[name] = elapsed
        print(name, result["scene_starts"], result["raw_above_threshold"], elapsed, flush=True)

    douka_starts = results["douka"]["scene_starts"]
    missed = sorted(set(NATIVE_CUTS) - set(douka_starts))
    unwanted = [
        event for event in douka_starts
        if any(first <= event <= last for first, last in NATIVE_WINDOWS)
    ]
    regressed = sorted(
        name for name, row in results.items()
        if name not in {"douka", "similar-cut"} and row["scene_starts"] != row["expected"]
    )
    return {
        "results": results,
        "native_continuous_windows": NATIVE_WINDOWS,
        "missed_native_cuts": missed,
        "native_continuous_events": unwanted,
        "failed_controls": regressed,
        "admitted": not (missed or unwanted or regressed),
        "tf_version": tf.__version__,
        "weight_sha256": WEIGHTS,
        "timing": {"model_load_seconds": load_seconds, "clips": times},
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    report = run(args.base, args.weights, args.reverse)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
