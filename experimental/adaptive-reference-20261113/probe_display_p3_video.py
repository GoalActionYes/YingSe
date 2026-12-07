"""Measure equivalent sRGB and Display P3 inputs through the actual workbench."""
from argparse import ArgumentParser
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

import numpy as np
from PIL import Image, ImageDraw

from probe_jianying_course_paired import digest, request, serving


CASES = {
    "portrait": ("jianying-native-cross-scene-20261207", "target-sdr-t1.png",
                 ((446, 317, 477, 350), (550, 317, 582, 350), (154, 206, 206, 267), (816, 206, 868, 267))),
    "gros": ("jianying-gros-second-target-20261207", "target-original.png",
             ((431, 380, 459, 403), (573, 369, 600, 392), (154, 206, 206, 267), (816, 206, 868, 267))),
}
REFERENCES = {"cyan": "reference-light-only.png", "warm": "reference-light-and-warm-look.png"}
SPACES = ("srgb", "p3")
FORMATS = ("mkv", "mp4")
FRAME_COUNT = 10
RATE = 25
TIME = 4 / RATE
REGIONS = ("left_cheek", "right_cheek", "left_screen", "right_screen")


def read_rgb(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def rgb_to_xyz(primaries):
    xy = np.array(primaries)
    xyz = np.column_stack((xy, 1 - xy.sum(axis=1))).T / xy[:, 1]
    white = np.array((.3127, .3290, 1 - .3127 - .3290)) / .3290
    return xyz * np.linalg.solve(xyz, white)


def p3_encoding(rgb):
    """Encode the same known colors independently of the product and FFmpeg."""
    srgb = rgb_to_xyz(((.64, .33), (.30, .60), (.15, .06)))
    p3 = rgb_to_xyz(((.68, .32), (.265, .69), (.15, .06)))
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    converted = np.clip(linear @ np.linalg.solve(p3, srgb).T, 0, 1)
    return np.where(converted <= .0031308, converted * 12.92, 1.055 * converted ** (1 / 2.4) - .055)


def ffmpeg_run(ffmpeg, args, *, raw=None):
    result = subprocess.run([str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin", *map(str, args)],
                            input=raw, capture_output=True, timeout=35)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace"))
    return result.stdout


def encode(ffmpeg, rgb, space, path):
    h, w, _ = rgb.shape
    is_lossless = path.suffix == ".mkv"
    levels = rgb.astype(np.float64) / 255
    if space == "p3":
        levels = p3_encoding(levels)
    planes = np.rint(levels[:, :, [1, 2, 0]].transpose(2, 0, 1) * 1023).astype("<u2")
    input_args = ["-f", "rawvideo", "-pix_fmt", "gbrp10le", "-video_size", f"{w}x{h}",
                  "-framerate", str(RATE), "-i", "pipe:0", "-f", "lavfi", "-i", "sine=f=523:r=48000:d=0.4"]
    primaries = "smpte432" if space == "p3" else "bt709"
    tag = f"setparams=color_primaries={primaries}:color_trc=iec61966-2-1"
    video_args = (["-vf", tag + ":colorspace=gbr:range=full", "-c:v", "ffv1", "-pix_fmt", "gbrp10le",
                   "-colorspace", "0", "-color_range", "pc"]
                  if is_lossless else ["-vf", f"scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,{tag}:colorspace=bt709:range=limited",
                                       "-c:v", "libx264", "-crf", "15", "-colorspace", "bt709", "-color_range", "tv",
                                       "-movflags", "+write_colr"])
    ffmpeg_run(ffmpeg, [*input_args, "-map", "0:v:0", "-map", "1:a:0", *video_args,
                       "-c:a", "pcm_s16le" if is_lossless else "aac",
                       "-color_trc", "iec61966-2-1", "-color_primaries", primaries,
                       "-frames:v", FRAME_COUNT, "-threads", "2", path], raw=planes.tobytes()*FRAME_COUNT)


def prepare(base, ffmpeg, out):
    out.mkdir()
    paths = {}
    for case, (folder, name, _) in CASES.items():
        reference_dir = base / folder
        paths[f"{case}/original"] = digest(reference_dir / name)
        rgb = read_rgb(reference_dir / name)
        if rgb.shape[0] % 2:
            rgb = np.concatenate([rgb, rgb[-1:]])
        if rgb.shape[1] % 2:
            rgb = np.concatenate([rgb, rgb[:, -1:]], axis=1)
        for space in SPACES:
            for suffix in FORMATS:
                encode(ffmpeg, rgb, space, out / f"{case}-{space}.{suffix}")
    for name, file in REFERENCES.items():
        reference = base / CASES["portrait"][0] / file
        paths[f"reference/{name}"] = digest(reference)
        (out / f"{name}.png").write_bytes(reference.read_bytes())
    receipt = {"originals": paths, "generated": {p.name: digest(p) for p in sorted(out.iterdir())}}
    (out / "inputs.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def export(server, media_id, mapping, strength, destination):
    job = request(server, "/api/export", {"media_id": media_id, "mapping_id": mapping,
                                         "kind": destination.suffix[1:], "strength": strength})
    expires = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() >= expires:
            raise TimeoutError(destination.name)
        sleep(.15)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(f"{destination.name}: {job.get('error')}")
    destination.write_bytes(request(server, job["result_url"]))


def video_receipt(ffmpeg, path, frame):
    ffmpeg_run(ffmpeg, ["-i", path, "-vf", "select=eq(n\\,4)", "-frames:v", "1", "-update", "1", frame])
    audio = ffmpeg_run(ffmpeg, ["-i", path, "-map", "0:a:0", "-f", "s16le", "pipe:1"])
    hashes = ffmpeg_run(ffmpeg, ["-i", path, "-map", "0:v:0", "-an", "-f", "framehash", "pipe:1"])
    count = len([line for line in hashes.splitlines() if line and not line.startswith(b"#")])
    expected = FRAME_COUNT if path.suffix == ".mov" else FRAME_COUNT * 30 // RATE
    if count != expected or not audio:
        raise ValueError(f"Incomplete video: {path.name}, {count} frames, {len(audio)} audio bytes")
    return {"frames": count, "audio_bytes": len(audio)}


def data_png(payload, output):
    output.write_bytes(b64decode(payload.split(",", 1)[1], validate=True))


def metrics(left, right, boxes):
    delta = left.astype(np.int16) - right
    return {name: round(float(np.abs(delta[y1:y2, x1:x2]).mean()), 6)
            for name, (x1, y1, x2, y2) in
            {"all": (0, 0, left.shape[1], left.shape[0]), **dict(zip(REGIONS, boxes))}.items()}


def response(cyan, warm, boxes):
    delta = warm.astype(np.int16) - cyan
    return {name: round(float((delta[y1:y2, x1:x2, 0] - delta[y1:y2, x1:x2, 2]).mean()), 6)
            for name, (x1, y1, x2, y2) in zip(REGIONS, boxes)}


def make_sheet(out, cases):
    canvas = Image.new("RGB", (1120, 250 * len(cases)), "#151820")
    draw = ImageDraw.Draw(canvas)
    for i, case in enumerate(cases):
        for j, (space, sample) in enumerate((space, sample) for sample in ("source", "warm-export") for space in SPACES):
            path = out / f"{case}-mkv-{space}-{sample}.png"
            with Image.open(path) as pic:
                pic.thumbnail((264, 208))
                x, y = 12 + j * 276, 6 + i * 250
                draw.text((x, y), f"{case} | {space} | {sample}", fill="white", font_size=15)
                canvas.paste(pic, (x, y + 28))
    canvas.save(out / "comparison.png")


def render(course, source, out, reverse):
    sys.path[:0] = [str(course / "experimental/adaptive-reference-20261113"), str(course)]
    from reference_color_app.media import ffmpeg_path
    from spatial_workbench import make_spatial_workbench

    fixture = source / "inputs.json"
    for name, expected in json.loads(fixture.read_bytes())["generated"].items():
        if digest(source / name) != expected:
            raise ValueError(f"Input bytes changed: {name}")
    out.mkdir()
    ffmpeg = ffmpeg_path()
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    timing = {}
    order = [(case, suffix, space) for case in CASES for suffix in FORMATS for space in SPACES]
    with serving(server):
        look_ids = {s: request(server, "/api/media", (source / f"{s}.png").read_bytes(), f"{s}.png")["id"]
                    for s in REFERENCES}
        for case, suffix, space in reversed(order) if reverse else order:
            file = source / f"{case}-{space}.{suffix}"
            prefix = f"{case}-{suffix}-{space}"
            uploaded = request(server, "/api/media", file.read_bytes(), file.name)
            tags = uploaded["metadata"]["video_stream"]
            expected_color = "smpte432/iec61966-2-1" if space == "p3" else "bt709/iec61966-2-1"
            if expected_color not in tags:
                raise ValueError(f"Missing required encoded tags in {file.name}: {tags}")
            media_id = uploaded["id"]
            frame = request(server, "/api/frame", {"media_id": media_id, "time_seconds": TIME})
            data_png(frame["image"], out / f"{prefix}-source.png")
            for time_label, seek in (("zero", 0.0), ("tail", .399)):
                edge = request(server, "/api/frame", {"media_id": media_id, "time_seconds": seek})
                data_png(edge["image"], out / f"{prefix}-{time_label}.png")
            for look, ref_id in look_ids.items():
                result = request(server, "/api/analyze", {"target_id": media_id, "reference_id": ref_id,
                                                          "time_seconds": TIME})
                if result["fixed_cube_supported"]:
                    raise ValueError("Fixture must use the ordinary cross-scene route.")
                mapping = result["mapping_id"]
                if look == "cyan":
                    video = out / f"{prefix}-bypass.mp4"
                    export(server, media_id, mapping, 0, video)
                    timing[prefix + "-bypass-export"] = video_receipt(ffmpeg, video, out / f"{prefix}-bypass-export.png")
                preview = request(server, "/api/preview", {"mapping_id": mapping, "strength": 1})
                data_png(preview["after"], out / f"{prefix}-{look}-preview.png")
                export_types = ("mp4", "mov") if look == "warm" else ("mp4",)
                for extension in export_types:
                    video = out / f"{prefix}-{look}.{extension}"
                    export(server, media_id, mapping, 1, video)
                    label = prefix + f"-{look}-" + ("export" if extension == "mp4" else "editing")
                    timing[label] = video_receipt(ffmpeg, video, out / (label + ".png"))
            print(prefix, flush=True)
    scores = {}
    stages = ("source", "zero", "tail", "bypass-export", "cyan-preview", "warm-preview", "cyan-export", "warm-export", "warm-editing")
    for case, (_, _, boxes) in CASES.items():
        for suffix in FORMATS:
            images = {(space, stage): read_rgb(out / f"{case}-{suffix}-{space}-{stage}.png")
                      for space in SPACES for stage in stages}
            scores[f"{case}-{suffix}"] = {
                "mae": {stage: metrics(images["srgb", stage], images["p3", stage], boxes) for stage in stages},
                "warm_response": {
                    f"{s}-{path}": response(images[s, f"cyan-{path}"], images[s, f"warm-{path}"], boxes)
                    for s in SPACES for path in ("preview", "export")
                },
            }
    make_sheet(out, CASES)
    result = {"course": subprocess.check_output(["git", "-C", str(course), "rev-parse", "HEAD"],
                                               text=True).strip(),
              "inputs": digest(fixture), "scores": scores, "videos": timing,
              "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name, entry in scores.items():
        print(name, "input", entry["mae"]["source"], "warm MP4", entry["mae"]["warm-export"], flush=True)


def evaluate(baseline, first_attempt, candidate, out):
    reports = [json.loads((run / "results.json").read_bytes()) for run in (baseline, first_attempt, candidate)]
    old, _, new = reports
    if len({row["inputs"] for row in reports}) != 1:
        raise ValueError("Unequal input receipts.")
    old_trigger = False
    failures = []
    for name, case in new["scores"].items():
        lossless = name.endswith("-mkv")
        limits = (1.25, 1.5) if lossless else (2.5, 3.0)
        for stage, row in case["mae"].items():
            if lossless and stage.endswith(("export", "editing")):
                old_row = old["scores"][name]["mae"][stage]
                old_trigger |= old_row["all"] > 1.5 or max(old_row[k] for k in REGIONS[:2]) > 3
            if row["all"] > limits[0] or max(row[k] for k in REGIONS[:2]) > limits[1]:
                failures.append({"case": name, "stage": stage, "observed": row, "limits": limits})
        for pipeline in ("preview", "export"):
            p3 = case["warm_response"][f"p3-{pipeline}"]
            srgb = case["warm_response"][f"srgb-{pipeline}"]
            for region in REGIONS:
                if abs(p3[region] - srgb[region]) > 2:
                    failures.append({"case": name, "stage": pipeline, "region": region,
                                     "response": p3[region], "srgb": srgb[region], "limit": 2})
    unchanged = {}
    for target in baseline.glob("*-srgb-*"):
        match = candidate / target.name
        if target.suffix in (".png", ".mp4", ".mov") and target.is_file() and match.is_file():
            unchanged[target.name] = digest(target) == digest(match)
    if not unchanged or not all(unchanged.values()):
        failures.append({"srgb_changed": [name for name, same in unchanged.items() if not same]})
    for name, timing in new["videos"].items():
        if old["videos"][name] != timing:
            failures.append({"video_receipt_changed": name})
    summary = {"baseline_triggered": old_trigger, "candidate_passed": old_trigger and not failures,
               "failures": failures, "unchanged_srgb": len(unchanged), "unchanged_video_receipts": len(new["videos"]),
               "scores": {key: row["scores"] for key, row in zip(("old", "rgb8_first", "precise"), reports)},
               "report_sha256": {key: digest(path / "results.json") for key, path in
                                  zip(("old", "rgb8_first", "precise"), (baseline, first_attempt, candidate))}}
    out.write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("baseline_triggered", "candidate_passed", "failures",
                                                     "unchanged_srgb", "unchanged_video_receipts")},
                     indent=2), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    factory = sub.add_parser("prepare")
    factory.add_argument("base", type=Path)
    factory.add_argument("ffmpeg", type=Path)
    factory.add_argument("out", type=Path)
    runner = sub.add_parser("render")
    runner.add_argument("course", type=lambda p: Path(p).resolve())
    runner.add_argument("source", type=Path)
    runner.add_argument("out", type=Path)
    runner.add_argument("--reverse", action="store_true")
    checker = sub.add_parser("evaluate")
    for field in ("baseline", "first_attempt", "candidate", "out"):
        checker.add_argument(field, type=Path)
    args = vars(parser.parse_args())
    command = args.pop("command")
    {"prepare": prepare, "render": render, "evaluate": evaluate}[command](**args)
