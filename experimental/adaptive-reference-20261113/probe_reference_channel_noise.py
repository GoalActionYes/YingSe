"""Screen signal-normalized color detail on matched capture-versus-warm-edit photos."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH, read_baseline, render
from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_physical_blue_global_fit import linear
from probe_reference_local_contrast import scalar_checks
from probe_reference_log_edge_style import ENCODINGS, GROUPS, screen
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("reference-channel-noise-protocol.md")
TILE = 16
MIN_TILES = 32
BUDGET = 180


def detail_statistic(rgb):
    height, width = (n // TILE for n in rgb.shape[:2])
    tiles = rgb[:height * TILE, :width * TILE].reshape(height, TILE, width, TILE, 3).transpose(0, 2, 1, 3, 4)
    means = tiles.mean(axis=(2, 3))
    valid_means = ((means >= .025) & (means <= .90)).all(axis=-1)
    coarse = tiles.reshape(height, width, 4, 4, 4, 4, 3).mean(axis=(3, 5)).reshape(height, width, 16, 3)
    flat = (np.ptp(coarse, axis=2) <= .04).all(axis=-1)
    diagonal = (tiles[:, :, ::2, ::2] + tiles[:, :, 1::2, 1::2]
                - tiles[:, :, ::2, 1::2] - tiles[:, :, 1::2, ::2]) / 2.
    power = np.square(diagonal).mean(axis=(2, 3))
    useful_residual = (power[..., (0, 2)] > 1e-8).all(axis=-1)
    considered = valid_means & flat
    valid = considered & useful_residual
    info = {"tile_count": height * width, "flat_valid_means": int(considered.sum()),
            "valid_detail_tiles": int(valid.sum()), "channel_power_per_linear_mean": None, "features": None}
    if info["valid_detail_tiles"] >= MIN_TILES:
        rates = np.median(power[valid] / means[valid], axis=0)
        info["channel_power_per_linear_mean"] = rates.tolist()
        info["features"] = [float(np.log(rates[0] / rates[2]))]
    return info


def analytic_controls():
    rng = np.random.default_rng(20261204)
    gains = np.array([1.35, 1., .75])
    levels = np.linspace(.12, .48, 16 ** 2).reshape(16, 16)
    base = np.repeat(np.repeat(levels, TILE, axis=0), TILE, axis=1)[..., None]
    base = np.broadcast_to(base, (*base.shape[:2], 3))
    photons = 2500
    optical = rng.poisson(base * gains * photons) / photons
    digital = rng.poisson(base * photons) / photons * gains
    no_noise = detail_statistic(base)
    light, edit = (detail_statistic(photo) for photo in (optical, digital))
    if no_noise["features"] is not None or light["features"] is None or edit["features"] is None:
        raise ValueError("Analytic tile support control failed")
    gap = edit["features"][0] - light["features"][0]
    mean_error = float(np.abs(digital.mean(axis=(0, 1)) - optical.mean(axis=(0, 1))).max())
    if gap < .40 or mean_error > .002:
        raise ValueError("Equal-mean Poisson control did not distinguish optical and digital gains")
    return {"no_noise": no_noise, "simulated_optical": light, "simulated_digital": edit,
            "score_gap": gap, "max_channel_mean_gap": mean_error}


def load_references(archive, inputs, reverse):
    stats, photos = {}, {}
    combinations = [(group, encoding, role) for group in GROUPS for encoding in ENCODINGS for role in ROLES]
    for group, encoding, role in reversed(combinations) if reverse else combinations:
        case = f"{group}/{encoding}"
        path = archive / "inputs" / case / f"{role}.{encoding}"
        identity = inputs[group][encoding][role]["input"]
        frame = checked_rgb(path, identity)
        fields = detail_statistic(linear(frame))
        stats.setdefault(case, {})[role] = {"sha256": identity, **fields}
        photos.setdefault(case, {})[role] = frame
    ordered = {case: dict(sorted(roles.items())) for case, roles in sorted(stats.items())}
    return ordered, photos


def prepare_exports(out, archive, fixtures, photos, stats, predicted, inputs, exports, table):
    pending, receipts = {}, {}
    for case, roles in sorted(predicted.items()):
        family, _ = case.split("/")
        _, _, original, regions, identity = fixtures[family]
        if identity["target"] != inputs[family]["original"]["target"]:
            raise ValueError(f"Target identity changed: {case}")
        baseline = read_baseline(archive, exports, case, original, stats[case])
        look = apply_table(original, table)
        folder = out / case
        folder.mkdir(parents=True)
        files = {}
        for role in ROLES:
            candidate = render(photos[case][role], original, look, roles[role]["state"], baseline[role])
            files[role] = save(folder / f"{role}.png", candidate)
        off = render(original, original, look, "on", look)
        np.testing.assert_array_equal(off, original)
        files["identity"] = save(folder / "identity.png", off)
        receipts[case] = files
        pending[case] = (original, regions, look, baseline)
    json_to(out / "renders.json", receipts)
    return pending, receipts


def score_exports(out, archive, photos, pending, receipts):
    results = {}
    for case, (original, regions, warm_look, baseline) in pending.items():
        folder = out / case
        expected_path = archive / "comparisons" / case / "expected.png"
        expected = read_export(expected_path, digest(expected_path), original.shape)
        np.testing.assert_array_equal(expected, warm_look)
        files = receipts[case]
        identity = read_export(folder / "identity.png", files["identity"], original.shape)
        np.testing.assert_array_equal(identity, original)
        images = {role: read_export(folder / f"{role}.png", files[role], original.shape) for role in ROLES}
        output = {"13": baseline, "13 half": {key: finish_spatial(original, frame, .5)
                                              for key, frame in baseline.items()}, "noise": images}
        scores = {mode: measure(original, expected, rows, regions) for mode, rows in output.items()}
        previous, candidate = (scalar_checks(scores[mode]) for mode in ("13", "noise"))
        lost = sorted(check for check, passed in previous.items() if passed and not candidate[check])
        board = panel(folder / "compare.png", {
            role: {"reference": photos[case][role], "target": original, "13": baseline[role],
                   "noise readout": images[role], "expected": expected if role.endswith("-on") else original}
            for role in ROLES
        })
        results[case] = {"metrics": scores, "lost_baseline_checks": lost, "board_sha256": board}
    return results


def run(base, out, reverse):
    start = monotonic()
    synthetic = analytic_controls()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUT_HASH)
    exports = checked_json(archive / "exports.json", EXPORT_HASH)
    stats, photos = load_references(archive, inputs, reverse)
    predicted = screen(stats)
    out.mkdir()
    json_to(out / "predictions.json", predicted)
    tables, look_ids, _ = read_tables(base / "openstill-look-intake-source")
    pending, receipts = prepare_exports(out, archive, cohorts(base), photos, stats, predicted, inputs, exports,
                                        tables[LOOK])
    results = score_exports(out, archive, photos, pending, receipts)
    correctness = {case: {role: row["state"] == role.rsplit("-", 1)[1] for role, row in rows.items()}
                   for case, rows in predicted.items()}
    primary = {case: rows for case, rows in correctness.items() if case.split("/")[0] in GROUPS[:2]}
    sources = {family: sum(sum(rows.values()) for case, rows in primary.items() if case.startswith(family + "/"))
               for family in GROUPS[:2]}
    states = {f"{encoding}/{state}": sum(correct for case, rows in primary.items() if case.endswith("/" + encoding)
                                         for name, correct in rows.items() if name.endswith("-" + state))
              for encoding in ENCODINGS for state in ("off", "on")}
    complete = {arm: sum(results[case]["metrics"][arm]["exact_gate"] for case in primary)
                for arm in ("13", "13 half", "noise")}
    lost = sum(len(row["lost_baseline_checks"]) for row in results.values())
    advance = (sum(sources.values()) >= 14 and min(sources.values()) >= 6 and min(states.values()) >= 3
               and complete["noise"] == 4 and lost == 0)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Exceeded the frozen CPU budget")
    json_to(out / "results.json", {"controls": synthetic, "look": look_ids[LOOK], "descriptors": stats,
                                  "correctness": correctness, "by_family": sources, "by_encoding_state": states,
                                  "primary_gates": complete, "lost_baseline_checks": lost, "advance": advance,
                                  "cases": results, "driver_sha256": digest(Path(__file__)),
                                  "protocol_sha256": digest(PROTOCOL)})
    print(sources, states, complete, "lost", lost, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base.absolute(), args.out.absolute(), args.reverse)
