"""Verify two fixed workbench runs and preserve all half-strength comparisons."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_gros_side_light import REGION_HASH
from probe_gros_side_light_reference_balance import ANGLES, FILM_REPORT, KEYS, STATES
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


def public_outputs(folder):
    return {path.relative_to(folder): digest(path) for path in folder.rglob("*")
            if path.is_file() and "session" not in path.relative_to(folder).parts}


def derive(base, run, out):
    film = base / "gros-film-b-cross-v2"
    notes = checked_json(film / "results.json", FILM_REPORT)["inputs"]
    coordinates = checked_json(Path(__file__).with_name("gros-portrait-light-regions.json"), REGION_HASH)
    exports = json.loads((run / "exports.json").read_bytes())
    report = json.loads((run / "report.json").read_bytes())
    out.mkdir()
    face_counts = {"actual_cross_scene": 0, "exact_same_input": 0}
    negative = {arm: 0 for arm in ("1.3", "13", "13_half", "balanced")}
    saved = {}
    for case, rows in report["cases"].items():
        folder = out / case
        folder.mkdir()
        pid = case.split("-from-")[0]
        shares = notes[f"{pid}-cold"]["hashes"]
        source = checked_rgb(film / f"{pid}-cold-off.png", shares["off"])
        styled = checked_rgb(film / f"{pid}-cold-on.png", shares["on"])
        expected = np.rint((1 - STRENGTH) * source + STRENGTH * styled).astype(np.uint8)
        items = {}
        for arm, model, prefix in (("1.3", "stable", ""), ("13", "13", ""), ("balanced", "13", "balance-")):
            receipt = exports[model]
            items[arm] = {}
            for tag in KEYS:
                name = prefix+tag
                path = run / model / "cases" / case / f"{name}.png"
                declared = receipt["outputs"][case][name]
                items[arm][tag] = read_export(path, declared["output"], source.shape)
                face_counts["actual_cross_scene"] += 1
            if arm != "balanced":
                item = receipt["targets"][case]
                inside = run / model / f"identity-{item}.png"
                same = read_export(inside, receipt["identities"][item], source.shape)
                np.testing.assert_array_equal(same, source)
                face_counts["exact_same_input"] += 1
        items["13_half"] = {tag: finish_spatial(source, frame, .5) for tag, frame in items["13"].items()}
        identities = {tag: save(folder / f"13-half-{tag}.png", frame) for tag, frame in items["13_half"].items()}
        zones = {"whole": (0, 0, source.shape[1], source.shape[0])}
        zones.update(coordinates["screen"])
        zones.update({name: value for name, value in coordinates[pid]["cold"].items() if name.startswith("cheek_")})
        reading = {arm: {} for arm in items}
        for zone, (x0, y0, x1, y1) in zones.items():
            area = np.s_[y0:y1, x0:x1]
            raw, want = [values[area].astype(float) for values in (source, expected)]
            true = want - raw
            true_colour = true[..., 0] - true[..., 2]
            fitted = np.sum(true_colour**2)
            for arm, views in items.items():
                row = {}
                for angle in ANGLES:
                    before, after = [views[f"{angle}-{state}"][area].astype(float) for state in STATES]
                    effect = after - before
                    recorded = rows["scores"][arm][zone]["views"][angle]
                    measured = [np.abs(before-raw).mean(), np.abs(after-want).mean(), np.abs(effect-true).mean(),
                                (effect*true).sum()/(true**2).sum()]
                    keys = ("off_matches_original_mae", "on_matches_authored_mae", "response_mae", "projection")
                    np.testing.assert_allclose(measured, [recorded[key] for key in keys], atol=1e-10, rtol=0)
                    colour = None if not fitted else float(np.sum((effect[..., 0]-effect[..., 2])*true_colour)/fitted)
                    row[angle] = colour
                    negative[arm] += int(colour is not None and colour < 0)
                reading[arm][zone] = row
        saved[case] = {"half_sha256": identities, "signed_red_minus_blue": reading}
    if face_counts != {"actual_cross_scene": 36, "exact_same_input": 6}:
        raise ValueError("Unexpected actual workbench export count")
    json_to(out / "derived.json", {**face_counts, "signed_negative": negative, "cases": saved})
    return negative


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "first", "second", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    copies = [public_outputs(path) for path in (args.first, args.second)]
    if copies[0] != copies[1] or len(copies[0]) != 71:
        raise ValueError("The two frozen runs must reproduce all 71 non-runtime files")
    args.output.mkdir()
    left, right = [args.output / label for label in ("first", "second")]
    one, two = [derive(args.base, root, dest) for root, dest in ((args.first, left), (args.second, right))]
    if one != two or public_outputs(left) != public_outputs(right):
        raise ValueError("Derived outcomes differ")
    print(f"Verified 71 artifacts and two derivations: {one}")
