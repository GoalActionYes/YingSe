"""Recheck fixed small-preview sampling on additional scenes and authored styles."""
from argparse import ArgumentParser
from dataclasses import dataclass
from pathlib import Path
import json

import numpy as np

from probe_aligned_cubic_pilot import thumbnail_pair
from probe_authored_sparse_correspondence import fit
from probe_film_name_look_identity import CONTROL_ZONES
from probe_leniwiec_paired_replay import BOUNDS, PARENT_SHA, VIEWS, gate
from probe_lutbench_shared_look_coverage import measure
from probe_pixls_creator_gold200 import REGIONS
from probe_preview_sampling_mix import by_variation
from probe_rawmakase_warm_portraits import areas_for
from probe_reference_edge_curvature import jpeg
from probe_repid_near_endpoint import ARCHIVE_SHA, AREAS_SHA, LUMA, ZONES as REPID_ZONES
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_portrait_published_edits import diagnose_alignment
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial

GRAIN_SHA = "59c56f84dfe2223d521f458c4bedc19921889fe5beb4a360c1804b33c62c0d00"
THUMB_ARMS = ("old256", "uniform", "low-variation")
ENCODINGS = ("png", "jpeg95")


@dataclass(frozen=True)
class Photo:
    path: Path
    sha256: str

    def read(self):
        return checked_rgb(self.path, self.sha256)


@dataclass(frozen=True)
class Check:
    key: str
    group: str
    off: Photo
    on: Photo
    reference_off: Photo
    reference_on: Photo
    zones: tuple[str, ...]
    bounds: dict
    mask_file: Photo | None = None


def cases(base):
    repid = base / "repid-held-targets-a"
    source = checked_json(repid / "results.json", ARCHIVE_SHA)
    rows = []
    for key, row in sorted(source["pairs"].items()):
        target, reference = row["target"], row["source"]
        loaded = [Photo(repid / "inputs" / f"{name}-{phase}.png", source["inputs"][f"{name}-{phase}"]["png"])
                  for name in (target, reference) for phase in ("original", "plus25")]
        rows.append(Check(key, "repid", *loaded, REPID_ZONES, {},
                          Photo(repid / key / "areas.npz", AREAS_SHA[target])))

    grain = base / "film-name-look-identity-20261206-a"
    grain_index = checked_json(grain / "canonical-results.json", GRAIN_SHA)["native"]
    grain_bounds = json.loads(REGIONS.read_bytes())
    leniwiec = base / "leniwiec-film-stock-20261205-a"
    leniwiec_index = checked_json(leniwiec / "results.json", PARENT_SHA)["native"]
    for group, root, index, bounds, zones in (
        ("grain", grain, grain_index, grain_bounds, CONTROL_ZONES),
        ("leniwiec", leniwiec, leniwiec_index, BOUNDS, VIEWS),
    ):
        names = sorted(bounds)
        for target, reference in zip(names, names[::-1], strict=True):
            if group == "grain":
                photos = [Photo(root / f"{name}-{phase}.png", index[name][phase]["normalized_sha256"])
                          for name in (target, reference) for phase in ("off", "on")]
            else:
                photos = [Photo(root / "native" / f"{name}-{phase}-app.png", index[name][phase]["app_sha256"])
                          for name in (target, reference) for phase in ("off", "on")]
            rows.append(Check(f"{group}-{target}", group, *photos, zones, bounds[target]))
    return rows


