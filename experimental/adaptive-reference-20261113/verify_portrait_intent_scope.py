"""Re-read the intent-scope PNGs and audit the recorded tone and color scores."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_cross_source_output_direction import inputs
from probe_global_warm_light_look_overlap import LIGHTS
from probe_openstill_look_intake import apply_table, read_tables
from probe_portrait_intent_scope import LOOKS, ROLES
from probe_portrait_manual_reach import ORIGINAL_EXPORTS
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_warmth_development_workbench import read_export
from verify_cross_source_output_direction import files


Y_CODES = np.array([2126., 7152., 722.])


def luma(rgb):
    return np.sum(rgb * Y_CODES, axis=-1) / 10000.


def mean_abs(values):
    return float(np.mean(np.abs(values)))


def verify_components(target, authored, tone, fields, look, areas):
    checked = 0
    for zone, mask in areas.items():
        native = target[mask]
        desired_y = luma(authored[mask]) - luma(native)
        recorded = fields[zone]
        assert np.isclose(mean_abs(desired_y), recorded["signal"], atol=1e-10, rtol=0)
        for lamp in LIGHTS:
            off, on = (tone[f"{lamp}-{style}"][mask] for style in ("off", look))
            off_rgb, on_rgb = np.subtract(off, native, dtype=float), np.subtract(on, native, dtype=float)
            off_y, on_y = luma(off_rgb), luma(on_rgb)
            directional = np.sum((on_y - off_y) * desired_y)
            row = recorded["lights"][lamp]
            metrics = (mean_abs(off_y), mean_abs(on_y - desired_y), mean_abs(on_y - off_y - desired_y),
                       mean_abs(off_rgb[:, [0, 2]] - off_y[:, None]),
                       mean_abs(on_rgb[:, [0, 2]] - on_y[:, None]))
            keys = ("before_luma_mae", "after_luma_mae", "response_luma_mae",
                    "before_chroma_mae", "after_chroma_mae")
            np.testing.assert_allclose(metrics, [row[key] for key in keys], atol=1e-10, rtol=0)
            if recorded["signal"] > 1:
                assert np.isclose(directional / np.sum(desired_y**2), row["luma_projection"], atol=1e-10, rtol=0)
            else:
                assert row["luma_projection"] is None
            checked += 6
    return checked


def verify_warmth(target, authored, frames, fields, areas):
    checked = 0
    for zone, mask in areas.items():
        reference_delta = np.subtract(authored[mask], target[mask], dtype=float)
        desired = reference_delta[:, [0, 2]] - luma(reference_delta)[:, None]
        assert np.isclose(mean_abs(desired), fields[zone]["signal"], atol=1e-10, rtol=0)
        for lamp in LIGHTS:
            delta = np.subtract(frames[f"{lamp}-{LOOKS[0]}"][mask], frames[f"{lamp}-off"][mask], dtype=float)
            response = delta[:, [0, 2]] - luma(delta)[:, None]
            row = fields[zone]["lights"][lamp]
            assert np.isclose(mean_abs(response - desired), row["response_chroma_mae"], atol=1e-10, rtol=0)
            if fields[zone]["signal"] > 1:
                expected = np.vdot(response.ravel(), desired.ravel()) / np.vdot(desired, desired)
                assert np.isclose(expected, row["chroma_projection"], atol=1e-10, rtol=0)
            else:
                assert row["chroma_projection"] is None
            checked += 2
    return checked


def verify(first, second, base, pack, receipt):
    identity = files(first)
    if identity != files(second):
        raise ValueError("Two complete runs must reproduce byte-for-byte")
    outcome = checked_json(first / "results.json", identity[Path("results.json")])
    rendered = checked_json(first / "renders.json", outcome["renders"])
    history = checked_json(base / "partial-palette-transport-a/exports.json", ORIGINAL_EXPORTS)
    cohorts, original, provenance = inputs(base, history)
    assert rendered["inputs"] == provenance
    tables, _, _ = read_tables(pack)
    measured, summary = 0, {}
    for family, data in original.items():
        target, archive = data["target"], data["output"]
        scored = outcome["scoring"][family]
        folder = first / family
        case = rendered["exported"][family]
        np.testing.assert_array_equal(read_export(folder / "same.png", case["identity"], target.shape), target)
        tone = {}
        for role in ROLES:
            registered = case["outputs"][role]
            tone[role] = read_export(folder / f"{role}.png", registered["sha"], target.shape)
            drift = np.max(np.abs(luma(np.subtract(tone[role], archive[role], dtype=float))))
            assert np.isclose(drift, registered["max_luma_error"], atol=1e-10, rtol=0) and drift <= .5
        groups = {}
        for look in LOOKS:
            uses = scored[look]["arms"]
            authored = apply_table(target, tables[look])
            measured += verify_components(target, authored, tone, uses["tone"]["components"], look, cohorts[family][3])
            measured += verify_components(target, authored, archive, uses["full"]["components"], look, cohorts[family][3])
            if look == LOOKS[0]:
                measured += verify_warmth(target, authored, tone, uses["tone"]["warm_components"], cohorts[family][3])
                measured += verify_warmth(target, authored, archive, uses["full"]["warm_components"], cohorts[family][3])
            groups[look] = {}
            for arm, row in uses.items():
                regions = row["components"]
                light_reads = [elem for zone in regions.values() for elem in zone["lights"].values()]
                projections = [elem["luma_projection"] for elem in light_reads
                               if elem["luma_projection"] is not None]
                groups[look][arm] = dict(tone_pass=row["tone_passed"],
                    passed_regions=[key for key, val in row["tone"]["areas"].items()
                                    if val["passed"] and all(light["on_matches_authored_mae"] <= 3
                                                             for light in val["lights"].values())],
                    warm_pass=row.get("warmth", {}).get("passed"),
                    luma_projections=len(projections),
                    luma_in_band=sum(.75 <= value <= 1.25 for value in projections),
                    max_off_chroma=max(elem["before_chroma_mae"] for elem in light_reads),
                    max_on_chroma=max(elem["after_chroma_mae"] for elem in light_reads),
                    max_on_luma=max(elem["after_luma_mae"] for elem in light_reads))
        summary[family] = dict(same=case["identity"], groups=groups,
                               worst_luma_preservation=max(row["max_luma_error"] for row in case["outputs"].values()))
    primary = outcome["scoring"]["gros"][LOOKS[0]]
    gains = primary["gains"]
    improvement = gains["cast_reduced"]
    qualifies = (primary["arms"]["tone"]["tone_passed"] and gains["luma_retained"] and not gains["lost_checks"]
                 and all(any(less and zone.startswith(prefix) for zone, less in improvement.items())
                         for prefix in ("cheek_", "screen_")))
    keys = ("before_chroma_mae", "after_luma_mae", "response_luma_mae", "luma_projection")
    portrait = {}
    for arm in ("full", "tone"):
        row = primary["arms"][arm]
        portrait[arm] = {
            zone: {lamp: dict(**{key: value[key] for key in keys}, **row["warm_components"][zone]["lights"][lamp])
                   for lamp, value in data["lights"].items()}
            for zone, data in row["components"].items()
        }
    json_to(receipt, dict(report=identity[Path("results.json")], rendered=outcome["renders"],
                          protocol=outcome["protocol"], script=outcome["script"], verifier=digest(Path(__file__)),
                          frozen_inputs=outcome["receipts"], identical_files=len(identity),
                          recomputed_metrics=measured, portrait_scope_pass=qualifies,
                          portrait_scope_checks=gains, portrait_primary=portrait, summary=summary))
    print(f"Verified {len(identity)} equal files and {measured} component scores.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("first", "second", "base", "pack", "receipt"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    verify(args.first, args.second, args.base, args.pack, args.receipt)
