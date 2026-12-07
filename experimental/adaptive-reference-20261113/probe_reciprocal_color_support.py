"""Render ordinary pairs with a color-supported forward/reverse consistency guard."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_commons_authored_portrait_replay import measure, regions
from probe_jianying_portrait_strength import REGIONS, cheek_warmth, measure_responses, sample
from probe_known_base_removal import reveal
from probe_reference_toned_monochrome import CHECKPOINT, SOURCES, digest, panel, read, save
from segment import Segmenter
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("reciprocal-color-support-protocol.md")
AUTHOR_FOLDER = "repid-replay-c/inputs"
AUTHOR_SHA = {
    "0804-original": "e71007264d895c8ed92803431e61799092c734288da7d59a6813a1350a6b5a40",
    "0804-plus25": "be349f11c3589d49627f568b5178a5505d21b5574bf95be0719ab49b2cabe4f4",
    "1831-original": "e0b03759555bc0d17a729a1b140e967949ff02505a795944c606baab09c61f56",
    "1831-plus25": "a34a522cb464bbe9261bfefc80d9b8200683112c000b2f77dd6dbef9ed209dab",
}
GROS_MANIFEST = "2026-12-07-jianying-gros-second-target-inputs.json"
NATIVE_WARM = {"portrait": 10.47, "gros": 10.15}


def reciprocal(target, forward, reference, backward):
    indices = np.s_[::4, ::4]
    anchors = reference[indices].reshape(-1, 3).astype(float)
    reverse_delta = backward[indices].reshape(-1, 3).astype(float) - anchors
    tree = cKDTree(anchors)
    shape = target.shape
    original = target.reshape(-1, 3).astype(float)
    new_color = forward.reshape(-1, 3).astype(float)
    result = new_color.copy()
    supports = np.zeros(len(result), bool)
    for start in range(0, len(result), 65536):
        part = slice(start, start + 65536)
        colors = new_color[part]
        distance, index = tree.query(colors, k=4, workers=2)
        reliable = distance[:, 0] <= 4
        supports[part] = reliable
        if not reliable.any():
            continue
        radial = distance[reliable]
        kernel = np.exp(-(radial**2 - radial[:, :1]**2) / 32.)
        kernel /= kernel.sum(1, keepdims=True)
        reverse = np.einsum("nk,nkc->nc", kernel, reverse_delta[index[reliable]])
        raw = original[part][reliable]
        delta = colors[reliable] - raw
        denominator = np.maximum(np.sum(delta**2, axis=1), 1.)
        agreed_fraction = np.clip(-np.einsum("nc,nc->n", delta, reverse) / denominator, 0, 1)
        result[part][reliable] = raw + agreed_fraction[:, None] * delta
    return np.rint(result).astype(np.uint8).reshape(shape), supports.reshape(shape[:2])


def render(engine, target, reference, strength):
    if np.array_equal(target, reference):
        return {"13 PNG": target.copy(), "experiment": target.copy()}, np.zeros(target.shape[:2], bool)
    forward = engine.prepare(target, reference).apply(target)
    backward = engine.prepare(reference, target).apply(reference)
    protected, support = reciprocal(target, forward, reference, backward)
    return {"13 PNG": finish_spatial(target, forward, strength),
            "experiment": finish_spatial(target, protected, strength)}, support


def controls(engine):
    target = np.broadcast_to(np.array([83, 104, 123], np.uint8), (16, 16, 3)).copy()
    shift = np.array([12, 3, -8])
    reference = (target + shift).astype(np.uint8)
    consistent, covered = reciprocal(target, reference, reference, target)
    assert covered.all()
    np.testing.assert_array_equal(consistent, reference)
    contradicted, covered = reciprocal(target, reference, reference, reference)
    np.testing.assert_array_equal(contradicted, target)
    distant = np.full(target.shape, 200, np.uint8)
    untouched, covered = reciprocal(target, reference, distant, distant)
    assert not covered.any()
    np.testing.assert_array_equal(untouched, reference)
    matches, _ = render(engine, target, target, .8)
    np.testing.assert_array_equal(matches["experiment"], target)


def pixels_stats(frame, boxes):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, format="PNG")
    return sample(buffer.getvalue(), (frame.shape[1], frame.shape[0]), regions=boxes)


def compare_native(target, frames, boxes):
    raw = pixels_stats(target, boxes)
    results = {}
    for arm in frames["cyan"]:
        before, after = (pixels_stats(frames[label][arm], boxes) for label in ("cyan", "warm"))
        changes = measure_responses(raw, before, after)
        face = ("left_cheek", "right_cheek")
        screens = ("left_screen", "right_screen")
        results[arm] = {
            "cyan_cheek": -sum(changes["cyan_vs_bypass"][side]["red_minus_blue"] for side in face) / 2,
            "warm_cheek": cheek_warmth(changes),
            "pale_cyan_absolute": [abs(changes["cyan_vs_bypass"][side]["red_minus_blue"]) for side in screens],
            "new_endpoints": max(reveal(target, frames[label][arm]) for label in ("cyan", "warm")),
            "changes": changes,
        }
    return results


def author_scores(segmenter, target, desired, frames):
    masks = regions(segmenter, target)
    old_and_new = {}
    for arm in frames["off"]:
        by_zone = {}
        for label in ("whole", "face", "pale"):
            area = masks[label]
            by_zone[label] = {
                "off": measure(frames["off"][arm], target, target, area),
                "on": measure(frames["on"][arm], target, desired, area),
                "switch": measure(frames["on"][arm], target, desired, area, frames["off"][arm]),
            }
        old_and_new[arm] = by_zone
    return old_and_new


def adequate_author(result):
    sections = result["experiment"]
    return all(row["available"] and row["mae"] <= 3
               and (row["projection"] is None or .75 <= row["projection"] <= 1.25)
               and row["new_endpoint_channel_fraction"] <= .01
               for section in sections.values() for row in section.values())


def run(base, docs, out, reverse):
    begun = monotonic()
    engine = SpatialEngine("multiref-v1")
    assert engine.checkpoint_sha == CHECKPOINT
    controls(engine)
    target_files = {name: SOURCES[name] for name in NATIVE_WARM}
    input_files = {**target_files, **{name: SOURCES[name] for name in ("cyan", "cyan-warm")}}
    photos = {name: read(base / path, identity) for name, (path, identity) in input_files.items()}
    author = {name: read(base / AUTHOR_FOLDER / f"{name}.png", checksum) for name, checksum in AUTHOR_SHA.items()}
    gros_manifest = docs / GROS_MANIFEST
    boxes = {"portrait": REGIONS, "gros": json.loads(gros_manifest.read_bytes())["measurement_regions"]}
    out.mkdir()
    receipts, boards = {}, {}
    for name in sorted(NATIVE_WARM, reverse=reverse):
        source = photos[name]
        frames, coverage = {}, {}
        for state, ref in (("cyan", photos["cyan"]), ("warm", photos["cyan-warm"])):
            frames[state], support = render(engine, source, ref, 1.)
            coverage[state] = {"all": float(support.mean()),
                               **{zone: float(support[t:b, l:r].mean()) for zone, (l, t, r, b) in boxes[name].items()}}
            boards[f"{name} {state}"] = {"original": source, "reference": ref, **frames[state]}
        readings = compare_native(source, frames, boxes[name])
        old, new = readings["13 PNG"], readings["experiment"]
        passed = (abs(new["cyan_cheek"]) <= .75 * abs(old["cyan_cheek"])
                  and abs(new["warm_cheek"] - NATIVE_WARM[name]) <= 2
                  and all(x <= y for x, y in zip(new["pale_cyan_absolute"], old["pale_cyan_absolute"], strict=True))
                  and new["new_endpoints"] <= .01)
        receipts[name] = {"coverage": coverage, "metrics": readings, "passes": passed}

    segmenter = Segmenter()
    for name in sorted(("0804", "1831"), reverse=reverse):
        donor = "0804" if name == "1831" else "1831"
        source = author[f"{name}-original"]
        frames, coverage = {}, {}
        for state, suffix in (("off", "original"), ("on", "plus25")):
            reference = author[f"{donor}-{suffix}"]
            frames[state], support = render(engine, source, reference, .8)
            coverage[state] = float(support.mean())
            boards[f"{name} {state}"] = {"original": source, "reference": reference, **frames[state]}
        desired = finish_spatial(source, author[f"{name}-plus25"], .8)
        readings = author_scores(segmenter, source, desired, frames)
        receipts[name] = {"coverage": coverage, "metrics": readings, "passes": adequate_author(readings)}
    for section, frames in boards.items():
        for kind, pixels in frames.items():
            save(out / f"{section.replace(' ', '-')}-{kind.replace(' ', '-')}.png", pixels)
    panel(out / "comparison.png", {key: boards[key] for key in sorted(boards)}, columns=4)
    report = {"protocol_sha256": digest(PROTOCOL), "checkpoint": CHECKPOINT, "inputs": input_files,
              "author_input_sha256": AUTHOR_SHA, "gros_manifest_sha256": digest(gros_manifest),
              "regions": boxes, "cases": receipts, "eligible": all(row["passes"] for row in receipts.values()),
              "outputs_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    seconds = monotonic() - begun
    if seconds > 120:
        raise TimeoutError("Reciprocal color guard exceeded its budget")
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print({k: v["passes"] for k, v in receipts.items()}, f"after {seconds:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "docs", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
