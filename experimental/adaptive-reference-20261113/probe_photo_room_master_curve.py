"""Disable only the master curve while Photo Room estimates its color controls."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

import numpy as np

from probe_photo_room_match_baseline import (
    CHART, assess_native, assess_other, load_receipts, pixels, tests, validate_upstream,
)
from probe_reference_toned_monochrome import digest, panel


PARENT = "70d624c21d3451e353e6477977c49d2e5fb06eda4fca33753b6a489a08bc48ae"
PROTOCOL = Path(__file__).with_name("photo-room-master-curve-protocol.md")
LUMA = np.array((0.2126, 0.7152, 0.0722))

DRIVER = r"""
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, sys.argv[1])
import numpy as np
from PIL import Image
import matchlook

def pixels(path):
    with Image.open(path) as im:
        return np.array(im.convert("RGB"), dtype=np.float32) / 255

def render(target, values):
    graded = matchlook.render(target, values)
    if graded.shape != target.shape or not np.isfinite(graded).all():
        raise ValueError("Invalid renderer output")
    return np.rint(np.clip(graded, 0, 1) * 255).astype(np.uint8)

def identity_master(table, xs, strength=1.0):
    if tuple(xs) != matchlook.CURVE_KNOTS or strength != 1.0:
        raise ValueError("Unexpected main curve contract")
    return [[float(x), float(x)] for x in xs]

result = {}
for job in json.load(sys.stdin):
    target, reference = pixels(job["target"]), pixels(job["reference"])
    stock = matchlook.derive(target, reference)["values"]
    expected = np.rint(pixels(job["expected"]) * 255).astype(np.uint8)
    np.testing.assert_array_equal(render(target, stock), expected)
    with patch.object(matchlook, "_knots", wraps=identity_master) as master:
        tested = matchlook.derive(target, reference)["values"]
        if master.call_count != 1:
            raise ValueError("Expected exactly one master curve")
    knots = tested["tone_curve"]["points"]["rgb"]
    if any(x != y for x, y in knots):
        raise ValueError("Master curve was not neutral")
    Image.fromarray(render(target, tested)).save(job["output"])
    result[job["name"]] = {
        "master_points_stock": stock["tone_curve"]["points"]["rgb"],
        "master_points_neutral": knots,
    }
print(json.dumps(result, sort_keys=True, allow_nan=False))
"""


def prepare(base, parent, output, reverse):
    receipt = parent / "results.json"
    if digest(receipt) != PARENT:
        raise ValueError("Changed Photo Room parent receipt")
    prior = json.loads(receipt.read_bytes())
    archives, folders = load_receipts(base)
    pairs = tests(base, folders)
    jobs = []
    for name in sorted(pairs, reverse=reverse):
        target, reference = pairs[name]
        if prior["inputs_sha256"][name] != {"target": digest(target), "reference": digest(reference)}:
            raise ValueError(f"Changed paired input: {name}")
        leaf = f"{name}-full.png"
        saved = parent / leaf
        if digest(saved) != prior["png_sha256"][leaf]:
            raise ValueError(f"Changed saved stock output: {leaf}")
        jobs.append({"name": name, "target": str(target), "reference": str(reference),
                     "expected": str(saved), "output": str(output / leaf)})
    for name in ("gros", "portrait"):
        leaf = f"cave-{name}-D65-80.png"
        if digest(parent / leaf) != prior["png_sha256"][leaf]:
            raise ValueError(f"Changed saved stock control: {leaf}")
    return prior, archives, folders, pairs, jobs


def luma_diagnostics(parent, folders, output):
    evidence = {}
    for case in ("gros", "portrait"):
        original = pixels(folders["cave"] / f"{case}-original.png")
        leaf = f"cave-{case}-D65-80.png"
        frames = {"original": original, "course_research": pixels(folders["cave"] / f"{case}-D65.png"),
                  "stock": pixels(parent / leaf), "neutral_master": pixels(output / leaf)}
        original_level = float(original.mean(axis=(0, 1)) @ LUMA)
        evidence[case] = {
            label: {"mean_luma": float(image.mean(axis=(0, 1)) @ LUMA),
                    "rgb_mae": float(np.abs(image.astype(np.int16) - original).mean())}
            for label, image in frames.items()
        }
        result = evidence[case]
        before = abs(result["stock"]["mean_luma"] - original_level)
        after = abs(result["neutral_master"]["mean_luma"] - original_level)
        result["fraction_luma_offset_removed"] = 1 - after / before
    return evidence


def compact_native(native):
    for case in native.values():
        del case["baseline"]["changes"]
        for level in case["by_level"].values():
            del level["changes"]
    return native


def run(base, source, parent, out, reverse):
    started = monotonic()
    revision = validate_upstream(source)
    prior, archives, folders, pairs, jobs = prepare(base, parent, out, reverse)
    out.mkdir()
    result = subprocess.check_output(
        [sys.executable, "-c", DRIVER, str(source.resolve())], input=json.dumps(jobs),
        text=True, encoding="utf-8", timeout=90,
    )
    knots = json.loads(result)
    portrait_boards = {}
    native = {
        name: assess_native(name, pairs, out, archives["portrait"]["regions"][name],
                            archives["portrait"]["cases"][name], portrait_boards)
        for name in ("portrait", "gros")
    }
    joint = sorted(set.intersection(*(set(row["passing_levels"]) for row in native.values())))
    for label, row in portrait_boards.items():
        case, phase = label.split()
        leaf = f"{case}-{phase}-closest.png"
        if digest(parent / leaf) != prior["png_sha256"][leaf]:
            raise ValueError("Changed prior portrait board input")
        row["neutral master matched"] = row.pop("Photo Room matched")
        row["stock matched"] = pixels(parent / leaf)
    panel(out / "portrait-comparison.png", portrait_boards, columns=5)
    controls, boards = assess_other(base, folders, pairs, out)
    for name in ("gros", "portrait"):
        boards[f"{name} cave"]["stock D65"] = pixels(parent / f"cave-{name}-D65-80.png")
    chart = base / CHART
    boards["same scene chart"] = {
        "reference": pixels(chart / "reference.png"),
        "stock": pixels(parent / "chart-warm-full.png"),
        "neutral master": pixels(out / "chart-warm-full.png"),
        "course": pixels(chart / "yingse-100-1s.png"),
    }
    panel(out / "cave-author-chart.png", boards, columns=6)
    luma = luma_diagnostics(parent, folders, out)
    eligible = bool(joint and all(case["passes"] for case in controls["cave"].values())
                    and all(case["passes"] for case in controls["authors"].values())
                    and controls["chart_mae"]["photo_room"] <= controls["chart_mae"]["yingse"]
                    and not any(controls["identity_mae"].values()))
    evidence = {
        "eligible": eligible, "photo_room_revision": revision, "parent_receipt_sha256": PARENT,
        "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
        "stock_preserved": len(jobs), "master_curves": knots, "native": compact_native(native),
        "jointly_passing_levels": joint, "luma_diagnostics": luma, "controls": controls,
        "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))},
    }
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Exceeded the fixed comparison budget")
    (out / "results.json").write_text(json.dumps(evidence, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"{len(jobs)} stock frames reproduced, shared strengths {joint}, eligible {eligible}, {elapsed:.2f} s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "parent", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
