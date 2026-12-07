"""Produce the local YingSe half of the frozen REPID native comparison."""

from argparse import ArgumentParser
import json
from pathlib import Path
from subprocess import check_output
import sys
from time import monotonic, sleep

import numpy as np

from probe_course_png_cicp import open_rgb, upload
from probe_jianying_course_paired import digest, request, serving
from probe_jianying_portrait_strength import decode


COURSE = "2611e836146a83fc4bdce176fd617cd1f92ce9c2"
AUTHOR_SHA = {
    "0804-original": "e71007264d895c8ed92803431e61799092c734288da7d59a6813a1350a6b5a40",
    "0804-plus25": "be349f11c3589d49627f568b5178a5505d21b5574bf95be0719ab49b2cabe4f4",
    "1831-original": "e0b03759555bc0d17a729a1b140e967949ff02505a795944c606baab09c61f56",
    "1831-plus25": "a34a522cb464bbe9261bfefc80d9b8200683112c000b2f77dd6dbef9ed209dab",
}
VIDEOS = {
    "0804": "191afa11b973ff3050c93ddbcbc07b60ab988bdc0d448b4af4c209af8d73740b",
    "1831": "597b6299b1e3cc2e9e54a73292c6ec6e8ce7c886bb703ab8745b9bb9b110bc43",
}
ROLES = {"off": "original", "on": "plus25"}


def export_clip(server, target, mapping, strength, path):
    job = request(server, "/api/export", {
        "mapping_id": mapping, "media_id": target, "strength": strength, "kind": path.suffix[1:],
    })
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running") and monotonic() < deadline:
        sleep(.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(f"{path.name}: {job['status']} {job.get('error')}")
    path.write_bytes(request(server, job["result_url"]))


def deliver(checkout, fixtures, out, reverse):
    revision = check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if revision != COURSE:
        raise ValueError("Expected the frozen course revision")
    research_path = sys.path[:]
    sys.path[:0] = [str(checkout / "experimental/adaptive-reference-20261113"), str(checkout)]
    try:
        from reference_color_app.media import ffmpeg_path
        from spatial_workbench import make_spatial_workbench

        assert Path(sys.modules["spatial_workbench"].__file__).resolve().is_relative_to(checkout)
        server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True,
                                        consistent_video_colors=True)
        with serving(server):
            for name in sorted(VIDEOS, reverse=reverse):
                source = fixtures / f"{name}-target.mp4"
                if digest(source) != VIDEOS[name]:
                    raise ValueError(f"Changed target video: {source}")
                other = next(key for key in VIDEOS if key != name)
                target = upload(server, source)
                (out / f"{name}-input.png").write_bytes(decode(ffmpeg_path(), source))
                for role in sorted(ROLES, reverse=reverse):
                    ref = upload(server, fixtures / f"{other}-{ROLES[role]}.png")
                    analysis = request(server, "/api/analyze", {
                        "target_id": target, "reference_id": ref, "time_seconds": 1,
                    })
                    mapping = analysis["mapping_id"]
                    exports = {role: .8}
                    if role == "off":
                        exports["bypass"] = 0.
                    for label, strength in exports.items():
                        movie = out / f"{name}-{label}.mp4"
                        export_clip(server, target, mapping, strength, movie)
                        (out / f"{name}-{label}.png").write_bytes(decode(ffmpeg_path(), movie))
                        print(f"YingSe MP4: {name}-{label}", flush=True)
        return server.store.engine.checkpoint_sha
    finally:
        sys.path[:] = research_path


def evaluate(fixtures, out):
    from probe_commons_authored_portrait_replay import measure, regions
    from probe_reciprocal_color_support import adequate_author
    from probe_reference_toned_monochrome import panel, read, save
    from segment import SHA256, Segmenter
    from spatial_render import finish_spatial

    authored = {name: read(fixtures / f"{name}.png", sha) for name, sha in AUTHOR_SHA.items()}
    results, tiles = {}, {}
    segmenter = Segmenter()
    try:
        for name in VIDEOS:
            original = authored[f"{name}-original"]
            desired = finish_spatial(original, authored[f"{name}-plus25"], .8)
            frames = {role: open_rgb(out / f"{name}-{role}.png")
                      for role in ("input", "bypass", "off", "on")}
            if any(frame.shape != original.shape for frame in frames.values()):
                raise ValueError(f"Unexpected target or delivery geometry: {name}")
            masks = regions(segmenter, original)
            zones = {
                region: {
                    "input": measure(frames["input"], original, original, area),
                    "bypass": measure(frames["bypass"], original, original, area),
                    "off": measure(frames["off"], original, original, area),
                    "on": measure(frames["on"], original, desired, area),
                    "switch": measure(frames["on"], original, desired, area, frames["off"]),
                }
                for region, area in masks.items() if region in ("whole", "face", "pale")
            }
            grade = {region: {state: values[state] for state in ("off", "on", "switch")}
                     for region, values in zones.items()}
            results[name] = {"zones": zones, "meets_development_limits": adequate_author({"experiment": grade})}
            save(out / f"{name}-author80.png", desired)
            tiles[name] = {"original": original, "bypass": frames["bypass"], "plain ref 80": frames["off"],
                           "warm ref 80": frames["on"], "author 80": desired}
    finally:
        segmenter.close()
    panel(out / "yingse-and-author.png", tiles)
    return results, SHA256


def run(checkout, fixtures, out, reverse):
    started = monotonic()
    for name, expected in AUTHOR_SHA.items():
        if digest(fixtures / f"{name}.png") != expected:
            raise ValueError(f"Changed author fixture: {name}")
    out.mkdir()
    model = deliver(checkout.resolve(), fixtures, out, reverse)
    results, segmentation = evaluate(fixtures, out)
    payload = {
        "yingse_revision": COURSE, "model_sha256": model, "measurement_mask_sha256": segmentation,
        "analysis_and_frame_seconds": 1, "strength": .8, "input_video_sha256": VIDEOS,
        "input_png_sha256": AUTHOR_SHA, "jianying_measurement": None, "yingse_measurement": results,
        "artifact_sha256": {path.name: digest(path) for path in sorted(out.iterdir()) if path.is_file()},
        "elapsed_seconds": round(monotonic() - started, 3),
    }
    (out / "evidence.json").write_text(json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                       encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("checkout", "fixtures", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
