"""Verify known color operations on reference pixels before cross-scene replay."""
from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, JpegImagePlugin
import torch

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH
from probe_commons_authored_portrait_replay import measure
from probe_openstill_look_intake import apply_table, read_tables
from probe_reference_original_library import (
    REPID_RECEIPT, SOURCES, check_structure, extract_cases, qualify_positive, repid_frame,
)
from probe_repid_shared_temperature_replay import PAIRS
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PREVIOUS = "e8079d89e3ac3d90a264a803bebef4fea5f3784b12a53e0c5330ed1527366a4b"
GRID = 32
JPEG_FINALISTS = 5
BUDGET = 180


def reference_codec(path):
    with Image.open(path) as file:
        if file.format == "PNG" and not file.info.get("icc_profile") and file.getexif().get(274, 1) == 1:
            return "png", {}
        sampling = JpegImagePlugin.get_sampling(file) if file.format == "JPEG" else None
        if (file.format != "JPEG" or file.info.get("icc_profile") or file.getexif().get(274, 1) != 1
                or file.mode != "RGB" or sampling not in (0, 1, 2) or not file.quantization):
            return "unsupported", {}
        return "jpeg", {"qtables": file.quantization, "subsampling": sampling}


def jpeg_roundtrip(rgb, options):
    buffer = BytesIO()
    Image.fromarray(rgb).save(buffer, format="JPEG", **options)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return np.asarray(decoded.convert("RGB"))


def shortlist(original, reference, tables, jpeg):
    height, width = original.shape[:2]
    y = np.linspace(0, height - 1, min(height, GRID), dtype=int)
    x = np.linspace(0, width - 1, min(width, GRID), dtype=int)
    before = original[np.ix_(y, x)]
    after = reference[np.ix_(y, x)]
    scores = []
    for name, table in tables.items():
        if name == "neutral":
            continue
        proposed = apply_table(before, table)
        difference = np.abs(np.subtract(proposed, after, dtype=np.int16))
        scores.append((int(difference.sum()), name))
    return [name for _, name in sorted(scores)[:JPEG_FINALISTS]] if jpeg else [
        name for score, name in scores if score == 0
    ]


def identify(source, reference, codec, options, tables):
    if codec == "unsupported":
        return None, {"route": "unsupported_codec", "checked": 0}

    def observed(frame):
        return jpeg_roundtrip(frame, options) if codec == "jpeg" else frame

    if np.array_equal(observed(source), reference):
        return "identity", {"route": "identity", "checked": 1}
    names = shortlist(source, reference, tables, codec == "jpeg")
    matching = [name for name in names if np.array_equal(observed(apply_table(source, tables[name])), reference)]
    if len(matching) != 1:
        return None, {"route": "ambiguous" if matching else "no_exact_look",
                      "checked": len(names) + 1, "exact": sorted(matching)}
    return matching[0], {"route": "verified_table", "checked": len(names) + 1, "exact": matching}


def grade(target, reference, library, codec, options, previous, tables):
    if np.array_equal(target, reference):
        return target, {"route": "same_image"}
    matches = sorted(name for name, source in library.items()
                     if not np.array_equal(source, target) and check_structure(source, reference))
    if len(matches) != 1 or library[matches[0]].shape != reference.shape:
        return previous, {"route": "reference_unavailable", "matches": matches}
    name, result = identify(library[matches[0]], reference, codec, options, tables)
    result.update(matches=matches, table=name, codec=codec)
    if name == "identity":
        return target, result
    if name is None:
        return previous, result
    return finish_spatial(target, apply_table(target, tables[name]), STRENGTH), result


def checked_receipts(base):
    repid = base / "repid-replay-c"
    warm = base / "shared-warm-look-shading-bend-a"
    receipts = checked_json(repid / "render-receipt.json", REPID_RECEIPT)
    warm_inputs = checked_json(warm / "inputs.json", INPUT_HASH)
    warm_exports = checked_json(warm / "exports.json", EXPORT_HASH)
    return repid, receipts, warm, warm_inputs, warm_exports


def inputs(sources):
    repid, receipts, warm, warm_inputs, warm_exports = sources
    donors = {f"repid-{target}": donor for donor, target in PAIRS}
    for label, role, target, ref, old, stable in extract_cases(*sources):
        if label in donors:
            path = repid / "inputs" / f"{donors[label]}-{role}.png"
        else:
            family, extension = label.split("-")
            path = warm / "inputs" / family / extension / f"{role}.{extension}"
            if digest(path) != warm_inputs[family][extension][role]["input"]:
                raise ValueError(f"Changed input file: {path}")
        yield label, role, target, ref, old, stable, path


