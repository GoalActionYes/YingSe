"""Screen a brightness-only contrast cue on crossed capture and edit controls."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH, read_baseline, render
from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_physical_blue_global_fit import linear
from probe_reference_log_edge_style import ENCODINGS, GROUPS, screen
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("reference-local-contrast-protocol.md")
SIZES = (8, 16)
LUMA = np.array([.2126, .7152, .0722])
QUANTILES = (.25, .5, .75)
MIN_PAIRS = 32
BUDGET_SECONDS = 180


def block_contrasts(luma, size):
    height, width = (dimension // size for dimension in luma.shape)
    blocks = luma[:height * size, :width * size].reshape(height, size, width, size)
    valid = ((blocks >= .025) & (blocks <= .9)).all(axis=(1, 3))
    levels = np.log(np.maximum(blocks.mean(axis=(1, 3)), 1e-12))
    for axis in (1, 0):
        values = np.moveaxis(levels, axis, 0)
        usable = np.moveaxis(valid, axis, 0)
        contrast = np.abs(values[1:] - values[:-1])
        support = usable[1:] & usable[:-1] & (contrast >= .01) & (contrast <= .70)
        pair_level = ((values[1:] + values[:-1]) / 2)[support]
        pair_contrast = contrast[support]
        yield pair_level, pair_contrast


def descriptor(luma):
    parts = [pairs for size in SIZES for pairs in block_contrasts(luma, size)]
    counts = [len(contrast) for _, contrast in parts]
    if min(counts) < MIN_PAIRS:
        return counts, None
    features = []
    for pair_level, contrast in parts:
        order = np.argsort(pair_level, kind="stable")
        features.extend(np.quantile(group, QUANTILES) for group in np.array_split(contrast[order], 3))
    return counts, np.concatenate(features)


def controls():
    y, x = np.indices((256, 272), dtype=float)
    original = .21 * np.exp(.23 * np.sin(x / 17) + .16 * np.cos(y / 13) + .08 * np.sin((x + y) / 11))
    first, gained, curved = [descriptor(frame) for frame in (original, 1.3 * original, original ** 1.4)]
    if first[1] is None or gained[1] is None or curved[1] is None or first[0] != gained[0]:
        raise ValueError("Analytic contrast controls lack valid common pairs")
    gain_gap = float(np.abs(first[1] - gained[1]).max())
    curve_gap = float(np.linalg.norm(first[1] - curved[1]))
    if gain_gap > 1e-12 or curve_gap < .01 or descriptor(np.full_like(original, .25))[1] is not None:
        raise ValueError("Analytic contrast control failed")
    return {"gain_max_gap": gain_gap, "curve_euclidean_gap": curve_gap, "eligible_pairs": first[0]}


def read_refs(archive, inputs, reverse):
    stats, photos = {}, {}
    cases = [(group, encoding, role) for group in GROUPS for encoding in ENCODINGS for role in ROLES]
    for group, encoding, role in reversed(cases) if reverse else cases:
        name = f"{group}/{encoding}"
        identity = inputs[group][encoding][role]["input"]
        frame = checked_rgb(archive / "inputs" / name / f"{role}.{encoding}", identity)
        counts, values = descriptor(linear(frame) @ LUMA)
        stats.setdefault(name, {})[role] = {
            "sha256": identity, "eligible_pairs": counts, "features": None if values is None else values.tolist(),
        }
        photos.setdefault(name, {})[role] = frame
    ordered_stats = {case: dict(sorted(rows.items())) for case, rows in sorted(stats.items())}
    return ordered_stats, photos


def scalar_checks(report):
    checks = {}
    for region, row in report["regions"].items():
        for light, item in row["lights"].items():
            key = f"{region}/{light}"
            for field in ("off_matches_original_mae", "on_matches_authored_mae", "response_mae"):
                checks[f"{key}/{field}"] = item[field] <= 3
            projection = item["projection"]
            checks[f"{key}/response_amplitude"] = (not item["projection_required"]
                                                   or (projection is not None and .75 <= projection <= 1.25))
        for state, spread in row["spreads"].items():
            checks[f"{region}/{state}/light_drift"] = spread <= 3
    return checks


def evaluate(out, archive, fixtures, photos, stats, verdicts, inputs, exports, table):
    prepared = {}
    for case, roles in sorted(verdicts.items()):
        family, _ = case.split("/")
        _, _, original, areas, identities = fixtures[family]
        if identities["target"] != inputs[family]["original"]["target"]:
            raise ValueError(f"Target identity changed: {case}")
        old = read_baseline(archive, exports, case, original, stats[case])
        look = apply_table(original, table)
        arms = {"13": old, "13_half": {key: finish_spatial(original, frame, .5) for key, frame in old.items()}}
        candidate = {key: render(photos[case][key], original, look, roles[key]["state"], old[key]) for key in ROLES}
        folder = out / case
        folder.mkdir(parents=True)
        files = {key: save(folder / f"{key}.png", frame) for key, frame in candidate.items()}
        identity = render(original, original, look, "on", look)
        np.testing.assert_array_equal(identity, original)
        files["identity"] = save(folder / "identity.png", identity)
        prepared[case] = (original, areas, look, arms, files)
    json_to(out / "renders.json", {name: row[-1] for name, row in prepared.items()})

    results = {}
    for case, (original, areas, look, arms, files) in prepared.items():
        folder = out / case
        np.testing.assert_array_equal(read_export(folder / "identity.png", files["identity"], original.shape), original)
        with Image.open(archive / "comparisons" / case / "expected.png") as image:
            expected = np.asarray(image)
        np.testing.assert_array_equal(expected, look)
        candidate = {key: read_export(folder / f"{key}.png", files[key], original.shape) for key in ROLES}
        metrics = {key: measure(original, expected, frames, areas)
                   for key, frames in {**arms, "local_contrast": candidate}.items()}
        current = scalar_checks(metrics["local_contrast"])
        lost = [key for key, passed in scalar_checks(metrics["13"]).items() if passed and not current[key]]
        board = panel(folder / "compare.png", {
            key: {"reference": photos[case][key], "target": original, "13": arms["13"][key],
                  "local contrast": candidate[key], "expected": expected if key.endswith("-on") else original}
            for key in ROLES
        })
        results[case] = {"metrics": metrics, "lost_baseline_checks": lost, "board_sha256": board}
    return results


def run(base, out, reverse):
    start = monotonic()
    analytic = controls()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUT_HASH)
    exports = checked_json(archive / "exports.json", EXPORT_HASH)
    stats, photos = read_refs(archive, inputs, reverse)
    predictions = screen(stats)
    out.mkdir()
    json_to(out / "predictions.json", predictions)
    tables, look_ids, _ = read_tables(base / "openstill-look-intake-source")
    results = evaluate(out, archive, cohorts(base), photos, stats, predictions, inputs, exports, tables[LOOK])
    correct = {case: {role: item["state"] == role.rsplit("-", 1)[1] for role, item in rows.items()}
               for case, rows in predictions.items()}
    primary = {name: rows for name, rows in correct.items() if name.split("/")[0] in GROUPS[:2]}
    by_family = {group: sum(sum(rows.values()) for name, rows in primary.items() if name.startswith(group + "/"))
                 for group in GROUPS[:2]}
    by_encoding_state = {
        f"{encoding}/{state}": sum(passed for name, rows in primary.items() if name.endswith("/" + encoding)
                                   for role, passed in rows.items() if role.endswith("-" + state))
        for encoding in ENCODINGS for state in ("off", "on")
    }
    gates = {arm: sum(results[case]["metrics"][arm]["exact_gate"] for case in primary)
             for arm in ("13", "13_half", "local_contrast")}
    lost = sum(len(result["lost_baseline_checks"]) for result in results.values())
    advance = (sum(by_family.values()) >= 14 and min(by_family.values()) >= 6
               and min(by_encoding_state.values()) >= 3 and gates["local_contrast"] == 4 and lost == 0)
    if monotonic() - start > BUDGET_SECONDS:
        raise TimeoutError("Local contrast trial exceeded its frozen CPU budget")
    json_to(out / "results.json", {
        "controls": analytic, "look": look_ids[LOOK], "stats": stats, "correct": correct,
        "by_family": by_family, "by_encoding_state": by_encoding_state, "primary_gates": gates,
        "lost_baseline_checks": lost, "advance": advance, "cases": results,
        "driver_sha256": digest(Path(__file__)), "protocol_sha256": digest(PROTOCOL),
    })
    print(by_family, by_encoding_state, gates, "lost checks:", lost, "advance:", advance,
          f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.output.absolute(), args.reverse)
