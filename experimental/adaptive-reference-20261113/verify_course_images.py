"""Re-run both product routes over the two pre-frozen local panels.

This test owns the scoring inputs, separately from either inference implementation.
No answer keys, region masks or filenames are supplied to the grade estimator.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

import numpy as np
from PIL import Image

from course_final_store import FinalCourseStore
from spatial_jobs import SpatialJobs
from spatial_render import SpatialEngine


def cases(base, session):
    development = json.loads((base/"inputs.json").read_text(encoding="utf-8"))
    for item in development:
        name = item["id"]
        yield name, base/"A"/(name+".png"), base/"C"/(item["ref"]+".png"), {
            "tone": session/"develop-b2"/(name+".png"), "spatial": base/"m1"/name/"tuned.png"}
    fixed = session/"reserved"
    for item in json.loads((fixed/"design.json").read_text(encoding="utf-8"))["rows"]:
        name = item["id"]
        folder = fixed/"outputs"/name
        yield name, fixed/"A"/(name+".png"), fixed/"C"/(name+".png"), {
            "tone": folder/"candidate.png", "spatial": folder/"tuned.png"}


def wait(jobs, identifier):
    until = time.monotonic() + 90
    while time.monotonic() < until:
        report = jobs.get_job(identifier)
        if report["status"] == "done":
            return jobs.result_file(identifier)
        if report["status"] not in ("queued", "running"):
            raise ValueError(report["error"])
        time.sleep(.02)
    raise TimeoutError("PNG job did not finish")


def verify(store, cases):
    jobs = SpatialJobs(store, temporal=True, mp4_srgb_transfer=True)
    rows = []
    for name, source, reference, answers in cases:
        a, c = store.add_media(source), store.add_media(reference)
        for strategy in ("spatial", "tone"):
            started = time.monotonic()
            record = store.analyze(a["id"], c["id"], strategy=strategy)
            analyzed = time.monotonic()
            job = jobs.start_export(record["id"], a["id"], 1., "png")
            output = wait(jobs, job)
            elapsed = time.monotonic() - started
            with Image.open(output) as image, Image.open(answers[strategy]) as truth:
                rgb = np.asarray(image.convert("RGB"))
                err = np.abs(rgb.astype(np.int16) - np.asarray(truth.convert("RGB")))
            meta = record["diagnostics"]["course"]
            rows.append(dict(id=name, strategy=strategy, route=meta["route"], method=meta.get("method"),
                             cube=store.supports_fixed_cube(record), max_code_delta=int(err.max()),
                             rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                             analysis_seconds=analyzed-started, analyze_and_png_seconds=elapsed,
                             grid_cache=record["cache_hit"]))
        print(name, "max", [r["max_code_delta"] for r in rows[-2:]], flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("development", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as data:
        store = FinalCourseStore(data, SpatialEngine("multiref-v1"), monochrome_reference=True)
        rows = verify(store, cases(args.development, args.session))
        args.result.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        if len(rows) != 134 or any(r["max_code_delta"] or r["route"] != r["strategy"] for r in rows):
            raise SystemExit("Product output differs from frozen evaluation")


if __name__ == "__main__":
    main()
