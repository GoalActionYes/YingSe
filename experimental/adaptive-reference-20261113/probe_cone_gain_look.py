"""Compare frozen paired color gain fits in linear sRGB and CAT16 coordinates."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_affine_lattice_look_replay import INPUTS_SHA, REPLAYS_SHA, RESULTS_SHA, load_case, sample_indices
from probe_arri_shared_look import metrics
from probe_global_warm_light_look_overlap import LIGHTS, ROLES, score
from probe_target_lamp_crossed_look import FAMILIES, TARGET_LAMPS, added_endpoints, mean_rgb_error
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("cone-gain-look-protocol.md")
EXPORT_SHA = "f068273d97f590e61d030611db798fd021f9722998199aa42e3cede4b73a36b4"
REPID_RESULTS = "18199cb8d7d272d453320b32856e2df897f9a9c7149fbc5b1890c28cdb38990f"
REPID_RECEIPT = "cb00031a1ca4a3f533e4c738ef93f963b4bd59419676ba11dd9b26bd75a69c37"
REPID_AREAS = {
    "0804": "f0bb2ee82aa865c780ac0f43bbe14e70b41237cbbafd761b5c8e547bae4c2758",
    "1831": "2fd1c8255a969e4f9f114c6f17467a6dbc0293b13fd6e9b717912ee4f0db8c65",
}
CAT16 = np.array([[.401288, .650173, -.051461], [-.250268, 1.204414, .045854],
                  [-.002079, .048952, .953127]])
RGB_TO_XYZ = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750],
                       [.0193339, .1191920, .9503041]])
BASES = {"rgb_gain": np.eye(3), "cat16_gain": CAT16 @ RGB_TO_XYZ}
ARMS = ("13", "half", "cubic", *BASES)
LIMIT = 240


def write(path, value):
    path.write_bytes((json.dumps(value, allow_nan=False, sort_keys=True, indent=2) + "\n").encode())


def linear(rgb):
    x = rgb.astype(np.float64) / 255
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def encode(x):
    x = np.clip(x, 0, 1)
    return np.rint(255 * np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)).astype(np.uint8)


def transform(before, after, basis):
    usable = ((before > 2) & (before < 253) & (after > 2) & (after < 253)).all(axis=-1)
    count = int(usable.sum())
    if count < 512:
        return None, {"usable": count, "admitted": False}
    inverse = np.linalg.inv(basis)
    coordinates = linear(before[usable]) @ basis.T
    design = (coordinates[:, None, :] * inverse[None, :, :]).reshape(-1, 3)
    gain, _, rank, _ = np.linalg.lstsq(design, linear(after[usable]).ravel(), rcond=None)
    sane = bool(rank == 3 and ((.5 <= gain) & (gain <= 2)).all())
    matrix = inverse @ np.diag(gain) @ basis
    return matrix, {"gain": gain.tolist(), "rank": int(rank), "usable": count, "sane": sane}


def paint(original, matrix):
    rows = original.reshape(-1, 3)
    result = np.empty_like(rows)
    for start in range(0, len(rows), 256 * 1024):
        part = slice(start, start + 256 * 1024)
        result[part] = encode(linear(rows[part]) @ matrix.T)
    return result.reshape(original.shape)


def fit(before, after, basis):
    _, training, test = sample_indices(before.shape)
    x, y = (image.reshape(-1, 3) for image in (before, after))
    matrix, stats = transform(x[training], y[training], basis)
    if matrix is None:
        return matrix, stats
    delta = np.subtract(paint(x[test], matrix), y[test], dtype=np.int16)
    error = float(np.abs(delta).mean())
    return matrix, {**stats, "holdout_mae": error, "admitted": bool(stats["sane"] and error <= 3)}


def controls():
    rng = np.random.default_rng(20261204)
    samples = rng.integers(55, 195, size=(128, 128, 3), dtype=np.uint8)
    gain = np.array([1.1, .95, .84])
    result = {}
    for arm, basis in BASES.items():
        identity, stats = fit(samples, samples, basis)
        np.testing.assert_array_equal(paint(samples, identity), samples)
        expected = np.linalg.solve(basis, np.diag(gain) @ basis)
        fit_gain, validation = fit(samples, paint(samples, expected), basis)
        independent = encode(np.linalg.solve(basis, (gain * (linear(samples) @ basis.T)).reshape(-1, 3).T)
                             .T.reshape(samples.shape))
        np.testing.assert_array_equal(independent, paint(samples, expected))
        np.testing.assert_allclose(fit_gain, expected, atol=.001, rtol=0)
        assert stats["admitted"] and validation["admitted"]
        result[arm] = {"identity_exact": True, "coefficient_error_max": float(np.abs(fit_gain - expected).max())}
    return result


def generate(folder, references, targets, reverse):
    folder.mkdir()
    receipts = {}
    for label in sorted(references, reverse=reverse):
        before, after = references[label]
        receipts[label] = {}
        for name in sorted(BASES, reverse=reverse):
            matrix, info = fit(before, after, BASES[name])
            frozen = {"fit": info, "renders": {}}
            receipts[label][name] = frozen
            if matrix is None:
                continue
            identity, _ = fit(before, before, BASES[name])
            for target, original in sorted(targets.items(), reverse=reverse):
                assert np.array_equal(paint(original, identity), original)
                candidate = finish_spatial(original, paint(original, matrix), STRENGTH)
                frozen["renders"][target] = save(folder / f"{target}-{label}-{name}.png", candidate)
    return receipts


def per_region(original, expected, frames, masks, admitted):
    if not frames:
        return {"passed": False, "regions": {}}
    regions = score(original, expected, frames, masks)
    for zone, values in regions.items():
        area = masks[zone]
        values["signed_error"] = {lamp: mean_rgb_error(frames[f"{lamp}-on"], expected, area).tolist()
                                  for lamp in LIGHTS}
        values["endpoints"] = {lamp: added_endpoints(original, frames[f"{lamp}-on"], area) for lamp in LIGHTS}
        values["passed"] &= all(lamp["on_matches_authored_mae"] <= 3 for lamp in values["lights"].values())
    return {"fit_admitted": admitted, "passed": admitted and all(row["passed"] for row in regions.values()),
            "regions": regions}


def frozen_frames(parent, key, old_exports, old_replay):
    root = parent / "offline" / key
    result = {"13": {}, "half": {}, "cubic": {}}
    for role in ROLES:
        result["13"][role] = checked_rgb(parent / "normal" / "cases" / key / f"{role}.png",
                                        old_exports[key][role]["output"])
        result["half"][role] = checked_rgb(root / f"half-{role}.png", old_replay[key][role]["half"])
        result["cubic"][role] = checked_rgb(root / f"paired-{role}.png", old_replay[key][role]["paired"])
    return result


def crossed(parent, out, family, receipt, targets, renders, old):
    masks = {}
    for region, sha in receipt["regions"].items():
        path = parent / "input" / family / f"region-{region}.png"
        if digest(path) != sha:
            raise ValueError("Scoring mask changed")
        with Image.open(path) as image:
            masks[region] = np.asarray(image) == 255
    expected, exports, replay = old
    for target, original in targets.items():
        key = f"{family}/{target}"
        truth = checked_rgb(parent / "offline" / key / "expected.png", expected["cases"][key]["expected"])
        frames = frozen_frames(parent, key, exports, replay)
        fitted = {}
        tiles = {"original": original, "13-on": frames["13"]["base-on"], "cubic": frames["cubic"]["base-on"]}
        for mode in BASES:
            arms = [renders[lamp][mode] for lamp in LIGHTS]
            fitted[mode] = all(row["fit"]["admitted"] for row in arms)
            frames[mode] = {f"{lamp}-off": original for lamp in LIGHTS}
            for lamp, row in zip(LIGHTS, arms, strict=True):
                if target in row["renders"]:
                    frames[mode][f"{lamp}-on"] = checked_rgb(out / f"{target}-{lamp}-{mode}.png",
                                                            row["renders"][target])
        scores = {arm: per_region(original, truth, images if len(images) == len(ROLES) else {}, masks,
                                  fitted.get(arm, True)) for arm, images in frames.items()}
        if "base-on" in frames["cat16_gain"]:
            tiles["cat16"] = frames["cat16_gain"]["base-on"]
        tiles["expected"] = truth
        yield target, scores, tiles


def assess_family(scored, arm):
    rows = [scored[role][arm] for role in TARGET_LAMPS]
    left, right = (row["regions"] for row in rows)
    if not left or not right:
        return {"passed": False, "max_target_light_error": None, "regressions": []}
    drift = max(float(np.abs(np.subtract(left[z]["signed_error"][lamp], right[z]["signed_error"][lamp])).mean())
                for z in left for lamp in LIGHTS)
    regressions = []
    for target, group in scored.items():
        for zone, entry in group["cubic"]["regions"].items():
            new = group[arm]["regions"][zone]
            if entry["passed"] and (not new["passed"] or any(
                    new["endpoints"][lamp] - entry["endpoints"][lamp] > .02 for lamp in LIGHTS)):
                regressions.append(f"{target}/{zone}")
    return {"passed": all(row["passed"] for row in rows) and drift <= 3 and not regressions,
            "max_target_light_error": drift, "regressions": regressions}


def repid_score(root, out, renders, targets):
    results = checked_json(root / "results.json", REPID_RESULTS)
    scored, tiles = {}, {}
    for target, original in sorted(targets.items()):
        sha = results["pairs"][target]["files"]
        folder = root / target
        expected = checked_rgb(folder / "desired.png", sha["desired"])
        area_file = folder / "areas.npz"
        if digest(area_file) != REPID_AREAS[target]:
            raise ValueError("Changed REPID scoring masks")
        with np.load(area_file) as masks:
            areas = {name: masks[name] for name in ("whole", "face", "pale")}
        result = {"original": original, "expected": expected}
        scored[target] = {}
        for arm in ("stable-on", "13-on", "half", "cubic", *BASES):
            if arm in BASES:
                receipt = renders[target][arm]
                if target not in receipt["renders"]:
                    continue
                on = checked_rgb(out / target / f"{target}-positive-{arm}.png", receipt["renders"][target])
            else:
                on = checked_rgb(folder / f"{arm}.png", sha[arm])
            result[arm] = on
            scored[target][arm] = {name: metrics(original, expected, original, on, mask)
                                   for name, mask in areas.items()}
        current = scored[target].get("cat16_gain", {})
        baseline = scored[target]["cubic"]
        best = min(scored[target][arm]["whole"]["on_matches_authored_mae"]
                   for arm in ("stable-on", "13-on", "half", "cubic"))
        passed = len(current) == 3 and all(
            row["on_matches_authored_mae"] <= 3 and row["response_mae"] <= 3 and (
                row["original_matches_authored_mae"] <= 1 or .75 <= row["projection"] <= 1.25)
            for row in current.values())
        improved = passed and (current["whole"]["on_matches_authored_mae"] <= best - .25) and all(
            baseline[zone]["on_matches_authored_mae"] > 3 or
            current[zone]["on_matches_authored_mae"] <= baseline[zone]["on_matches_authored_mae"] + .1
            for zone in ("face", "pale"))
        scored[target]["passed"] = improved and renders[target]["cat16_gain"]["fit"]["admitted"]
        tiles[target] = {arm: result[arm] for arm in ("original", "13-on", "cubic", "cat16_gain", "expected") if arm in result}
    return scored, tiles


def run(base, out, reverse):
    started = monotonic()
    validation = controls()
    out.mkdir()
    parent = base / "target-lamp-crossed-look-a"
    inputs = checked_json(parent / "inputs.json", INPUTS_SHA)
    repid = base / "repid-replay-d"
    repid_inputs = checked_json(repid / "render-receipt.json", REPID_RECEIPT)["input"]
    crossed_targets, repid_targets = {}, {}
    receipts = {"crossed": {}, "repid": {}}
    for family in sorted(FAMILIES, reverse=reverse):
        references, targets = load_case(parent, family, inputs[family])
        crossed_targets[family] = targets
        reference_pairs = {lamp: (references[f"{lamp}-off"], references[f"{lamp}-on"]) for lamp in LIGHTS}
        receipts["crossed"][family] = generate(out / family, reference_pairs, targets, reverse)
    (out / "repid").mkdir()
    for target in sorted(repid_inputs, reverse=reverse):
        donor = next(key for key in repid_inputs if key != target)
        def picture(identity, role):
            return checked_rgb(repid / "inputs" / f"{identity}-{role}.png", repid_inputs[identity][role]["png"])

        repid_targets[target] = picture(target, "original")
        pair = (picture(donor, "original"), picture(donor, "plus25"))
        receipts["repid"][target] = generate(out / "repid" / target, {"positive": pair},
                                               {target: repid_targets[target]}, reverse)["positive"]
    write(out / "renders.json", receipts)
    old = (checked_json(parent / "results.json", RESULTS_SHA),
           checked_json(parent / "exports.json", EXPORT_SHA)["outputs"],
           checked_json(parent / "replays.json", REPLAYS_SHA))
    all_scores, verdicts, tiles = {}, {}, {}
    for family, targets in sorted(crossed_targets.items()):
        comparison = crossed(parent, out / family, family, inputs[family], targets, receipts["crossed"][family], old)
        all_scores[family] = {}
        for target, scores, row in comparison:
            all_scores[family][target], tiles[f"{family}/{target}"] = scores, row
        verdicts[family] = {arm: assess_family(all_scores[family], arm) for arm in ARMS}
    repid_scores, repid_tiles = repid_score(repid, out / "repid", receipts["repid"], repid_targets)
    tiles.update({f"repid/{key}": row for key, row in repid_tiles.items()})
    cheek = {arm: row["regions"]["cheek_right"]["lights"]["base"]["on_matches_authored_mae"]
             for arm, row in all_scores["gros"]["target-relit"].items() if row["regions"]}
    passed = (set(ARMS) <= cheek.keys() and cheek["cat16_gain"] <= cheek["cubic"] - .5 and
              cheek["cat16_gain"] <= cheek["rgb_gain"] - .25 and
              all(row["cat16_gain"]["passed"] for row in verdicts.values()) and
              all(row["passed"] for row in repid_scores.values()))
    write(out / "results.json", {
        "controls": validation, "groups": all_scores, "verdicts": verdicts, "repid": repid_scores,
        "right_cheek": cheek, "advance": passed, "driver": digest(Path(__file__)),
        "protocol": digest(PROTOCOL), "receipts": digest(out / "renders.json"),
        "panel": panel(out / "compare.png", dict(sorted(tiles.items()))),
    })
    elapsed = monotonic() - started
    if elapsed > LIMIT:
        raise TimeoutError(f"Exceeded {LIMIT} seconds: {elapsed:.2f}")
    print(f"Gros right cheek {cheek}; advance={passed}; elapsed={elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.out, args.reverse)
