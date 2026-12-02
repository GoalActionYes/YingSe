"""Test fixed, gain-invariant colour quantiles on matched real-light and warm-look data."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_physical_blue_global_fit import linear
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


GROUPS = ("mit", "gros")
ENCODINGS = ("png", "jpeg")
MODES = ("absolute", "centred")
QUANTILES = (.10, .25, .50, .75, .90)
INPUT_HASH = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
EXPORT_HASH = "d62f20c2d7a127c09d8dfd35011e6511708bc0d0a707739ac02fbd4031b9e7b6"
BUDGET = 120


def checked_json(path, identity):
    if digest(path) != identity:
        raise ValueError(f"Unexpected archived report: {path}")
    return json.loads(path.read_bytes())


def chroma_quantiles(pixels):
    ratios = np.log(pixels[:, (0, 2)] / pixels[:, 1, None])
    quantiles = np.quantile(ratios, QUANTILES, axis=0)
    return {"absolute": quantiles, "centred": quantiles - quantiles[2]}


def check_gain():
    camera = np.random.default_rng(704).uniform(.08, .58, size=(2048, 3))
    other = camera * np.array([1.20, 1., .80])
    before, after = chroma_quantiles(camera), chroma_quantiles(other)
    np.testing.assert_allclose(before["centred"], after["centred"], atol=1e-12, rtol=0)
    if np.allclose(before["absolute"], after["absolute"], atol=1e-12, rtol=0):
        raise ValueError("Absolute control failed to respond to known gain")
    return float(np.abs(before["centred"]-after["centred"]).max())


def read_references(archive, manifest):
    statistics, photos = {}, {}
    for group in GROUPS:
        for extension in ENCODINGS:
            name = f"{group}/{extension}"
            frames, rows = {}, {}
            for role in ROLES:
                path = archive / "inputs" / name / f"{role}.{extension}"
                expected = manifest[group][extension][role]["input"]
                if digest(path) != expected:
                    raise ValueError(f"Reference identity mismatch: {path}")
                with Image.open(path) as image:
                    if image.mode != "RGB":
                        raise ValueError(f"Unexpected format: {path}")
                    frame = np.array(image)
                valid = ((frame >= 16) & (frame <= 239)).all(axis=-1)
                summary = chroma_quantiles(linear(frame[valid])) if valid.sum() >= 256 else None
                rows[role] = {
                    "features": {key: value.tolist() for key, value in summary.items()} if summary else None,
                    "valid_pixels": int(valid.sum()), "sha256": expected,
                }
                frames[role] = frame
            statistics[name], photos[name] = rows, frames
    return statistics, photos


def predictions(rows, group, extension, mode):
    other = next(name for name in GROUPS if name != group)
    train = rows[f"{other}/png"]
    centres = {
        state: np.mean([row["features"][mode] for role, row in train.items() if role.endswith("-"+state)], axis=0)
        for state in ("off", "on")
    } if all(row["features"] for row in train.values()) else None
    result = {}
    for role, row in rows[f"{group}/{extension}"].items():
        if centres is None or row["features"] is None:
            result[role] = {"predicted": None}
            continue
        feature = np.array(row["features"][mode])
        distances = {state: float(np.linalg.norm(feature - centre)) for state, centre in centres.items()}
        result[role] = {"predicted": "on" if distances["on"] < distances["off"] else "off",
                        "distances": distances}
    return result


def render(reference, target, applied, decision, fallback):
    if np.array_equal(reference, target):
        return target
    if decision is None:
        return fallback
    return applied if decision == "on" else target


def read_baseline(archive, exports, name, target, rows):
    frames = {}
    for role, row in exports["outputs"][name].items():
        if row["reference"] != rows[role]["sha256"]:
            raise ValueError(f"Frozen 13 reference does not match: {name}/{role}")
        frames[role] = read_export(archive / "13/cases" / name / f"{role}.png", row["output"], target.shape)
    identity = exports["targets"][name]
    same = read_export(archive / "13" / f"identity-{identity}.png",
                       exports["identities"][identity], target.shape)
    np.testing.assert_array_equal(same, target)
    return frames


def run(base, archive, source, out):
    began = monotonic()
    gain = check_gain()
    manifest = checked_json(archive / "inputs.json", INPUT_HASH)
    exports = checked_json(archive / "exports.json", EXPORT_HASH)
    stats, reference = read_references(archive, manifest)
    gates = {f"{g}/{e}": {mode: predictions(stats, g, e, mode) for mode in MODES}
             for g in GROUPS for e in ENCODINGS}
    out.mkdir()
    (out / "predictions.json").write_text(json.dumps(gates, indent=2) + "\n", encoding="utf-8")
    fixtures = cohorts(base)
    tables, identity, _ = read_tables(source)
    report = {}
    for group in GROUPS:
        _, _, target, areas, source_ids = fixtures[group]
        if source_ids["target"] != manifest[group]["original"]["target"]:
            raise ValueError(f"Target identity mismatch: {group}")
        applied = apply_table(target, tables[LOOK])
        for extension in ENCODINGS:
            name = f"{group}/{extension}"
            folder = out / name
            folder.mkdir(parents=True)
            old = read_baseline(archive, exports, name, target, stats[name])
            arms = {"13": old, "13_half": {role: finish_spatial(target, image, .5) for role, image in old.items()}}
            for mode in MODES:
                arms[mode] = {
                    role: render(ref, target, applied, gates[name][mode][role]["predicted"], old[role])
                    for role, ref in reference[name].items()
                }
            np.testing.assert_array_equal(render(target, target, applied, "on", applied), target)
            output = {mode: {role: save(folder / f"{mode}-{role}.png", pixels)
                            for role, pixels in arms[mode].items()} for mode in MODES}

            with Image.open(archive / "comparisons" / name / "expected.png") as expected:
                truth = np.array(expected)
            np.testing.assert_array_equal(truth, applied)
            drawings = {
                role: {"reference": reference[name][role], "target": target, "13": old[role],
                       "centred": arms["centred"][role], "expected": truth if role.endswith("-on") else target}
                for role in ROLES
            }
            report[name] = {"metrics": {mode: measure(target, truth, frames, areas)
                                        for mode, frames in arms.items()},
                            "output": output, "panel": panel(folder / "compare.png", drawings)}
            if monotonic() - began > BUDGET:
                raise TimeoutError("Exceeded frozen colour-quantile budget")
    correct = {mode: sum(row["predicted"] == role.rsplit("-", 1)[1] for case in gates.values()
                        for role, row in case[mode].items()) for mode in MODES}
    passes = {mode: sum(value["metrics"][mode]["exact_gate"] for value in report.values()) for mode in report[next(iter(report))]["metrics"]}
    results = {"source": INPUT_HASH, "known_look": identity[LOOK], "gain_max_difference": gain,
               "readout": stats, "correct": correct, "full_passes": passes, "cases": report,
               "passed": correct["centred"] == 16 and passes["centred"] == 4
               and passes["centred"] > passes["absolute"]}
    (out / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"correct": correct, "full_passes": passes}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("look_source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base, args.archive, args.look_source, args.output)
