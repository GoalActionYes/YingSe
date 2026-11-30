"""Audit cross-source residual fitting and compare a matched-magnitude scalar."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_cross_source_output_direction import PENALTY
from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import LOOKS, ROLES, grade
from probe_portrait_manual_reach import ORIGINAL_EXPORTS
from probe_target_mirror_chroma import checked_json, digest, json_to, save
from probe_warmth_development_workbench import read_export


def files(folder):
    return {path.relative_to(folder): digest(path) for path in folder.rglob("*") if path.is_file()}


def equal_magnitude(first, other, base, pack, out):
    originals = files(first)
    if originals != files(other):
        raise ValueError("Two runs did not reproduce byte-for-byte")
    results = checked_json(first / "results.json", originals[Path("results.json")])
    models = checked_json(first / "models.json", results["model_sha"])
    renders = checked_json(first / "renders.json", results["render_sha"])
    archive = base / "partial-palette-transport-a"
    anchors = checked_json(archive / "exports.json", ORIGINAL_EXPORTS)
    tables, _, _ = read_tables(pack)
    fixtures = cohorts(base)
    out.mkdir()
    controls, checked = {}, 0
    for family, (_, _, target, areas, _) in fixtures.items():
        fit = models["fits"][family]
        if sorted(fit["training"]) != sorted(set(fixtures) - {family}):
            raise ValueError("A held capture entered its own calibration")
        gram = np.asarray(fit["gram"])
        product = np.asarray(fit["product"])
        identity = np.eye(3)
        coefficients = {name: np.asarray(row["matrix"]) for name, row in fit["arms"].items()}
        for name, matrix in coefficients.items():
            residual = (gram + PENALTY*identity) @ matrix - (product + PENALTY*identity)
            tested = residual.diagonal() if name == "diagonal" else residual
            np.testing.assert_allclose(tested, 0, atol=1e-10)
        raw, scalar = {}, {}
        checksums, scales = {}, {}
        folder = out / family
        folder.mkdir()
        for role in ROLES:
            row = anchors["outputs"][family][role]
            shape = target.shape
            before = read_export(archive / "13/cases" / family / f"{role}.png", row["output"], shape)
            delta = before.astype(float) - target
            for mode, matrix in coefficients.items():
                reconstructed = sum(delta[..., k, None]*matrix[k] for k in range(3))
                native = renders[family][mode]["outputs"][role]
                observed = read_export(first / family / mode / f"{role}.png", native["hash"], shape)
                np.testing.assert_array_equal(observed, np.rint(np.clip(target + reconstructed, 0, 255)).astype(np.uint8))
                np.testing.assert_allclose(np.linalg.norm(reconstructed.ravel()) / np.sqrt(reconstructed.size),
                                           native["delta_rms"], atol=1e-12)
                checked += 1
            full_rms = renders[family]["full_matrix"]["outputs"][role]["delta_rms"]
            old_rms = np.sqrt(np.mean(delta**2))
            scale = float(full_rms / old_rms) if old_rms else 0.
            movement = scale * delta
            np.testing.assert_allclose(np.sqrt((movement**2).mean()), full_rms, atol=1e-12)
            raw[role] = before
            scalar[role] = np.rint(np.clip(target+movement,0,255)).astype(np.uint8)
            checksums[role] = save(folder / f"{role}.png", scalar[role])
            scales[role] = scale
        groups = {}
        for look in LOOKS:
            expected = apply_table(target,tables[look])
            lookup = {f"{lamp}-{state}": f"{lamp}-{look if state == 'on' else state}"
                      for lamp in LIGHTS for state in ("off", "on")}
            groups[look] = grade(target,expected,{label:scalar[role] for label, role in lookup.items()},areas)
            for zone, mask in areas.items():
                for lamp in LIGHTS:
                    before = raw[lookup[f"{lamp}-off"]][mask].astype(np.int16)
                    error = float(np.abs(before-target[mask]).mean())
                    official = results["scoring"][family][look]["quality"]["13"]["areas"][zone]["lights"][lamp]
                    np.testing.assert_allclose(error,official["off_matches_original_mae"],atol=1e-12)
                    checked += 1
        controls[family] = dict(scales=scales, output=checksums, groups=groups)
    json_to(out/"results.json",dict(files=len(originals), checks=checked, control=controls,
                                    original=originals[Path("results.json")], verifier=digest(Path(__file__))))
    print(f"{len(originals)} matched artifacts, {checked} independent checks")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("first", "second", "base", "pack", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    equal_magnitude(args.first,args.second,args.base,args.pack,args.out)
