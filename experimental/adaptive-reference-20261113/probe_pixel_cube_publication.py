"""Inspect and replay the captured columns of Pixel Cube Figures 11 and 12."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pypdf import PdfReader
import torch

from audit_opposed_capture_edit_admission import measure
from probe_commons_authored_portrait_replay import admit
from probe_global_warm_light_look_overlap import cohorts, score
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("pixel-cube-publication-protocol.md")
PAPERS = {
    "paper.pdf": "274011a02c92253fb10653bae0f185ce0b2b423e6cb250b8d3513b7fe108e482",
    "preprint.pdf": "aa3b13b6853ee8cdc9658bc003fe483a8a8a37a30ea2f83255db9bf28dd52e2b",
}
# Source IDs in the Input and Ground Truth columns, followed by the frozen cheek boxes.
PAIRS = {
    "f11-1": ("Im12", ("R8", "R13"), ((70, 130, 88, 146), (134, 130, 152, 146))),
    "f11-2": ("Im12", ("R16", "R15"), ((80, 117, 99, 137), (145, 117, 162, 137))),
    "f11-3": ("Im12", ("R24", "R26"), ((69, 142, 88, 161), (130, 143, 148, 161))),
    "f11-4": ("Im12", ("R36", "R32"), ((63, 112, 81, 130), (116, 112, 134, 130))),
    "f12-1": ("Im13", ("R17", "R20"), ((72, 133, 90, 150), (130, 133, 148, 150))),
    "f12-2": ("Im13", ("R12", "R15"), ((82, 117, 100, 136), (146, 116, 163, 135))),
}
SHIRTS = {"f11-2": (96, 227, 123, 245), "f11-4": (82, 225, 110, 245), "f12-2": (99, 233, 125, 248)}
ROLES = ("base-off", "base-on", "captured-off", "captured-on")
LOOKS = ("golden-hour", "cooler")


def crop(frame, box):
    left, top, right, bottom = box
    return frame[top:bottom, left:right]


def load_objects(source):
    readers = []
    for name, expected in PAPERS.items():
        file = source / name
        if digest(file) != expected:
            raise ValueError(f"Changed publication: {name}")
        readers.append(PdfReader(file))
    frames, objects = {}, {}
    for tag, (form, keys, _) in PAIRS.items():
        images, records = [], []
        for key in keys:
            route = [f"/{form}", f"/{key}"]
            first, second = [reader.pages[10].images[route] for reader in readers]
            if first.image.mode != "CMYK" or first.image.tobytes() != second.image.tobytes():
                raise ValueError(f"Unexpected publication color or edition difference for {tag}/{key}")
            images.append(np.asarray(first.image.convert("RGB").resize((256, 256), Image.Resampling.LANCZOS)))
            records.append({"object": route, "size": list(first.image.size), "mode": first.image.mode,
                            "pdf_photo_icc_present": bool(first.image.info.get("icc_profile"))})
        frames[tag], objects[tag] = images, records
    return frames, objects


def zones(tag):
    left, right = PAIRS[tag][2]
    result = {"cheek_left": left, "cheek_right": right}
    if tag in SHIRTS:
        result["light_shirt"] = SHIRTS[tag]
    return result


def geometry(first, second, boxes):
    left, top, _, bottom = boxes["cheek_left"]
    _, _, right, _ = boxes["cheek_right"]
    areas = {
        "face": (left - 15, top - 50, right + 14, bottom + 14),
        "eye_left": (left - 11, top - 43, left + 24, top - 5),
        "eye_right": (right - 26, top - 43, right + 10, top - 5),
    }
    areas.update({name: (x0 - 7, y0 - 8, x1 + 7, y1 + 8) for name, (x0, y0, x1, y1) in boxes.items()
                  if name.startswith("cheek")})
    results = {}
    for name, area in areas.items():
        evidence, passed = admit(crop(first, area), crop(second, area))
        results[name] = dict(evidence, box=list(area), passed=passed)
    return results


def inspect(frames, tables, output, reverse):
    results, views, registered_views = {}, {}, {}
    for name in sorted(frames, reverse=reverse):
        boxes = zones(name)
        first, second = frames[name]
        registration = geometry(first, second, boxes)
        aligned = all(entry["passed"] for entry in registration.values())
        comparisons = {}
        for label, (before, after) in (("input-to-capture", (first, second)), ("capture-to-input", (second, first))):
            comparisons[label] = {}
            for look in LOOKS:
                edited = [apply_table(photo, tables[look]) for photo in (before, after)]
                checks = {}
                for region, box in boxes.items():
                    region_aligned = aligned if region.startswith("cheek") else False
                    chips = [crop(photo, box).astype(np.int16) for photo in (before, after, *edited)]
                    checks[region] = measure(*chips, region_aligned)
                comparisons[label][look] = {"regions": checks, "both_cheeks": all(
                    checks[region]["pixel_admitted"] for region in ("cheek_left", "cheek_right"))}
        results[name] = {"geometry": registration, "aligned": aligned, "measurements": comparisons, "boxes": boxes}
        views[name] = {"input": first, "capture": second}
        registered_views[name] = {}
        for role, rgb in views[name].items():
            image = Image.fromarray(rgb)
            draw = ImageDraw.Draw(image)
            for box in boxes.values():
                draw.rectangle(box, outline=(240, 235, 45), width=1)
            registered_views[name][role] = np.array(image)
    return dict(sorted(results.items())), panel(output / "registered-regions.png", dict(sorted(registered_views.items())))


def workbench(base, frames, look, output, reverse):
    _, _, target, areas, _ = cohorts(base)["gros"]
    target_path = output / "target.png"
    picture = Picture(target_path, save(target_path, target))
    cases, source = {}, {}
    for name in sorted(("f12-1", "f12-2"), reverse=reverse):
        first, second = frames[name]
        source[name] = dict(zip(ROLES, (first, apply_table(first, look), second, apply_table(second, look))))
        references = {}
        for role, photo in source[name].items():
            file = output / f"{name}-{role}.png"
            references[role] = Picture(file, save(file, photo))
        cases[name] = Case(picture, references, {})
    with serving(research13(output / "session")) as server:
        receipt = export_cases(server, output, cases)
    json_to(output / "exports.json", receipt)
    identity = read_export(output / f"identity-{picture.sha256}.png", receipt["identities"][picture.sha256], target.shape)
    np.testing.assert_array_equal(identity, target)
    desired = finish_spatial(target, apply_table(target, look), STRENGTH)
    rows = {}
    for name, state in sorted(receipt["outputs"].items()):
        predictions = {key: read_export(output / "cases" / name / f"{key}.png", value["output"], target.shape)
                       for key, value in state.items()}
        metrics = score(target, desired, predictions, areas)
        board = panel(output / f"{name}-comparison.png", {
            key: {"reference": source[name][key], "target": target, "13": value,
                  "expected": desired if key.endswith("on") else target} for key, value in predictions.items()
        })
        rows[name] = {"regions": metrics, "board": board}
    return rows


def run(base, source, out, reverse):
    out.mkdir()
    torch.set_num_threads(2)
    frames, objects = load_objects(source)
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    measurements, regions_board = inspect(frames, tables, out, reverse)
    json_to(out / "results.json", {
        "protocol": digest(PROTOCOL), "papers": PAPERS, "objects": objects,
        "measurements": measurements, "regions_board": regions_board,
        "workbench": workbench(base, frames, tables["golden-hour"], out, reverse),
    })


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    run(**vars(cli.parse_args()))
