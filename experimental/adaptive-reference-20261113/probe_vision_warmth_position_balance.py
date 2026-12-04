"""Replay archived inverse-view grading decisions after averaging both image orders."""
from argparse import ArgumentParser
from math import fsum
from pathlib import Path
from time import monotonic

import numpy as np

from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_shared_warm_look_shading_bend import FORMATS, MATCHED, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_vision_warmth_intent import EXPORTS, INPUTS, photo
from probe_vision_warmth_inversion import CYCLE_LIMIT


PROTOCOL = Path(__file__).with_name("vision-warmth-position-balance-protocol.md")
SOURCES = {
    "vision-warmth-inversion-20261205-a": "f43437abeb91b81f4861b6a700e03944872cfe708cfb7be60f60c68ecfdbf254",
    "vision-warmth-inversion-20261205-b": "a526d961c98b15d513fb9ff6e17a21055a65b09043c5754e2b4263f122ab85ef",
}


def combine(rows):
    if len(rows) != 2 or any(set(result) != {"reversed", "observed"} for result in rows):
        raise ValueError("A reference needs both original-versus-reversed scores")
    margins = tuple(result["reversed"] - result["observed"] for result in rows)
    if not np.isfinite(margins).all():
        raise ValueError("Nonfinite image scores")
    averaged = fsum(margins) / 2
    action = "on" if averaged > 0 else "off" if averaged < 0 else "fallback"
    return averaged, action


def check_controls():
    answers = {}
    for content, expected in ((.5, "on"), (-.5, "off"), (0., "fallback")):
        rows = [{"reversed": content - 2, "observed": 0}, {"reversed": content + 2, "observed": 0}]
        assert combine(rows) == combine(rows[::-1]) == (content, expected)
        answers[str(content)] = expected
    return answers


def run(base, pack, out, reverse):
    started = monotonic()
    a, b = (checked_json(base / folder / "predictions.json", stamp) for folder, stamp in SOURCES.items())
    if a != b:
        raise ValueError("Previously recorded forward and reverse datasets disagree")
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUTS)
    exports = checked_json(archive / "exports.json", EXPORTS)
    lut = read_tables(pack)[0]["golden-hour"]
    fixtures = cohorts(base)
    controls = check_controls()
    out.mkdir()

    predictions, verdicts, boards = {}, {}, {}
    for name in sorted(a, reverse=reverse):
        family, fmt = name.split("/")
        original, masks = fixtures[family][2:4]
        pinned = inputs[family]["target"]["input"]
        assert np.array_equal(original, photo(archive / "inputs" / family / "target.png", pinned))
        warm = apply_table(original, lut)
        location = out / name
        location.mkdir(parents=True)
        records, old, new, references = {}, {}, {}, {}
        for role in sorted(ROLES, reverse=reverse):
            item = a[name]["states"][role]
            source = inputs[family][fmt][role]["input"]
            prior = exports["outputs"][name][role]
            if item["reference"] != source or prior["reference"] != source or item["action"] != "fallback":
                raise ValueError("Unexpected image identities or historical fallback")
            old[role] = checked_rgb(archive / "13/cases" / name / f"{role}.png", prior["output"])
            archived = base / next(iter(SOURCES)) / name
            references[role] = checked_rgb(archived / f"{role}-observed.png", item["input_views"]["observed"])
            if digest(archived / f"{role}.png") != item["output_sha256"]:
                raise ValueError("The archived choice image changed")
            margin, choice = combine(item["orders"]) if item["cycle_mae"] <= CYCLE_LIMIT else (None, "fallback")
            frame = {"on": warm, "off": original, "fallback": old[role]}[choice]
            path = location / f"{role}.png"
            records[role] = {"source": source, "output": save(path, frame), "choice": choice, "margin": margin}
            new[role] = checked_rgb(path, records[role]["output"])
        predictions[name] = records
        verdicts[name] = {"prior": measure(original, warm, old, masks),
                          "balanced": measure(original, warm, new, masks),
                          "correct": sum(row["choice"] == role.rsplit("-", 1)[1] for role, row in records.items()),
                          "edit_pairs_toward_true_choice": sum(
                              records[f"{lamp}-on"]["margin"] > records[f"{lamp}-off"]["margin"] for lamp in LIGHTS
                              if all(records[f"{lamp}-{phase}"]["margin"] is not None for phase in ("off", "on"))
                          )}
        boards[name] = panel(location / "compare.png", {
            role: {"reference": references[role], "target": original, "13": old[role], "order average": new[role],
                   "expected": warm if role.endswith("-on") else original} for role in ROLES
        })
        if monotonic() - started > 90:
            raise TimeoutError("Exceeded the predeclared per-run budget")

    json_to(out / "predictions.json", {key: dict(sorted(value.items())) for key, value in sorted(predictions.items())})
    results = {key: {**value, "board_sha256": boards[key]} for key, value in sorted(verdicts.items())}
    passed = all(results[f"{scene}/{fmt}"]["correct"] == 4 and results[f"{scene}/{fmt}"]["balanced"]["exact_gate"]
                 for scene in MATCHED for fmt in FORMATS)
    json_to(out / "results.json", {
        "controls": controls, "sources": SOURCES, "predictions_sha256": digest(out / "predictions.json"),
        "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)), "passed": passed,
        "cases": results,
    })
    for name, item in results.items():
        print(name, item["correct"], item["balanced"]["exact_gate"], item["edit_pairs_toward_true_choice"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "pack", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
