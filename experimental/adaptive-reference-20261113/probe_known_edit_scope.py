"""Measure the effect of supplying exact edit scope to frozen outputs."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_person_neutral_protection import (
    PARENT, PARENT_SHA, ROLES, STRENGTH, checked_json, checked_rgb, cohort,
    compare, digest, edit_weight, finish_spatial, gates_for, json_to, mask_for,
    output_metrics, panel, passed_image, read_inputs, save, saved_versions, target_regions,
)


FROZEN_SCOPE = "person-neutral-protection-20261206-a"
PREDICTIONS = "fedf4eedf14540e9f945e6200114f7e346c8ab4cafe68e2e9472aa5eafddb387"
PROTOCOL = Path(__file__).with_name("known-edit-scope-protocol.md")


def scope_edit(baseline, frames, weight):
    delta = frames["local"].astype(np.int16) - frames["base"]
    return np.rint(np.clip(baseline + delta * weight[..., None], 0, 255)).astype(np.uint8)


def compact(metrics, gates):
    selections = {"local": ("edited_core", "person", "neutral_person", "untouched"),
                  "whole": ("whole",)}
    return {**gates, "measurements": {
        role: {name: {k: row[k] for k in ("error", "projection")} if row else None
               for name in names for row in (metrics[role][name],)}
        for role, names in selections.items()}}


def score_controls(out, data, cohort_files, folders, frozen_dir, predictions, reverse):
    parent = {row["pair"]: row for row in checked_json(PARENT / "results.json", PARENT_SHA)["cases"]}
    reports, boards = {}, {}
    for key in sorted(cohort_files, reverse=reverse):
        human, reference = (mask_for(parent[key], ident) for ident in key.split("-"))
        weights = tuple(edit_weight(mask, 1)[0] if mask.any() else np.zeros(mask.shape)
                        for mask in (human, reference))
        weight = weights[0]
        areas = target_regions(data[key]["target"], human)
        areas.update(edited_core=weight == 1, untouched=weight == 0,
                     neutral_person=human & areas["neutral_proxy"],
                     neutral_edited=(weight == 1) & areas["neutral_proxy"])
        wanted = {role: checked_rgb(folders[key] / f"{role}-expected.png",
                                    cohort_files[key]["files"][f"{role}-expected.png"]) for role in ROLES}
        versions = saved_versions(frozen_dir, key, data[key], predictions)

        def score(frames):
            metrics = compare(frames, wanted, areas)
            return compact(metrics, gates_for(metrics, frames, (human, reference), weights))

        assert all(flag is not False for flag in score(wanted)["checks"].values())
        baseline = versions["13"]
        measures = {name: score(frames) for name, frames in versions.items()}
        outputs, files = {}, {}
        for name, frames in versions.items():
            local = scope_edit(baseline["base"], frames, weight)
            np.testing.assert_array_equal(local[weight == 0], baseline["base"][weight == 0])
            path = out / f"{key}-scope-{name}.png"
            files[name] = save(path, local)
            outputs[name] = checked_rgb(path, files[name])
            measures["scope:" + name] = score({**baseline, "local": outputs[name]})
        reports[key] = {"methods": measures, "files": files}
        boards[key] = {"13": baseline["local"], "auto protect": versions["local-protect"]["local"],
                       "exact scope, 13": outputs["13"], "exact scope, regional": outputs["regional"],
                       "expected": wanted["local"]}
    return dict(sorted(reports.items())), panel(out / "controlled.png", dict(sorted(boards.items())))


def score_authors(out, base, data, frozen_dir, predictions, reverse):
    reports, boards = {}, {}
    for key, source, edited, _, masks, _ in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        wanted = finish_spatial(source, edited, STRENGTH)
        versions = saved_versions(frozen_dir, key, data[key], predictions)
        reports[key] = {}
        for name, frames in versions.items():
            def score(off):
                return output_metrics(source, wanted, {"off": off, "on": frames["authored"]}, masks)

            result = score(source)
            on = {region: row for region, row in result["results"]["on"].items()
                  if region in result["passing_regions"]}
            faults = {region: {"mae": row["mae"], "projection": row["projection"]}
                      for region, row in on.items() if not passed_image({region: row})}
            alternatives = {"ideal": result["joint"]}
            if on and not faults:
                alternatives.update({arm: score(rows["unchanged"])["joint"]
                                     for arm, rows in versions.items()})
            reports[key][name] = {"open_failures": faults, "closed_choices_joint": alternatives}
        boards[key] = {**{name: frames["authored"] for name, frames in versions.items()}, "expected": wanted}
    return dict(sorted(reports.items())), panel(out / "authored.png", dict(sorted(boards.items())))


def run(base, out, reverse):
    start = monotonic()
    frozen_dir = base / FROZEN_SCOPE
    predictions = checked_json(frozen_dir / "predictions.json", PREDICTIONS)
    data, cohort_files, folders = read_inputs(base)
    out.mkdir()
    controls, controlled_board = score_controls(out, data, cohort_files, folders, frozen_dir, predictions, reverse)
    authors, authored_board = score_authors(out, base, data, frozen_dir, predictions, reverse)
    json_to(out / "evidence.json", {"controlled": controls, "authors": authors,
                                   "controlled_board_sha256": controlled_board,
                                   "authored_board_sha256": authored_board,
                                   "predictions_sha256": PREDICTIONS, "protocol_sha256": digest(PROTOCOL)})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
