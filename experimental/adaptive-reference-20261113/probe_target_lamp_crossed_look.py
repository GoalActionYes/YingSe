"""Compare target-light retention and known-look replay on two real captures."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_commons_authored_portrait_replay import replay
from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts, score
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_reference_warmth_localization import GROS, ROOT as GROS_ROOT
from probe_shared_authored_tone_admission import ROOM_SHA
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)
from spatial_render import finish_spatial


TARGET_LAMPS = ("target-base", "target-relit")
ARMS = ("13", "half", "paired")
FAMILIES = ("mit", "gros")
LOOK = "golden-hour"
MAX_SECONDS = 480


def load_targets(base):
    room = checked_json(base / "mid-gray-anchor-v1.json", ROOM_SHA)["scenes"]["everett_living2"]
    room_dir = base / "mid-gray-anchor-new-jpg-v1"
    portrait_dir = base / GROS_ROOT
    person = checked_json(portrait_dir / "results.json", GROS)["intake"]["3"]
    bindings = {
        "mit": [(room_dir / f"everett_living2-{n}.jpg", room["members"][n]["sha256"])
                for n in ("0", "4")],
        "gros": [(portrait_dir / "3" / lamp / "off.png", person[lamp]["hashes"]["off"])
                 for lamp in ("cold", "warm")],
    }
    return {
        family: {
            code: (checked_rgb(path, sha), sha)
            for code, (path, sha) in zip(TARGET_LAMPS, binds, strict=True)
        } for family, binds in bindings.items()
    }


def prepare(base, out, lut, reverse):
    old = cohorts(base)
    inputs = load_targets(base)
    cases, references, masks, identities = {}, {}, {}, {}
    for family in reversed(FAMILIES) if reverse else FAMILIES:
        raw_refs, _, old_target, areas, source_hashes = old[family]
        if any(mask.sum() < 256 for mask in areas.values()):
            raise ValueError(f"Too few pixels in a frozen {family} region")
        masks[family] = areas
        family_dir = out / "input" / family
        family_dir.mkdir(parents=True)
        refs, pictures = {}, {}
        for role in reversed(ROLES) if reverse else ROLES:
            lamp, state = role.split("-")
            raw = raw_refs[lamp]
            rgb = apply_table(raw, lut) if state == "on" else raw
            path = family_dir / f"ref-{role}.png"
            refs[role] = rgb
            pictures[role] = Picture(path, save(path, rgb))
        references[family] = refs
        identities[family] = dict(reference_source={lamp: source_hashes[lamp] for lamp in LIGHTS},
                                  reference={role: picture.sha256 for role, picture in pictures.items()},
                                  target={}, regions={})
        for lamp in reversed(TARGET_LAMPS) if reverse else TARGET_LAMPS:
            rgb, raw_hash = inputs[family][lamp]
            if rgb.shape != old_target.shape:
                raise ValueError(f"Changed {family} target geometry")
            path = family_dir / f"{lamp}.png"
            picture = Picture(path, save(path, rgb))
            cases[f"{family}/{lamp}"] = Case(picture, pictures, {})
            identities[family]["target"][lamp] = {
                "source": raw_hash, "png": picture.sha256, "shape": list(rgb.shape),
            }
        for zone, mask in areas.items():
            path = family_dir / f"region-{zone}.png"
            identities[family]["regions"][zone] = save(path, mask.astype(np.uint8) * 255)
    return cases, references, masks, identities


def write_offline_renders(out, cases, refs, exports):
    predictions = {}
    for key, case in cases.items():
        family, _ = key.split("/")
        folder = out / "offline" / key
        folder.mkdir(parents=True)
        original = checked_rgb(case.target.path, case.target.sha256)
        identity = exports["identities"][case.target.sha256]
        preserved = read_export(out / "normal" / f"identity-{case.target.sha256}.png",
                                identity, original.shape)
        if not np.array_equal(preserved, original):
            raise ValueError(f"Workstation changed identical inputs for {key}")
        predictions[key] = {"same_image": identity}
        for role, row in exports["outputs"][key].items():
            path = out / "normal/cases" / key / f"{role}.png"
            rendered = read_export(path, row["output"], original.shape)
            half = finish_spatial(original, rendered, .5)
            lamp, state = role.split("-")
            if state == "on":
                paired, fit = replay(refs[family][f"{lamp}-off"], refs[family][role], original)
            else:
                paired, fit = original, {"accepted": True, "identity": True}
            predictions[key][role] = {
                "half": save(folder / f"half-{role}.png", half),
                "paired": None if paired is None else save(folder / f"paired-{role}.png", paired),
                "fit": fit,
            }
    return predictions


def added_endpoints(original, output, area):
    src, result = original[area], output[area]
    return float((((result == 0) | (result == 255)) & ((src > 0) & (src < 255))).mean())


def mean_rgb_error(output, expected, area):
    return np.subtract(output[area], expected[area], dtype=np.int16).mean(axis=0)


def score_case(folder, out, original, expected, masks, exports, predictions):
    key = folder.relative_to(out / "offline").as_posix()
    arm_images = {"13": {
        role: read_export(out / "normal/cases" / key / f"{role}.png",
                          row["output"], original.shape)
        for role, row in exports["outputs"][key].items()
    }}
    for arm in ("half", "paired"):
        entries = predictions[key]
        arm_images[arm] = {
            role: read_export(folder / f"{arm}-{role}.png", entries[role][arm], original.shape)
            for role in ROLES if entries[role][arm] is not None
        }
    result = {}
    for arm, frames in arm_images.items():
        if len(frames) != len(ROLES):
            result[arm] = {"complete": False, "missing": [role for role in ROLES if role not in frames]}
            continue
        zones = score(original, expected, frames, masks)
        for zone, row in zones.items():
            area = masks[zone]
            row["mean_signed_error"] = {
                role: mean_rgb_error(rgb, expected if role.endswith("-on") else original, area).tolist()
                for role, rgb in frames.items()
            }
            row["added_endpoints"] = {
                role: added_endpoints(original, rgb, area) for role, rgb in frames.items()
            }
            row["expected_added_endpoints"] = added_endpoints(original, expected, area)
            row["passed"] = row["passed"] and all(
                readout["on_matches_authored_mae"] <= 3 for readout in row["lights"].values()
            )
        result[arm] = {"complete": True, "passed": all(row["passed"] for row in zones.values()),
                       "areas": zones}
    return result, arm_images


def compare_target_lamps(reports):
    comparisons = {}
    for family in FAMILIES:
        base, relit = (reports[f"{family}/{state}"] for state in TARGET_LAMPS)
        comparisons[family] = {}
        for arm in ARMS:
            left, right = base["scores"][arm], relit["scores"][arm]
            if not left["complete"] or not right["complete"]:
                comparisons[family][arm] = {"complete": False, "passed": False}
                continue
            areas = {}
            for zone in left["areas"]:
                values = {}
                for role in ROLES:
                    first = np.array(left["areas"][zone]["mean_signed_error"][role])
                    second = np.array(right["areas"][zone]["mean_signed_error"][role])
                    values[role] = float(np.abs(second - first).mean())
                areas[zone] = values
            drift_max = max(value for values in areas.values() for value in values.values())
            comparisons[family][arm] = {
                "complete": True, "target_light_mae": areas, "max_target_light_mae": drift_max,
                "passed": bool(left["passed"] and right["passed"] and drift_max <= 3),
            }
    return comparisons


def run(base, lut_source, out, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    tables, looks, _ = read_tables(lut_source)
    lut = tables[LOOK]
    out.mkdir()
    cases, references, masks, identities = prepare(base, out, lut, reverse)
    json_to(out / "inputs.json", identities)

    root = out / "normal"
    root.mkdir()
    with serving(research13(root / "session")) as server:
        exports = export_cases(server, root, cases)
        record_routes(root / "session", exports)
    json_to(out / "exports.json", exports)
    predictions = write_offline_renders(out, cases, references, exports)
    json_to(out / "replays.json", predictions)

    reports, boards = {}, {family: {} for family in FAMILIES}
    for key, case in cases.items():
        family, lamp = key.split("/")
        folder = out / "offline" / key
        original = checked_rgb(case.target.path, case.target.sha256)
        expected = finish_spatial(original, apply_table(original, lut), .8)
        results, images = score_case(folder, out, original, expected, masks[family], exports, predictions)
        reports[key] = {
            "expected": save(folder / "expected.png", expected),
            "scores": results,
        }
        for role in ("captured-off", "captured-on"):
            tiles = {"reference": references[family][role], "target": original, "13": images["13"][role]}
            if role in images["paired"]:
                tiles["paired"] = images["paired"][role]
            tiles["expected"] = expected if role.endswith("-on") else original
            boards[family][f"{lamp} {role}"] = tiles
        if monotonic() - started > MAX_SECONDS:
            raise TimeoutError("Target-light comparison exceeded its machine budget")
    board_hashes = {
        family: panel(out / f"{family}-comparison.png", dict(sorted(rows.items())))
        for family, rows in boards.items()
    }
    comparison = compare_target_lamps(reports)
    json_to(out / "results.json", {
        "look": looks[LOOK], "cases": reports, "comparisons": comparison, "boards": board_hashes,
        "receipts": {name: digest(out / f"{name}.json") for name in ("inputs", "exports", "replays")},
        "driver": digest(Path(__file__)), "protocol": digest(Path(__file__).with_name(
            "target-lamp-crossed-look-protocol.md")),
    })
    for family, result in comparison.items():
        print(family, [(arm, row["passed"], row.get("max_target_light_mae")) for arm, row in result.items()])
    print(f"Elapsed: {monotonic() - started:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for parameter in ("base", "lut_source", "out"):
        parser.add_argument(parameter, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.lut_source.absolute(), args.out.absolute(), args.reverse)
