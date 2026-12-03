"""Check normalized log-color gradients as a scene-held-out look cue."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH, read_baseline, render
from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_physical_blue_global_fit import linear
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save
from spatial_render import finish_spatial


GROUPS = ("mit", "gros", "beyond_rgb")
ENCODINGS = ("png", "jpeg")
SIZES = (8, 16)
QUANTILES = (.10, .25, .50, .75, .90)
MIN_EDGES = 32
BUDGET = 180


def block_features(rgb, size):
    height, width = (dimension // size for dimension in rgb.shape[:2])
    array = rgb[:height * size, :width * size].reshape(height, size, width, size, 3)
    means = array.mean(axis=(1, 3))
    valid = ((means >= .025) & (means <= .9)).all(axis=-1)
    logs = np.log(np.maximum(means, 1e-12))
    result = []
    for axis in (1, 0):
        axis_logs = np.moveaxis(logs, axis, 0)
        axis_valid = np.moveaxis(valid, axis, 0)
        difference = np.diff(axis_logs, axis=0)
        intensity = difference.mean(axis=-1)
        step = np.abs(intensity)
        support = axis_valid[1:] & axis_valid[:-1] & (step >= .04) & (step <= .35)
        chroma = difference[support][:, (0, 2)] - difference[support][:, 1, None]
        # Dividing by the signed mean turns both orientations into dark-to-light steps.
        ratio = chroma / intensity[support, None]
        row = np.quantile(ratio, QUANTILES, axis=0).ravel() if len(ratio) >= MIN_EDGES else None
        result.append((len(ratio), row))
    return result


def descriptor(rgb):
    parts = [part for size in SIZES for part in block_features(rgb, size)]
    counts = [count for count, _ in parts]
    if any(value is None for _, value in parts):
        return counts, None
    return counts, np.concatenate([value for _, value in parts])


def control():
    y, x = np.indices((192, 192), dtype=float)
    exponents = np.stack((.0062*x + .0069*y, .0067*x + .0061*y, .0058*x + .0058*y), axis=-1)
    original = .04 * np.exp(exponents)
    gain = original * np.array([1.15, 1., .85])
    coupled = original.copy()
    coupled[..., 0] *= (original[..., 1] / .2) ** .25
    rows = [descriptor(value) for value in (original, gain, coupled)]
    if any(vector is None for _, vector in rows) or rows[0][0] != rows[1][0]:
        raise ValueError("Could not verify gain invariance in the analytic control")
    normal, scaled, changed = (vector for _, vector in rows)
    gain_error = float(np.max(np.abs(normal - scaled)))
    nonlinear_gap = float(np.linalg.norm(normal - changed))
    if gain_error > 1e-12 or nonlinear_gap < .01:
        raise ValueError("Local gradient control failed")
    return {"gain_error": gain_error, "nonlinear_gap": nonlinear_gap}


def read_refs(archive, manifest, reverse):
    statistics, photos = {}, {}
    for family in reversed(GROUPS) if reverse else GROUPS:
        for encoding in reversed(ENCODINGS) if reverse else ENCODINGS:
            name = f"{family}/{encoding}"
            statistics[name], photos[name] = {}, {}
            for role in reversed(ROLES) if reverse else ROLES:
                path = archive / "inputs" / name / f"{role}.{encoding}"
                checksum = manifest[family][encoding][role]["input"]
                if digest(path) != checksum:
                    raise ValueError("Frozen reference identity changed")
                with Image.open(path) as file:
                    image = np.array(file)
                counts, features = descriptor(linear(image))
                statistics[name][role] = {"counts": counts, "features": (
                    features.tolist() if features is not None else None), "sha256": checksum}
                photos[name][role] = image
    return statistics, photos


def centres(rows):
    if any(row["features"] is None for row in rows.values()):
        return None
    return {
        state: np.stack([row["features"] for role, row in sorted(rows.items())
                         if role.endswith(f"-{state}")]).mean(axis=0)
        for state in ("off", "on")
    }


def decision(features, trained):
    if features is None or trained is None:
        return {"state": None, "reason": "insufficient_edges"}
    distances = {name: float(np.linalg.norm(features - centre)) for name, centre in trained.items()}
    if np.isclose(distances["off"], distances["on"], atol=1e-12, rtol=0):
        return {"state": None, "reason": "tie", "distances": distances}
    return {"state": min(distances, key=distances.get), "distances": distances}


def screen(stats):
    trained = {family: centres(stats[f"{family}/png"]) for family in GROUPS[:2]}
    results = {}
    for case, rows in stats.items():
        family, _ = case.split("/")
        other = [name for name in trained if name != family]
        results[case] = {}
        for role, row in rows.items():
            tests = {name: decision(row["features"], trained[name]) for name in other}
            consensus = set(item["state"] for item in tests.values())
            results[case][role] = {
                "state": next(iter(consensus)) if len(consensus) == 1 else None,
                "source_verdicts": tests,
            }
    return results


def layout(archive, base, manifest, exports, stats, photos, decisions, lut, out):
    comparison = {}
    fixtures = cohorts(base)
    for case, decisions_for_case in sorted(decisions.items()):
        family, _ = case.split("/")
        _, _, original, areas, source_ids = fixtures[family]
        if source_ids["target"] != manifest[family]["original"]["target"]:
            raise ValueError("Frozen target changed")
        old = read_baseline(archive, exports, case, original, stats[case])
        half = {role: finish_spatial(original, rgb, .5) for role, rgb in old.items()}
        applied = apply_table(original, lut)
        roles = {
            role: render(photos[case][role], original, applied, reading["state"], old[role])
            for role, reading in sorted(decisions_for_case.items())
        }
        np.testing.assert_array_equal(render(original, original, applied, "on", applied), original)
        folder = out / case
        folder.mkdir(parents=True)
        stored = {role: save(folder / f"{role}.png", rgb) for role, rgb in roles.items()}
        stored["fixed_warm"] = save(folder / "fixed-warm.png", applied)
        stored["identity"] = save(folder / "identity.png", original)
        comparison[case] = (original, areas, old, half, roles, stored)
    return comparison


def evaluate(comparison, archive, out, photos):
    results = {}
    for case, (original, regions, old, half, rendered, stored) in comparison.items():
        with Image.open(archive / "comparisons" / case / "expected.png") as file:
            expected = np.array(file)
        folder = out / case
        frames = {}
        for role in ROLES:
            with Image.open(folder / f"{role}.png") as file:
                frames[role] = np.array(file)
        if any(not np.array_equal(rgb, rendered[role]) for role, rgb in frames.items()):
            raise ValueError("Saved image differs from actual candidate render")
        results[case] = {
            "metrics": {arm: measure(original, expected, photos, regions)
                        for arm, photos in (("13", old), ("13_half", half), ("log_edges", frames))},
            "retained_13": {role: bool(np.array_equal(rgb, old[role])) for role, rgb in frames.items()},
            "files": stored,
            "panel": panel(folder / "compare.png", {
                role: {"reference": photos[case][role], "target": original, "13": old[role],
                       "log edges": frames[role], "expected": expected if role.endswith("-on") else original}
                for role in ROLES
            }),
        }
    return results


def run(base, out, reverse):
    start = monotonic()
    controls = control()
    archive = base / "shared-warm-look-shading-bend-a"
    manifest = checked_json(archive / "inputs.json", INPUT_HASH)
    exports = checked_json(archive / "exports.json", EXPORT_HASH)
    stats, photos = read_refs(archive, manifest, reverse)
    verdicts = screen(stats)
    tables, looks, _ = read_tables(base / "openstill-look-intake-source")
    out.mkdir()
    json_to(out / "predictions.json", verdicts)
    comparison = layout(archive, base, manifest, exports, stats, photos, verdicts, tables[LOOK], out)
    json_to(out / "renders.json", {name: row[-1] for name, row in comparison.items()})
    reports = evaluate(comparison, archive, out, photos)
    counts = {}
    for case, roles in verdicts.items():
        counts[case] = {
            state: sum(row["state"] == state and role.endswith("-"+state) for role, row in roles.items())
            for state in ("off", "on")
        }
    primary = {case: row for case, row in counts.items() if not case.startswith("beyond_rgb/")}
    per_family = {
        family: sum(sum(row.values()) for case, row in primary.items() if case.startswith(family+"/"))
        for family in GROUPS[:2]
    }
    per_codec_state = {
        f"{encoding}/{state}": sum(row[state] for case, row in primary.items() if case.endswith("/"+encoding))
        for encoding in ENCODINGS for state in ("off", "on")
    }
    primary_passes = {
        arm: sum(row["metrics"][arm]["exact_gate"] for case, row in reports.items() if case in primary)
        for arm in ("13", "13_half", "log_edges")
    }
    advance = (
        sum(per_family.values()) >= 14 and min(per_family.values()) >= 6
        and min(per_codec_state.values()) >= 3 and primary_passes["log_edges"] == 4
    )
    if monotonic() - start > BUDGET:
        raise TimeoutError("Fixed log-edge experiment exceeded its time budget")
    script = Path(__file__)
    json_to(out / "results.json", {
        "look": looks[LOOK], "controls": controls, "statistics": stats, "right_by_state": counts,
        "primary_by_source": per_family, "primary_by_codec_and_state": per_codec_state,
        "primary_full_gates": primary_passes, "advance": advance, "reports": reports,
        "driver_sha256": digest(script),
        "protocol_sha256": digest(script.with_name("reference-log-edge-style-protocol.md")),
    })
    print(counts, primary_passes, advance, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.output.absolute(), args.reverse)
