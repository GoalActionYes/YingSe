"""Screen linear-RGB plane departures as a capture-versus-grade cue."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH
from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import read_tables
from probe_physical_blue_global_fit import linear
from probe_reference_channel_noise import prepare_exports
from probe_reference_local_contrast import scalar_checks
from probe_reference_log_edge_style import ENCODINGS, GROUPS, screen
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


TILE = 32
SUBTILE = 4
MIN_TILES = 32
LUMA = np.array((.2126, .7152, .0722))
PROTOCOL = Path(__file__).with_name("reference-color-planarity-protocol.md")


def measure_tiles(rgb):
    height, width = (length // TILE for length in rgb.shape[:2])
    if not height or not width:
        return {"tiles": 0, "range_qualified": 0, "rank_qualified": 0, "features": None}
    samples = TILE // SUBTILE
    grid = rgb[:height * TILE, :width * TILE].reshape(
        height, samples, SUBTILE, width, samples, SUBTILE, 3,
    ).mean(axis=(2, 5))
    grid = grid.transpose(0, 2, 1, 3, 4).reshape(height * width, samples**2, 3)
    inside = np.all((grid >= .01) & (grid <= .94), axis=(1, 2))
    brightness = np.ptp(grid @ LUMA, axis=1) >= .025
    usable = grid[inside & brightness]
    singular = np.linalg.svd(usable, compute_uv=False)
    supported = singular[singular[:, 1] >= .01 * singular[:, 0]]
    return {"tiles": len(grid), "range_qualified": len(usable), "rank_qualified": len(supported),
            "features": [float(np.median(supported[:, 2] / supported[:, 1]))]
            if len(supported) >= MIN_TILES else None}


def check_controls():
    axis = np.linspace(0., 1., TILE)
    x, y = np.meshgrid(axis, axis)
    a, b = .1 + .38 * x, .04 + .45 * y
    plane = a[..., None] * (.9, .47, .3) + b[..., None] * (.16, .55, .95)
    curved = plane.copy()
    curved[..., 0] += 2. * np.square(curved[..., 0] - .32)
    one_color = (a + b)[..., None] * np.array((.5, .4, .6))
    controls = {name: measure_tiles(np.tile(values, (6, 6, 1))) for name, values in
                (("plane", plane), ("curve", curved), ("one_color", one_color))}
    if not (controls["plane"]["features"][0] < 1e-12
            and controls["curve"]["features"][0] > .02
            and controls["one_color"]["features"] is None
            and controls["one_color"]["rank_qualified"] == 0):
        raise ValueError("Analytic plane and rank controls failed")
    return controls


def read_references(archive, inputs, reverse):
    stats, photos = {}, {}
    all_roles = [(family, encoding, role) for family in GROUPS for encoding in ENCODINGS for role in ROLES]
    for family, encoding, role in reversed(all_roles) if reverse else all_roles:
        case = f"{family}/{encoding}"
        identity = inputs[family][encoding][role]["input"]
        path = archive / "inputs" / case / f"{role}.{encoding}"
        frame = checked_rgb(path, identity)
        photos.setdefault(case, {})[role] = frame
        stats.setdefault(case, {})[role] = {"sha256": identity, **measure_tiles(linear(frame))}
    return ({case: dict(sorted(rows.items())) for case, rows in sorted(stats.items())}, photos)


def score(out, archive, photos, pending, receipts):
    results = {}
    for case, (original, regions, warm_look, baseline) in sorted(pending.items()):
        folder = out / case
        expected_path = archive / "comparisons" / case / "expected.png"
        expected = read_export(expected_path, digest(expected_path), original.shape)
        np.testing.assert_array_equal(expected, warm_look)
        files = receipts[case]
        np.testing.assert_array_equal(read_export(folder / "identity.png", files["identity"], original.shape), original)
        candidate = {role: read_export(folder / f"{role}.png", files[role], original.shape) for role in ROLES}
        arms = {"13": baseline, "13 half": {role: finish_spatial(original, frame, .5)
                                          for role, frame in baseline.items()}, "plane": candidate}
        metrics = {name: measure(original, expected, frames, regions) for name, frames in arms.items()}
        old, new = scalar_checks(metrics["13"]), scalar_checks(metrics["plane"])
        lost = sorted(check for check, value in old.items() if value and not new[check])
        board = panel(folder / "compare.png", {
            role: {"reference": photos[case][role], "target": original, "13": baseline[role],
                   "13 half": arms["13 half"][role], "plane": candidate[role],
                   "expected": expected if role.endswith("-on") else original}
            for role in ROLES
        })
        results[case] = {"metrics": metrics, "lost_baseline_checks": lost, "board_sha256": board}
    return results


def run(base, out, reverse):
    start = monotonic()
    controls = check_controls()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUT_HASH)
    exports = checked_json(archive / "exports.json", EXPORT_HASH)
    stats, photos = read_references(archive, inputs, reverse)
    predicted = screen(stats)
    out.mkdir()
    json_to(out / "predictions.json", predicted)
    tables, look_ids, _ = read_tables(base / "openstill-look-intake-source")
    pending, receipts = prepare_exports(out, archive, cohorts(base), photos, stats, predicted, inputs, exports,
                                        tables[LOOK])
    results = score(out, archive, photos, pending, receipts)
    correct = {case: {role: row["state"] == role.rsplit("-", 1)[1] for role, row in rows.items()}
               for case, rows in predicted.items()}
    primary = {case: rows for case, rows in correct.items() if case.split("/")[0] in GROUPS[:2]}
    sources = {family: sum(sum(rows.values()) for case, rows in primary.items() if case.split("/")[0] == family)
               for family in GROUPS[:2]}
    states = {f"{encoding}/{state}": sum(value for case, rows in primary.items()
                                          if case.endswith("/" + encoding)
                                          for role, value in rows.items() if role.endswith("-" + state))
              for encoding in ENCODINGS for state in ("off", "on")}
    complete = {arm: sum(results[case]["metrics"][arm]["exact_gate"] for case in primary)
                for arm in ("13", "13 half", "plane")}
    lost = sum(len(row["lost_baseline_checks"]) for row in results.values())
    advance = (sum(sources.values()) >= 14 and min(sources.values()) >= 6 and min(states.values()) >= 3
               and complete["plane"] == 4 and lost == 0)
    if monotonic() - start > 180:
        raise TimeoutError("Exceeded the prespecified CPU budget")
    json_to(out / "results.json", {"controls": controls, "look": look_ids[LOOK], "descriptors": stats,
                                  "correctness": correct, "by_family": sources, "by_encoding_state": states,
                                  "primary_gates": complete, "lost_baseline_checks": lost, "advance": advance,
                                  "cases": results, "driver_sha256": digest(Path(__file__)),
                                  "protocol_sha256": digest(PROTOCOL)})
    print(sources, states, complete, "lost", lost, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.out.absolute(), args.reverse)
