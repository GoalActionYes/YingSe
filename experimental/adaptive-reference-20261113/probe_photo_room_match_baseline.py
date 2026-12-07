"""Replay the pinned open Photo Room matcher on consumed YingSe development inputs."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

import numpy as np
from PIL import Image

from probe_cave_face_print_matched_light import score as cave_score
from probe_display_p3_video import CASES
from probe_reciprocal_color_support import adequate_author, author_scores, compare_native, NATIVE_WARM
from probe_reference_toned_monochrome import digest, panel, save
from segment import Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("photo-room-match-baseline-protocol.md")
UPSTREAM_MANIFEST = "f213333cb41932576210f6652a9f1493b74773b13b67027728c3d85434b53e36"
INPUT_RECEIPTS = {
    "portrait": ("reciprocal-color-support-20261207-a", "results.json",
                 "7ead824f19f86a8a6d2f4abaf65ea26c1cd4f9198cd2f419cb1aa04e686d9d97"),
    "cave": ("cave-face-print-quarter-light-20261207-a", "results.json",
             "ca00381790fe058434fb8036d80ef28af0856381a416897fa24abfdebc3e9670"),
}
CHART = "jianying-course-aligned-fallback-20261207/chart"


# Run in a separate interpreter because upstream's colour.py is unrelated to colour-science.
DRIVER = r"""
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
import numpy as np
from PIL import Image
import matchlook

def pixels(path):
    with Image.open(path) as source:
        return np.array(source.convert("RGB"),np.float32)/255

results={}
for task in json.load(sys.stdin):
    target = pixels(task["target"])
    reference = pixels(task["reference"])
    profile = matchlook.derive(target, reference)
    full = matchlook.render(target, profile["values"])
    if full.shape != target.shape or not np.isfinite(full).all():
        raise ValueError(f"Invalid full-strength output for {task['name']}")
    clipped = np.rint(np.clip(full,0,1)*255).astype(np.uint8)
    Image.fromarray(clipped).save(task["out"])
    results[task["name"]] = profile["report"]