def chess(frame):
    y, x = np.indices(frame.shape[:2])
    return (x // 16 + y // 16) % 2 == 0


def render_arms(output, tag, before, after, target, train, arms, alignment_minimum):
    geometry = diagnose_alignment(before, after)
    geometry_pass = geometry["gradient_cosine"] >= alignment_minimum and max(map(abs, geometry["shift"])) <= 1
    result = {}
    for arm, points in arms.items():
        pair = {}
        for phase, current in (("off", before), ("on", after)):
            frame, receipt = fit(before, current, train, points, target)
            if phase == "off":
                np.testing.assert_array_equal(frame, target)
            key = f"{tag}-{arm}-{phase}.png"
            pair[phase] = {"file": key, "sha256": save(output / key, frame), "fit": receipt}
        result[arm] = {"geometry_pass": geometry_pass, "geometry": geometry, "outputs": pair}
    return result


def predict(check, output):
    target = check.off.read()
    before, after = check.reference_off.read(), check.reference_on.read()
    result = {"full": render_arms(output, check.key, before, after, target, chess(before), {"full": None}, .90)}
    thumbs = thumbnail_pair(before, after)
    for fmt in ENCODINGS:
        source, edited = (jpeg(frame) for frame in thumbs) if fmt == "jpeg95" else thumbs
        train = chess(source)
        options, proof = by_variation(source, train)
        variants = {"old256": None, **options}
        result[fmt] = render_arms(output, f"{check.key}-{fmt}", source, edited, target, train, variants, .95)
        for arm, row in proof.items():
            result[fmt][arm]["sampling"] = row
    return result


def scoring_masks(check, original):
    if check.mask_file is None:
        masks = areas_for(original, check.bounds)
        return {zone: masks[zone] for zone in check.zones}
    if digest(check.mask_file.path) != check.mask_file.sha256:
        raise ValueError("Changed archived REPID regions")
    with np.load(check.mask_file.path, allow_pickle=False) as data:
        return {zone: np.array(data[zone], dtype=bool) for zone in check.zones}


def shadow_metrics(original, truth, out, area):
    ref, wanted, seen = (frame[area] for frame in (original, truth, out))
    if not len(ref):
        return None
    return {"pixels": len(ref), "mae": float(np.abs(seen.astype(np.int16) - wanted).mean()),
            "unwanted_zero_channels": int(((ref > 0) & (seen == 0) & (wanted > 0)).sum()),
            "unwanted_black_pixels": int((seen.max(axis=1) == 0).dot((wanted.max(axis=1) > 0).astype(np.int64)))}


def assess(check, output, receipt):
    before = check.off.read()
    expected = finish_spatial(before, check.on.read(), STRENGTH)
    masks = scoring_masks(check, before)
    dark = before @ LUMA <= 32
    table, boards = {}, {}
    for fmt, arms in receipt.items():
        table[fmt] = {}
        board = {"original": before}
        for arm, row in arms.items():
            off, on = (checked_rgb(output / row["outputs"][phase]["file"], row["outputs"][phase]["sha256"])
                       for phase in ("off", "on"))
            scores = {"off": {zone: measure(off, before, before, area) for zone, area in masks.items()},
                      "on": {zone: measure(on, before, expected, area) for zone, area in masks.items()},
                      "difference": {zone: measure(on, before, expected, area, off) for zone, area in masks.items()}}
            fit_pass = row["geometry_pass"] and all(value["fit"]["accepted"] for value in row["outputs"].values())
            table[fmt][arm] = {"pass": gate(scores, fit_pass), "scores": scores,
                               "dark": shadow_metrics(before, expected, on, dark)}
            board[arm] = on
        board["expected"] = expected
        boards[f"{check.key} / {fmt}"] = board
    return table, boards


def compare_cases(table):
    summary = {}
    for key, result in table.items():
        summary[key] = {}
        for fmt in ENCODINGS:
            old, uniform, varied = (result[fmt][arm] for arm in THUMB_ARMS)
            worst = max(row["mae"] - old["scores"][phase][zone]["mae"]
                        for phase, zones in varied["scores"].items() for zone, row in zones.items()
                        if row["available"] and old["scores"][phase][zone]["available"])
            winning = [zone for zone, row in varied["scores"]["on"].items()
                       if zone != "whole" and row["available"] and
                       old["scores"]["on"][zone]["mae"] - row["mae"] >= .5 and
                       uniform["scores"]["on"][zone]["mae"] > row["mae"]]
            summary[key][fmt] = {"sacrificed_pass": old["pass"] and not varied["pass"],
                                 "worst_increase_rgb8": worst, "improved_zones": winning}
    rows = [values for entry in summary.values() for values in entry.values()]
    strict = all(not row["sacrificed_pass"] and row["worst_increase_rgb8"] <= .5 for row in rows)
    reproduced = any(set(row["png"]["improved_zones"]) & set(row["jpeg95"]["improved_zones"])
                     for key, row in summary.items() if not key.startswith("grain-"))
    return summary, strict and reproduced


def run(base, output, reverse):
    rows = cases(base)
    if reverse:
        rows.reverse()
    output.mkdir()
    receipt = {check.key: predict(check, output) for check in rows}
    (output / "predictions.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    table, boards = {}, {}
    for check in rows:
        table[check.key], selected = assess(check, output, receipt[check.key])
        boards.update(selected)
    summary, proceed = compare_cases(table)
    result = {"groups": {check.key: check.group for check in rows}, "sources": [ARCHIVE_SHA, GRAIN_SHA, PARENT_SHA],
              "strength": STRENGTH, "cases": table, "summary": summary, "proceed": proceed,
              "panel_sha256": panel(output / "compare.png", dict(sorted(boards.items())))}
    (output / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                         encoding="utf-8", newline="\n")
    print("continue low-variation sampling", proceed, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
