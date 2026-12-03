"""Compare a published batch grade using the ordinary local two-image export path."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit, replay
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13, stable
from spatial_render import finish_spatial


PDF_SHA = "0c9431f7f229b88a12c9affde56044919c6831903064be775973eafc98807d12"
PAGE_SHA = "7801af3920c162ad71c91e91ede449a5618b94c87412eff6a4cbdc4d04dc4d70"
PROTOCOL = Path(__file__).with_name("shutter-lucas-shared-grade-protocol.md")
# First origin, second origin, and common size in the 1,500 x 2,000 rendered page.
CROPS = {
    "forest": ((241, 604), (244, 1299), (195, 296)),
    "wall": ((483, 670), (486, 1365), (253, 166)),
    "leaf-carry": ((787, 604), (790, 1299), (194, 296)),
    "leaf-seated": ((1059, 604), (1062, 1299), (193, 296)),
    "woods": ((242, 922), (245, 1617), (194, 296)),
    "shirt": ((515, 923), (518, 1618), (192, 294)),
    "fireplace": ((788, 923), (790, 1618), (193, 294)),
    "dance": ((1029, 989), (1032, 1684), (251, 165)),
}
AREAS = {
    "wall": {"skin": (589, 701, 599, 715), "pale": (670, 700, 721, 767)},
    "shirt": {"skin": (601, 1029, 617, 1045), "pale": (603, 1149, 630, 1193)},
}
DIRECTIONS = (("wall", "shirt"), ("shirt", "wall"))


def crop_inputs(source, output, reverse):
    pdf, page = source / "20-12-source.pdf", source / "page-160.png"
    if pdf.stat().st_size != 34593750 or digest(pdf) != PDF_SHA or digest(page) != PAGE_SHA:
        raise ValueError("Unexpected PDF or rendered page")
    photos, pictures, evidence = {}, {}, {}
    with Image.open(page) as sheet:
        if sheet.mode != "RGB" or sheet.size != (1500, 2000):
            raise ValueError("Use the fixed 200 DPI RGB rendering")
        for name in reversed(CROPS) if reverse else CROPS:
            before, after, (width, height) = CROPS[name]
            photos[name], pictures[name], records = {}, {}, {}
            for state, (x, y) in (("before", before), ("after", after)):
                coordinates = (x, y, x + width, y + height)
                frame = np.asarray(sheet.crop(coordinates))
                path = output / f"{name}-{state}.png"
                identity = save(path, frame)
                photos[name][state], pictures[name][state] = frame, Picture(path, identity)
                records[state] = {"bounds": coordinates, "sha256": identity}
            metrics, accepted = admit(photos[name]["before"], photos[name]["after"])
            evidence[name] = {"files": records, "alignment": metrics, "admitted": accepted}
    return photos, pictures, evidence


def area_masks(name, shape):
    x, y = CROPS[name][0]
    masks = {"whole": np.ones(shape, dtype=bool)}
    for zone, (left, top, right, bottom) in AREAS[name].items():
        mask = np.zeros(shape, dtype=bool)
        mask[top-y:bottom-y, left-x:right-x] = True
        masks[zone] = mask
    return masks


def score_direction(name, reference, photos, receipt, root):
    originals = photos[name]
    before = originals["before"]
    truth = finish_spatial(before, originals["after"], STRENGTH)
    zones = area_masks(name, before.shape[:2])
    paired, fit = replay(photos[reference]["before"], photos[reference]["after"], before)
    states, state_frames = {}, {}
    for state, answer in (("before", before), ("after", truth)):
        frames = {}
        for model, result in receipt.items():
            info = result["outputs"][name][state]
            path = root / model / "cases" / name / f"{state}.png"
            frames[model] = read_export(path, info["output"], tuple(info["shape"]))
        frames["half"] = finish_spatial(before, frames["13"], .5)
        if state == "after" and paired is not None:
            frames["paired-reference"] = paired
        state_frames[state] = frames
        scores = {model: {zone: measure(frame, before, answer, mask) for zone, mask in zones.items()}
                  for model, frame in frames.items()}
        states[state] = {"scores": scores, "passed": {model: passed_image(row) for model, row in scores.items()}}
        for model, frame in frames.items():
            if model in ("half", "paired-reference"):
                states[state].setdefault("generated", {})[model] = save(root / f"{name}-{state}-{model}.png", frame)

    edited, unedited = state_frames["after"], state_frames["before"]
    board = {
        f"{name} edited": {"target": before, "reference": photos[reference]["after"],
                           "stable": edited["stable"], "13": edited["13"], "author-80": truth},
        f"{name} controls": {"raw-reference": photos[reference]["before"],
                             "stable-raw-ref": unedited["stable"], "13-raw-ref": unedited["13"],
                             "13-half": edited["half"]},
    }
    if paired is not None:
        board[f"{name} controls"]["paired-reference"] = paired
    target_hashes = {model: result["targets"][name] for model, result in receipt.items()}
    identity = {}
    for model, source_hash in target_hashes.items():
        result = receipt[model]
        sample = read_export(root / model / f"identity-{source_hash}.png",
                             result["identities"][source_hash], before.shape)
        identity[model] = bool(np.array_equal(sample, before))
    increment = {}
    for model in receipt:
        increment[model] = {zone: measure(edited[model], before, truth, area, before=unedited[model])
                            for zone, area in zones.items()}
    return {"reference": reference, "states": states, "identity": identity,
            "paired_fit": fit, "reference_edit_increment": increment,
            "author_80": save(root / f"{name}-author-80.png", truth)}, board


def run(source, out, reverse):
    torch.set_num_threads(2)
    out.mkdir()
    inputs = out / "inputs"
    inputs.mkdir()
    photos, pictures, alignment = crop_inputs(source, inputs, reverse)
    result = {"pdf_sha256": PDF_SHA, "page_sha256": PAGE_SHA, "protocol_sha256": digest(PROTOCOL),
              "alignment": alignment, "strength": STRENGTH, "research_checkpoint": CHECKPOINT, "cases": {}}
    if not all(alignment[name]["admitted"] for name in AREAS):
        json_to(out / "results.json", result)
        print({name: row["alignment"] for name, row in alignment.items()}, flush=True)
        return
    cases = {name: Case(pictures[name]["before"], pictures[reference], {})
             for name, reference in (reversed(DIRECTIONS) if reverse else DIRECTIONS)}
    exports = {}
    for model, factory in (("stable", stable), ("13", research13)):
        root = out / model
        root.mkdir()
        with serving(factory(root)) as server:
            exports[model] = export_cases(server, root, cases)
    json_to(out / "exports.json", exports)
    boards = {}
    for name, reference in DIRECTIONS:
        result["cases"][name], tiles = score_direction(name, reference, photos, exports, out)
        boards.update(tiles)
    result["board"] = panel(out / "compare.png", boards)
    json_to(out / "results.json", result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.out, args.reverse)