print(json.dumps(results, sort_keys=True, allow_nan=False))
"""


def pixels(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def validate_upstream(source):
    manifest = source / "source.json"
    if digest(manifest) != UPSTREAM_MANIFEST:
        raise ValueError("Changed upstream manifest")
    doc = json.loads(manifest.read_bytes())
    for name, record in doc["files"].items():
        path = source / name
        if digest(path) != record["sha256"] or path.stat().st_size != record["size"]:
            raise ValueError(f"Changed upstream file: {name}")
    return doc["revision"]


def load_receipts(base):
    receipts, folders = {}, {}
    for study, (folder, file, checksum) in INPUT_RECEIPTS.items():
        folders[study] = where = base / folder
        path = where / file
        if digest(path) != checksum:
            raise ValueError(f"Changed reference study: {study}")
        reports = json.loads(path.read_bytes())
        state_hashes = reports.get("outputs_sha256", reports.get("png_sha256"))
        for name, identity in state_hashes.items():
            if digest(where / name) != identity:
                raise ValueError(f"Changed previous result: {name}")
        receipts[study] = reports
    return receipts, folders


def tests(base, folders):
    recorded, cave = folders["portrait"], folders["cave"]
    authored = base / "repid-replay-c/inputs"
    chart = base / CHART
    pairs = {}
    for name in ("gros", "portrait"):
        for state in ("cyan", "warm"):
            pairs[f"{name}-{state}"] = (recorded / f"{name}-{state}-original.png", recorded / f"{name}-{state}-reference.png")
        for state in ("D65", "A", "digital"):
            pairs[f"cave-{name}-{state}"] = (cave / f"{name}-original.png", cave / f"reference-{state}.png")
        src = recorded / f"{name}-cyan-original.png"
        pairs[f"{name}-identity"] = (src, src)
    for name, other in (("0804", "1831"), ("1831", "0804")):
        target = authored / f"{name}-original.png"
        for state, tag in (("off", "original"), ("on", "plus25")):
            pairs[f"author-{name}-{state}"] = (target, authored / f"{other}-{tag}.png")
    pairs["chart-warm"] = (chart / "source-1s.png", chart / "reference.png")
    pairs["chart-identity"] = (chart / "source-1s.png", chart / "source-1s.png")
    return pairs


def assess_native(name, pairs, out, reference, previous, boards):
    target = pixels(pairs[f"{name}-cyan"][0])
    modes = {role: pixels(out / f"{name}-{role}-full.png") for role in ("cyan", "warm")}
    prior = previous["metrics"]["13 PNG"]
    readings = {}
    for level in range(0, 101, 10):
        blended = {role: {"Photo Room": finish_spatial(target, frame, level/100)} for role, frame in modes.items()}
        result = compare_native(target, blended, reference)["Photo Room"]
        good = abs(result["warm_cheek"] - NATIVE_WARM[name]) <= 2.
        result["warmth_matches"] = good
        result["passes"] = (good and abs(result["cyan_cheek"]) <= .75 * abs(prior["cyan_cheek"])
                            and result["new_endpoints"] <= .01 and all(a <= b for a, b in
                            zip(result["pale_cyan_absolute"], prior["pale_cyan_absolute"], strict=True)))
        readings[level] = result
    closest = min(readings, key=lambda level: (abs(readings[level]["warm_cheek"] - NATIVE_WARM[name]), level))
    for role, value in modes.items():
        blended = finish_spatial(target, value, closest/100)
        save(out / f"{name}-{role}-closest.png", blended)
        boards[f"{name} {role}"] = {"original": target, "reference": pixels(pairs[f"{name}-{role}"][1]),
                                    "13 100": pixels(pairs[f"{name}-{role}"][0].with_name(f"{name}-{role}-13-PNG.png")),
                                    "Photo Room matched": blended}
    return {"by_level": readings, "baseline": prior, "closest_level": closest,
            "passing_levels": [level for level, row in readings.items() if row["passes"]]}


def assess_other(base, folders, pairs, out):
    test_cave, test_authors, boards = {}, {}, {}
    for name in CASES:
        target = pixels(pairs[f"cave-{name}-D65"][0])
        expected = pixels(folders["cave"] / f"{name}-digital-desired.png")
        frames = {state: finish_spatial(target, pixels(out / f"cave-{name}-{state}-full.png"), .8)
                  for state in ("D65", "A", "digital")}
        test_cave[name] = cave_score(target, frames, expected, CASES[name][2])
        for key, frame in frames.items():
            save(out / f"cave-{name}-{key}-80.png", frame)
        boards[f"{name} cave"] = {"original": target, "D65": frames["D65"], "light": frames["A"],
                                  "digital": frames["digital"], "digital expected": expected}
    segmenter = Segmenter()
    for name in ("0804", "1831"):
        tgt_path = pairs[f"author-{name}-on"][0]
        target = pixels(tgt_path)
        truth = finish_spatial(target, pixels(tgt_path.with_name(f"{name}-plus25.png")), .8)
        frames = {}
        for state in ("off", "on"):
            grade = finish_spatial(target, pixels(out / f"author-{name}-{state}-full.png"), .8)
            save(out / f"author-{name}-{state}-80.png", grade)
            frames[state] = {"experiment": grade}
        metrics = author_scores(segmenter, target, truth, frames)
        test_authors[name] = {"scores": metrics["experiment"], "passes": adequate_author(metrics)}
        boards[f"{name} author"] = {"original": target, "off": frames["off"]["experiment"],
                                    "on": frames["on"]["experiment"], "expected": truth}
    chart = base / CHART
    chart_reference = pixels(chart / "reference.png").astype(np.int16)
    chart_scores = {arm: float(np.abs(pixels(path).astype(np.int16) - chart_reference).mean())
                    for arm, path in (("photo_room", out / "chart-warm-full.png"), ("yingse", chart / "yingse-100-1s.png"),
                                      ("jianying", chart / "jianying-100-1s.png"))}
    identity = {key: float(np.abs(pixels(path[0]).astype(np.int16) - pixels(out / f"{key}-full.png")).mean())
                for key, path in pairs.items() if key.endswith("identity")}
    return {"cave": test_cave, "authors": test_authors, "chart_mae": chart_scores, "identity_mae": identity}, boards


def run(base, source, out, reverse):
    started = monotonic()
    revision = validate_upstream(source)
    archives, folders = load_receipts(base)
    pairs = tests(base, folders)
    out.mkdir()
    jobs = [{"name": key, "target": str(pairs[key][0]), "reference": str(pairs[key][1]),
             "out": str(out / f"{key}-full.png")} for key in sorted(pairs, reverse=reverse)]
    result = subprocess.check_output([sys.executable, "-c", DRIVER, str(source.resolve())],
                                     input=json.dumps(jobs), text=True, encoding="utf-8", timeout=90)
    steps = json.loads(result)
    boards = {}
    study = {name: assess_native(name, pairs, out, archives["portrait"]["regions"][name],
                                archives["portrait"]["cases"][name], boards) for name in ("portrait", "gros")}
    jointly = set.intersection(*(set(row["passing_levels"]) for row in study.values()))
    other, other_boards = assess_other(base, folders, pairs, out)
    panel(out / "portrait-comparison.png", boards, columns=4)
    panel(out / "cave-author-comparison.png", other_boards)
    paths = {name: {"target": digest(t), "reference": digest(r)} for name, (t, r) in pairs.items()}
    report = {"protocol_sha256": digest(PROTOCOL), "photo_room_revision": revision,
              "photo_room_source_manifest_sha256": UPSTREAM_MANIFEST, "inputs_sha256": paths,
              "native": study, "jointly_passing_levels": sorted(jointly), "other_controls": other,
              "steps": steps, "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Photo Room comparison exceeded its budget")
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print("Jointly passing strengths:", sorted(jointly), f"after {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
