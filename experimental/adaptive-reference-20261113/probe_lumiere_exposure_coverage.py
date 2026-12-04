
"""Check whether fixed RAW exposure brackets expand replay color coverage."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_commons_authored_portrait_replay import admit, pixels
from probe_lutbench_shared_look_coverage import measure
from probe_lumiere_portrait_stocks import REGIONS, STATES, STOCKS, text_digest
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, Picture
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


BASE_SHA = "6c84e8bef44ef783ac17503962c9ca50e320990045b1c0009eb0e95b4e38dcd3"
EXPOSURES = {"low-": -1, "": 0, "high-": 1}
STOCK_IDS = {"clean": None, "portra": "kodak-portra-400", "velvia": "fuji-velvia-50"}
SAMPLES = 24576
NEAR_DISTANCE = 12.0
ARMS = ("center", "bracket")
PROTOCOL = Path(__file__).with_name("lumiere-exposure-coverage-protocol.md")


def fixed_json(path, checksum):
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != checksum:
        raise ValueError(f"Changed evidence: {path.name}")
    return json.loads(payload)


def picture(root, info):
    return pixels(Picture(root / info["file"], info["sha256"]))


def registered(source, base, output):
    receipt = json.loads((source / "receipt.json").read_bytes())
    fixed = base["inputs"]
    if receipt["tool"] != fixed["tool"] or receipt["source"] != fixed["raw"]:
        raise ValueError("Raw source or native renderer changed")
    reports, pictures = {}, {}
    for photo, rows in receipt["photos"].items():
        expected = fixed["images"][photo]
        if set(rows) != {prefix + state for prefix in EXPOSURES for state in STATES}:
            raise ValueError(f"Wrong exposure states for {photo}")
        if any(rows[state]["sha256"] != expected[state] for state in STATES):
            raise ValueError(f"Original exposure changed for {photo}")
        center = rows["clean"]["state"]
        photos = {key: picture(source, row) for key, row in rows.items()}
        reports[photo] = {}
        for prefix, offset in EXPOSURES.items():
            for state in STATES:
                expected_state = {**center, "filmStockId": STOCK_IDS[state], "exposureEv": center["exposureEv"] + offset}
                if rows[prefix + state]["state"] != expected_state or photos[prefix + state].shape != (1100, 733, 3):
                    raise ValueError(f"Changed native state or size for {photo}/{prefix}{state}")
            for stock in STOCKS:
                geometry, ok = admit(photos[prefix + "clean"], photos[prefix + stock])
                reports[photo][prefix + stock] = {"geometry": geometry, "admitted": ok}
        pictures[photo] = photos
    json_to(output / "admission.json", reports)
    if not all(v["admitted"] for rows in reports.values() for v in rows.values()):
        raise ValueError("At least one bracket state did not pass existing registration")
    return receipt, pictures


def sample_checker(shape):
    y, x = np.ogrid[:shape[0], :shape[1]]
    return ((x // 16 + y // 16) % 2 == 0).ravel()


def samples(arm, before, after, checker):
    count = SAMPLES // len(before)
    train = np.flatnonzero(checker)
    selected = train[np.linspace(0, train.size - 1, count, dtype=int)]
    rgb = np.concatenate([x.reshape(-1, 3)[selected] for x in before])
    graded = np.concatenate([x.reshape(-1, 3)[selected] for x in after])
    weights = learn(rgb, graded, np.ones(SAMPLES, dtype=bool))
    colors = np.unique(rgb[((rgb > 2) & (rgb < 253)).all(axis=1)], axis=0)
    if weights is None or not len(colors):
        raise ValueError(f"Insufficient valid colors for {arm}")
    return cubic_mapping(weights), colors


def distance_frame(target, palette):
    colors, inverse = np.unique(target.reshape(-1, 3), axis=0, return_inverse=True)
    distances = cKDTree(palette).query(colors, k=1)[0]
    return distances[inverse].reshape(target.shape[:2])


def covered(distances, area):
    selected = distances[area]
    if len(selected) < 64:
        return {"pixels": len(selected), "available": False}
    return {"pixels": len(selected), "available": True, "within_12": float((selected <= NEAR_DISTANCE).mean()),
            "median": float(np.median(selected)), "p90": float(np.quantile(selected, .9))}


def render(pictures, out, reverse):
    # Filtering occurs inside the existing fitter, as in its 0 EV comparison.
    arms = {"center": ("",), "bracket": tuple(EXPOSURES)}
    names = sorted(pictures, reverse=reverse)
    result = {}
    for target, other in zip(names, reversed(names), strict=True):
        target_rgb = pictures[target]["clean"]
        reference = pictures[other]
        checker = sample_checker(reference["clean"].shape[:2])
        masks = areas_for(target_rgb, json.loads(REGIONS.read_bytes())[target])
        for stock in sorted(STOCKS, reverse=reverse):
            case = f"{target}-from-{other}-{stock}"
            result[case] = {}
            for arm, prefixes in arms.items():
                before = [reference[prefix + "clean"] for prefix in prefixes]
                after = [reference[prefix + stock] for prefix in prefixes]
                transform, palette = samples(arm, before, after, checker)
                measured = apply_mapping(reference["clean"], transform, 1)
                errors = np.abs(measured.astype(np.int16) - reference[stock]).reshape(-1, 3)[~checker]
                holdout = float(errors.mean())
                colors = distance_frame(target_rgb, palette)
                candidate = finish_spatial(target_rgb, apply_mapping(target_rgb, transform, 1), STRENGTH)
                file = f"{case}-{arm}.png"
                control = finish_spatial(target_rgb, target_rgb, STRENGTH)
                np.testing.assert_array_equal(control, target_rgb)
                result[case][arm] = {"mapping_holdout_mae": holdout, "admitted": holdout <= 3,
                                     "mapping_holdout_p95": float(np.quantile(errors, .95)),
                                     "sample_count": SAMPLES, "distinct_nonendpoint_samples": len(palette),
                                     "coverage": {key: covered(colors, mask) for key, mask in masks.items()},
                                     "file": file, "output_sha256": save(out / file, candidate),
                                     "identity": save(out / f"{target}-no-edit.png", control)}
    json_to(out / "predictions.json", dict(sorted(result.items())))


def score(source, baseline, out):
    parent = fixed_json(baseline / "results.json", BASE_SHA)
    predictions = json.loads((out / "predictions.json").read_bytes())
    bounds = json.loads(REGIONS.read_bytes())
    results, boards = {}, {}
    for case, arms in predictions.items():
        name, _, other, stock = case.split("-")
        source_hashes = parent["inputs"]["images"]
        def frozen(photo, state):
            return pixels(Picture(source / f"{photo}-{state}.png", source_hashes[photo][state]))
        original = frozen(name, "clean")
        truth = finish_spatial(original, frozen(name, stock), STRENGTH)
        masks = areas_for(original, bounds[name])
        row = {"original_full_fit": parent["states"][case]["paired_diagnostic"]}
        boards[case] = {"original": original, "reference": frozen(other, stock)}
        for arm in ARMS:
            record = arms[arm]
            result = pixels(Picture(out / record["file"], record["output_sha256"]))
            values = {key: measure(result, original, truth, mask) for key, mask in masks.items()}
            row[arm] = {**record, "scores": values, "pass": record["admitted"] and passed_image(values)}
            boards[case][arm] = result
        boards[case]["expected"] = truth
        results[case] = row
    json_to(out / "results.json", {"base_sha256": BASE_SHA, "protocol_sha256": text_digest(PROTOCOL),
                                  "regions_sha256": text_digest(REGIONS), "predictions_sha256": digest(out / "predictions.json"),
                                  "panel_sha256": panel(out / "compare.png", boards), "cases": results})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("render", "score"))
    parser.add_argument("source", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.stage == "render":
        parent = fixed_json(args.baseline / "results.json", BASE_SHA)
        args.output.mkdir()
        receipt, photos = registered(args.source, parent, args.output)
        source_hashes = {name: {phase: row["sha256"] for phase, row in values.items()}
                         for name, values in receipt["photos"].items()}
        json_to(args.output / "sources.json", source_hashes)
        render(photos, args.output, args.reverse)
    else:
        score(args.source, args.baseline, args.output)


if __name__ == "__main__":
    main()