def guards(target, ref, library, tables, codec, options, previous, choice):
    result, note = grade(target, target, library, codec, options, previous, tables)
    np.testing.assert_array_equal(result, target)
    identity = note["route"]
    result, note = grade(target, ref, {}, codec, options, previous, tables)
    np.testing.assert_array_equal(result, previous)
    missing = note["route"]
    twins = {**library, "original-copy": library[choice["matches"][0]].copy()}
    result, note = grade(target, ref, twins, codec, options, previous, tables)
    np.testing.assert_array_equal(result, previous)
    return {"same_image": identity, "missing": missing, "ambiguous_original": note}


def run(base, output, reverse):
    started = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    sources = checked_receipts(base)
    repid, receipts, warm, warm_inputs, _ = sources
    old = base / "reference-original-library-a"
    frozen = checked_json(old / "results.json", PREVIOUS)
    library = {name: repid_frame(repid, receipts, name, "original") for name, _ in PAIRS}
    for name in SOURCES:
        library[name] = checked_rgb(warm / "inputs" / name / "png/base-off.png",
                                    warm_inputs[name]["png"]["base-off"]["input"])
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    if reverse:
        tables = dict(reversed(list(tables.items())))
        library = dict(reversed(list(library.items())))
    output.mkdir()
    decisions, control = {}, {}
    for label, role, target, ref, _, _, path in inputs(sources):
        archived = frozen["render"][label][role]
        previous = checked_rgb(old / label / f"{role}.png", archived["sha256"])
        codec, options = reference_codec(path)
        frame, result = grade(target, ref, library, codec, options, previous, tables)
        folder = output / label
        folder.mkdir(exist_ok=True)
        decisions.setdefault(label, {})[role] = {
            "decision": result, "candidate_sha256": save(folder / f"{role}.png", frame),
            "prior_unchanged": bool(np.array_equal(frame, previous)),
            "target_unchanged": bool(np.array_equal(frame, target)),
        }
        if label == "gros-png" and role == "base-on":
            control = guards(target, ref, library, tables, codec, options, previous, result)
    json_to(output / "render-receipt.json", {"decisions": decisions, "controls": control})
    scored = {}
    for label, role, target, ref, normal, _, _ in inputs(sources):
        folder = output / label
        archived = frozen["scores"][label]["scenes"][role]
        desired = checked_rgb(old / label / f"desired-{role}.png", archived["expected_sha256"])
        frame = checked_rgb(folder / f"{role}.png", decisions[label][role]["candidate_sha256"])
        areas = {name: np.asarray(Image.open(old / label / f"area-{name}.png").convert("L")) > 0
                 for name in frozen["scores"][label]["coverage"]}
        for name, mask in areas.items():
            if int(mask.sum()) != frozen["scores"][label]["coverage"][name]:
                raise ValueError(f"Scoring mask changed: {label}/{name}")
        metrics = {"13": archived["metrics"]["13"], "half": archived["metrics"]["half"],
                   "previous": archived["metrics"]["candidate"],
                   "candidate": {name: measure(frame, target, desired, mask) for name, mask in areas.items()}}
        passed = qualify_positive(metrics) if role in ("plus25", "base-on") else None
        scored.setdefault(label, {})[role] = {"picture_pass": passed, "metrics": metrics}
        if role in ("base-on", "base-off", "plus25", "captured-on"):
            panel(folder / f"compare-{role}.png", {
                role: {"reference": ref, "target": target, "13": normal, "candidate": frame, "expected": desired}})
        if monotonic() - started > BUDGET:
            raise TimeoutError("Exceeded fixed run budget")
    ready = all(row["picture_pass"] for group in scored.values() for row in group.values()
                if row["picture_pass"] is not None)
    retention = all(
        group["original"]["target_unchanged"] and group["plus25"]["prior_unchanged"]
        for label, group in decisions.items() if label.startswith("repid-")
    )
    controlled = all(
        group["base-on"]["decision"]["table"] == "golden-hour" and group["base-off"]["target_unchanged"]
        and group["captured-off"]["prior_unchanged"] for label, group in decisions.items()
        if not label.startswith("repid-")
    )
    result = {"native_lookup": controlled, "unknown_author_replay_retained": retention,
              "positive_gate": ready, "closed_development_gate": ready and controlled and retention,
              "decisions": decisions, "controls": control, "scores": scored}
    json_to(output / "results.json", result)
    print(f"Elapsed {monotonic() - started:.2f}s. Development gate: {result['closed_development_gate']}.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
