"""Measure actual YingSe export strength against a frozen native Jianying preview."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

import numpy as np
from PIL import Image

from probe_jianying_course_paired import COURSE, digest, request, serving


PROTOCOL = Path(__file__).with_name("jianying-portrait-strength-protocol.md")
LEVELS = tuple(range(0, 101, 10))
REFERENCES = {"cyan": "reference-light-only.png", "warm": "reference-light-and-warm-look.png"}
REGIONS = {
    "left_cheek": (446, 317, 477, 350),
    "right_cheek": (550, 317, 582, 350),
    "left_screen": (154, 206, 206, 267),
    "right_screen": (816, 206, 868, 267),
}
THRESHOLD = 2.0
SIZE = (1024, 684)


def decode(ffmpeg, path):
    return subprocess.check_output(
        [str(ffmpeg), "-v", "error", "-nostdin", "-ss", "1", "-i", str(path),
         "-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1"],
        timeout=20,
    )


def sample(data, size, viewport=None, regions=REGIONS):
    with Image.open(BytesIO(data)) as source:
        if source.size != size:
            raise ValueError(f"Expected {size}, found {source.size}")
        image = source.convert("RGB")
    if viewport is not None:
        image = image.transform(SIZE, Image.Transform.EXTENT, viewport, Image.Resampling.BILINEAR)
    results = {}
    for region, box in regions.items():
        pixels = np.asarray(image.crop(box), dtype=np.float64)
        mean = pixels.mean(axis=(0, 1))
        results[region] = {
            "red_minus_blue": float(mean[0] - mean[2]),
            "luma": float(mean @ [0.2126, 0.7152, 0.0722]),
            "clipping": float((pixels >= 254).any(axis=2).mean()),
        }
    return results


def difference(a, b):
    return {name: {metric: round(value - b[name][metric], 6) for metric, value in measures.items()}
            for name, measures in a.items()}


def measure_responses(bypass, cyan, warm):
    return {"cyan_vs_bypass": difference(cyan, bypass), "warm_vs_cyan": difference(warm, cyan)}


def cheek_warmth(responses):
    return sum(responses["warm_vs_cyan"][name]["red_minus_blue"]
               for name in ("left_cheek", "right_cheek")) / 2


def decide(native, parsed, bypass_comparison):
    target = cheek_warmth(native)
    if any(abs(m["red_minus_blue"]) > THRESHOLD for m in bypass_comparison.values()):
        return {"status": "bypass_calibration_failed"}
    if target < THRESHOLD:
        return {"status": "native_warm_signal_below_threshold", "native_cheek_warmth": target}
    best = min(LEVELS, key=lambda level: (abs(cheek_warmth(parsed[str(level)]) - target), level))
    response = parsed[str(best)]
    residual = difference(response["cyan_vs_bypass"], native["cyan_vs_bypass"])
    warm_residual = difference(response["warm_vs_cyan"], native["warm_vs_cyan"])
    error = abs(cheek_warmth(response) - target)
    if error > THRESHOLD:
        status = "no_measured_strength_matches_cheek_warmth"
    elif (all(abs(m["red_minus_blue"]) <= THRESHOLD for m in residual.values())
          and all(abs(warm_residual[name]["red_minus_blue"]) <= THRESHOLD
                  for name in ("left_screen", "right_screen"))):
        status = "compatible_with_a_single_strength_in_this_example"
    else:
        status = "matched_cheek_warmth_but_residual_other_regions"
    return {"status": status, "native_cheek_warmth": target, "closest_yingse_strength": best,
            "yingse_cheek_warmth": cheek_warmth(response), "cheek_warmth_gap": error,
            "cyan_response_residual": residual, "warm_response_residual": warm_residual}


def export_level(server, mid, original, level, deadline):
    job = request(server, "/api/export", dict(mapping_id=mid, media_id=original, strength=level / 100, kind="mp4"))
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("The 4-minute export budget expired")
        sleep(0.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(f"Export failed at {level}%: {job['error']}")
    return request(server, job["result_url"])


def replay(source, out, course, expected, reverse):
    rev = subprocess.check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    if rev != COURSE:
        raise ValueError("Expected the frozen course checkout")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    from reference_color_app.media import ffmpeg_path
    from spatial_workbench import make_spatial_workbench

    ffmpeg = ffmpeg_path()
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    if server.store.engine.checkpoint_sha != expected["yingse_checkpoint_sha256"]:
        server.server_close()
        raise ValueError("Checkpoint identity changed")
    order = tuple(reversed(LEVELS)) if reverse else LEVELS
    names = tuple(reversed(REFERENCES)) if reverse else tuple(REFERENCES)
    frames, files = {}, {}
    deadline = monotonic() + 240
    with serving(server):
        original = request(server, "/api/media", (source / "target-sdr.mp4").read_bytes(), "target.mp4")["id"]
        for name in names:
            rid = request(server, "/api/media", (source / REFERENCES[name]).read_bytes(), REFERENCES[name])["id"]
            mapping = request(server, "/api/analyze", dict(target_id=original, reference_id=rid, time_seconds=1))
            mid = mapping["mapping_id"]
            record = server.store.get_mapping_record(mid)
            if record["analysis_time"] != 1 or record["diagnostics"].get("certified_aligned", {}).get("accepted"):
                raise ValueError("The intended cross-scene analysis was not selected")
            for level in order:
                key = f"{name}-{level}"
                path = out / f"{key}.mp4"
                path.write_bytes(export_level(server, mid, original, level, deadline))
                frame = decode(ffmpeg, path)
                (out / f"{key}.png").write_bytes(frame)
                frames[key] = frame
                reference_name = "light-only" if name == "cyan" else "light-and-warm-look"
                fixture = "bypass" if level == 0 else reference_name
                if level in (0, 80):
                    with Image.open(BytesIO(frame)) as result, Image.open(source / f"yingse-{fixture}-t1.png") as known:
                        if result.size != known.size or result.tobytes() != known.tobytes():
                            raise ValueError(f"Existing course export pixels changed: {key}")
                files[key] = {"mp4": digest(path), "png": digest(out / f"{key}.png")}
            print(f"Exported {len(order)} levels for the {name} reference.", flush=True)
    return frames, files


def run(source, expected_json, course, out, reverse):
    expected = json.loads(expected_json.read_text(encoding="utf-8"))
    preview = source / "native-preview-comparison"
    captures = {
        "bypass": "off-window.jpeg", "cyan": "cyan-80-window.jpeg", "warm": "warm-80-repeat-window.jpeg",
    }
    for name, sha in expected["inputs_sha256"].items():
        if digest(source / name) != sha:
            raise ValueError(f"Input identity changed: {name}")
    for name in captures.values():
        if digest(preview / name) != expected["local_preview_capture"]["local_media_sha256"][name]:
            raise ValueError(f"Preview identity changed: {name}")
    native_bypass = source / "jianying-bypass.mp4"
    if digest(native_bypass) != expected["jianying"]["bypass_sha256"]:
        raise ValueError("Native bypass identity changed")
    out.mkdir(parents=True, exist_ok=False)
    started = monotonic()
    frames, files = replay(source, out, course, expected, reverse)
    from reference_color_app.media import ffmpeg_path

    window_size = tuple(expected["local_preview_capture"]["jianying_window_size_px"])
    viewport = (824.0, 102.0, 1370.0, 467.0)
    native = {name: sample((preview / filename).read_bytes(), window_size, viewport)
              for name, filename in captures.items()}
    bypass_file = sample(decode(ffmpeg_path(), native_bypass), SIZE)
    native_measurement = measure_responses(native["bypass"], native["cyan"], native["warm"])
    bypass_comparison = difference(native["bypass"], bypass_file)
    baseline = sample(frames["cyan-0"], SIZE)
    course_measurements = {str(k): measure_responses(baseline, sample(frames[f"cyan-{k}"], SIZE),
                                                     sample(frames[f"warm-{k}"], SIZE)) for k in LEVELS}
    verdict = decide(native_measurement, course_measurements, bypass_comparison)
    report = {
        "protocol_sha256": digest(PROTOCOL),
        "input_evidence_sha256": digest(expected_json),
        "cohort": expected["cohort"],
        "course_sha": COURSE,
        "native_version": expected["jianying"]["build"],
        "threshold_rgb8": THRESHOLD,
        "measurement_regions": REGIONS,
        "native_viewport": viewport,
        "native_bypass_preview_vs_mp4": bypass_comparison,
        "native_absolute": native,
        "native_responses": native_measurement,
        "course_measurements": course_measurements,
        "decision": verdict,
        "local_outputs_sha256": files,
    }
    (out / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
    print(f"{verdict['status']}. Recorded after {monotonic() - started:.1f} seconds.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("source", "expected_json", "course", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
