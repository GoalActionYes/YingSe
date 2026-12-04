
"""Measure cross-scenario transfer on two frozen portraits and two native film stocks."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


STOCKS = ("portra", "velvia")
STATES = ("clean", *STOCKS)
ROOT = Path(__file__).resolve().parent
REGIONS = ROOT / "lumiere-portrait-stock-regions.json"
PROTOCOL = ROOT / "lumiere-portrait-stock-protocol.md"


def text_digest(path):
    return sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def load_pictures(source, out):
    manifest = json.loads((source / "receipt.json").read_bytes())
    pictures, alignment = {}, {}
    for name, recorded in manifest["photos"].items():
        current = {state: Picture(source / recorded[state]["file"], recorded[state]["sha256"]) for state in STATES}
        original = pixels(current["clean"])
        dimensions = (original.shape[1], original.shape[0])
        if dimensions != (733, 1100):
            raise ValueError(f"Unexpected coordinates for {name}")
        opening = recorded["clean"]["state"]
        if opening["grainSeed"] != 314159 or opening["filmStockId"] is not None:
            raise ValueError(f"Unexpected clean render state for {name}")
        pictures[name] = current
        alignment[name] = {}
        for stock in STOCKS:
            state = recorded[stock]["state"]
            differences = {key for key in opening.keys() | state.keys() if opening.get(key) != state.get(key)}
            if differences != {"filmStockId"}:
                raise ValueError(f"Unexpected renderer changes for {name}/{stock}")
            edited = pixels(current[stock])
            geometry, admitted = admit(original, edited)
            alignment[name][stock] = {"admitted": admitted, "geometry": geometry}
    json_to(out / "admission.json", alignment)
    if not all(row["admitted"] for stocks in alignment.values() for row in stocks.values()):
        raise ValueError("At least one native before/after pair failed registration")
    source_hashes = {name: {state: pic.sha256 for state, pic in group.items()} for name, group in pictures.items()}
    return pictures, {"tool": manifest["tool"], "raw": manifest["source"], "images": source_hashes}


def score(frames, original, truth, areas, controls=None):
    return {method: {area: measure(frame, original, truth, mask,
                                    None if controls is None else controls[method])
                     for area, mask in areas.items()}
            for method, frame in frames.items()}


def exports_for(output, receipts, target, ref, shape):
    return {version: read_export(output / version / "cases" / target / f"{ref}.png",
                                 receipt["outputs"][target][ref]["output"], shape)
            for version, receipt in receipts.items()}


def run(source, output, reverse):
    torch.set_num_threads(4)
    output.mkdir()
    pictures, sources = load_pictures(source, output)
    bounds = json.loads(REGIONS.read_bytes())
    names = tuple(sorted(pictures, reverse=reverse))
    if len(names) != 2 or set(names) != set(bounds):
        raise ValueError("Expected two portraits with predeclared regions")
    phases = STATES[::-1] if reverse else STATES
    cases = {name: Case(pictures[name]["clean"], {state: pictures[other][state] for state in phases}, {})
             for name, other in zip(names, reversed(names), strict=True)}
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    records, product_boards, diagnostic_boards = {}, {}, {}
    for name, other in zip(names, reversed(names), strict=True):
        case = cases[name]
        original = pixels(case.target)
        for version, receipt in receipts.items():
            sha = case.target.sha256
            frame = read_export(output / version / f"identity-{sha}.png", receipt["identities"][sha], original.shape)
            np.testing.assert_array_equal(frame, original)
        area_masks = areas_for(original, bounds[name])
        inputs = {}
        for state in phases:
            frames = exports_for(output, receipts, name, state, original.shape)
            frames["half"] = finish_spatial(original, frames["13"], .5)
            save(output / f"{name}-{state}-half.png", frames["half"])
            inputs[state] = frames
        for state in phases:
            reference = pixels(pictures[other][state])
            truth = finish_spatial(original, pixels(pictures[name][state]), STRENGTH)
            frames = inputs[state]
            absolute = score(frames, original, truth, area_masks)
            change = score(frames, original, truth, area_masks, inputs["clean"]) if state != "clean" else None
            passed = {method: passed_image(value) and (change is None or passed_image(change[method]))
                      for method, value in absolute.items()}
            if state == "clean":
                paired, fit = original, {"accepted": True, "identity": True}
            else:
                paired, fit = replay(pixels(pictures[other]["clean"]), reference, original)
            diagnostic = {"fit": fit, "pass": False}
            if paired is not None:
                paired_scores = score({"paired": paired}, original, truth, area_masks)["paired"]
                diagnostic.update({"scores": paired_scores, "pass": passed_image(paired_scores),
                                   "sha256": save(output / f"{name}-{state}-paired.png", paired)})
            records[f"{name}-from-{other}-{state}"] = {"absolute": absolute, "edit_response": change,
                                                       "passes": passed, "paired_diagnostic": diagnostic}
            key = f"{name}-from-{other}-{state}"
            product_boards[key] = {"original": original, "reference": reference, "stable": frames["stable"],
                                   "13": frames["13"], "half": frames["half"]}
            board = {"original": original, "reference": reference, "13": frames["13"]}
            if paired is not None:
                board["paired"] = paired
            board["expected"] = truth
            diagnostic_boards[key] = board
    json_to(output / "results.json", {"states": records, "inputs": sources, "protocol_sha256": text_digest(PROTOCOL),
                                      "regions_sha256": text_digest(REGIONS),
                                      "model": {"stable": STABLE_SHA, "13": CHECKPOINT}, "strength": STRENGTH,
                                      "product_panel_sha256": panel(output / "compare.png", dict(sorted(product_boards.items()))),
                                      "diagnostic_panel_sha256": panel(output / "compare-diagnostic.png",
                                                                        dict(sorted(diagnostic_boards.items())))})
    for case, record in sorted(records.items()):
        print(case, record["passes"], "known pair", record["paired_diagnostic"]["pass"], flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.output, args.reverse)


if __name__ == "__main__":
    main()
