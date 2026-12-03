"""Render minimum-error single-axis diagnostics from frozen authored portrait exports."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_lutbench_shared_look_coverage import LUMA, measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


HERE = Path(__file__).resolve().parent
GOLD = "pixls-creator-gold200-run-a"
GOLD_INPUTS = "pixls-creator-gold200-prepared-a"
REPID = "repid-replay-c"
MANIFESTS = {
    "gold_exports": (f"{GOLD}/exports.json", "a5b285d17bb015a236a57b502fc858842662a7b8d1ad7154bc94ed3b5aabeb1b"),
    "gold_report": (f"{GOLD}/results.json", "2cc0b4b5aa60d877ac43b0e15eb708e7a978cc479beccad1a8adf8ccd1a885ca"),
    "gold_inputs": (f"{GOLD_INPUTS}/sources.json", "956b5447ca88b8c26c79b67de32593dee1c1062405b67b3424995ecebb9b1ede"),
    "repid_report": (f"{REPID}/results.json", "18199cb8d7d272d453320b32856e2df897f9a9c7149fbc5b1890c28cdb38990f"),
    "repid_exports": (f"{REPID}/render-receipt.json", "cb00031a1ca4a3f533e4c738ef93f963b4bd59419676ba11dd9b26bd75a69c37"),
}
REPID_MASKS = {
    "0804": "f0bb2ee82aa865c780ac0f43bbe14e70b41237cbbafd761b5c8e547bae4c2758",
    "1831": "2fd1c8255a969e4f9f114c6f17467a6dbc0293b13fd6e9b717912ee4f0db8c65",
}


def luma_only(prediction, truth):
    current = prediction.astype(np.int16)
    differences = truth.astype(np.int16) - current
    offset = np.median(differences, axis=-1).astype(np.int16)
    safe = np.clip(offset, -current.min(axis=-1), 255 - current.max(axis=-1))
    return (current + safe[..., None]).astype(np.uint8)


def chroma_only(prediction, truth):
    answer = truth.astype(np.float64)
    target_luma = prediction @ LUMA
    luma_gap = target_luma - answer @ LUMA
    direction = np.sign(luma_gap)
    budget = np.abs(luma_gap)
    optimum = answer.copy()
    for channel in np.argsort(-LUMA):
        weight = LUMA[channel]
        room = np.where(direction < 0, answer[..., channel], 255 - answer[..., channel])
        move = np.minimum(np.maximum(0, budget) / weight, room)
        optimum[..., channel] += direction * move
        budget -= weight * move
    if np.abs(optimum @ LUMA - target_luma).max() > 1e-8:
        raise ValueError("Could not keep the original display luma")
    rounded = np.rint(optimum).astype(np.uint8)
    if np.abs(rounded @ LUMA - target_luma).max() > .50000001:
        raise ValueError("RGB8 quantization changed display luma beyond half a code")
    return optimum, rounded


def controls():
    current = np.array([[[17, 100, 239], [201, 42, 33], [120, 102, 100], [0, 0, 0]]], np.uint8)
    truth = np.array([[[0, 80, 223], [234, 252, 30], [136, 118, 116], [255, 255, 255]]], np.uint8)
    predicted_luma = luma_only(current, truth)
    for before, goal, output in zip(current[0], truth[0], predicted_luma[0], strict=True):
        start = before.astype(np.int16)
        offsets = np.arange(-start.min(), 256 - start.max())
        trials = start + offsets[:, None]
        errors = np.abs(trials - goal).sum(axis=1)
        assert np.abs(output.astype(np.int16) - goal).sum() == errors.min()
    _, color_identity = chroma_only(current, current)
    np.testing.assert_array_equal(color_identity, current)
    np.testing.assert_array_equal(luma_only(current, current), current)


def checked_record(base, key):
    name, identity = MANIFESTS[key]
    path = base / name
    if digest(path) != identity:
        raise ValueError(f"Changed workbench receipt: {name}")
    return json.loads(path.read_bytes())


def read_state(folder, target, ref_state, recorded):
    row = recorded["13"]["outputs"][target][ref_state]
    path = folder / "13" / "cases" / target / f"{ref_state}.png"
    if row["analysis"]["method"] != "grid":
        raise ValueError("Expected ordinary spatial inference, without same-image replay")
    return checked_rgb(path, row["output"])


def cohort(base):
    gold_exports = checked_record(base, "gold_exports")
    gold_inputs = checked_record(base, "gold_inputs")
    gold_report = checked_record(base, "gold_report")
    bounds_path = HERE / "pixls-creator-gold200-regions.json"
    if digest(bounds_path) != gold_report["region_sha256"]:
        raise ValueError("Changed Gold 200 regions")
    boxes = json.loads(bounds_path.read_bytes())
    for target, donor in (("home", "statue"), ("statue", "home")):
        source = base / GOLD_INPUTS / "a"
        hashes = gold_inputs["photos"][target]["pngs"]["a"]
        original, edited = [checked_rgb(source / f"{target}-{state}.png", hashes[state]) for state in ("off", "on")]
        arms = {state: read_state(base / GOLD, target, f"{donor}-{role}", gold_exports)
                for state, role in (("unchanged", "off"), ("authored", "on"))}
        paired = gold_report["cases"][f"{target}-from-{donor}-on"]["paired_diagnostic"]
        paired_fit = checked_rgb(base / GOLD / f"{target}-from-{donor}-on-paired.png", paired["sha256"])
        yield f"gold-{target}", original, edited, arms, areas_for(original, boxes[target]), paired_fit

    repid = checked_record(base, "repid_report")
    repid_exports = checked_record(base, "repid_exports")
    for target, mask_hash in REPID_MASKS.items():
        folder = base / REPID
        identities = repid_exports["input"][target]
        original, edited = [checked_rgb(folder / "inputs" / f"{target}-{state}.png", identities[state]["png"])
                            for state in ("original", "plus25")]
        expected = checked_rgb(folder / target / "desired.png", repid["pairs"][target]["files"]["desired"])
        np.testing.assert_array_equal(expected, finish_spatial(original, edited, STRENGTH))
        path = folder / target / "areas.npz"
        if digest(path) != mask_hash:
            raise ValueError("Changed REPID regions")
        with np.load(path, allow_pickle=False) as archive:
            masks = {name: archive[name] for name in archive.files}
        arms = {state: read_state(folder, target, role, repid_exports["workbenches"])
                for state, role in (("unchanged", "original"), ("authored", "plus25"))}
        paired = repid["pairs"][target]["files"]["cubic"]
        paired_fit = checked_rgb(folder / target / "cubic.png", paired)
        yield f"repid-{target}", original, edited, arms, masks, paired_fit


def run(base, out):
    controls()
    out.mkdir()
    cases = {}
    comparisons = {}
    for key, original, edited, arms, regions, pair_fit in cohort(base):
        ideal = finish_spatial(original, edited, STRENGTH)
        folder = out / key
        folder.mkdir()
        case = {}
        for state, prediction in arms.items():
            truth = ideal if state == "authored" else original
            bright = luma_only(prediction, truth)
            minimum_color, color = chroma_only(prediction, truth)
            paired = pair_fit if state == "authored" else original
            photos = {"13": prediction, "luma_only": bright, "chroma_only": color, "known_pair": paired}
            errors = {arm: {zone: measure(image, original, truth, area) for zone, area in regions.items()}
                      for arm, image in photos.items()}
            minimum_rgb = np.abs(minimum_color - truth).mean(axis=-1)
            proof = {zone: float(minimum_rgb[area].mean()) for zone, area in regions.items() if area.any()}
            hashes = {arm: save(folder / f"{state}-{arm}.png", image)
                      for arm, image in photos.items() if arm in ("luma_only", "chroma_only")}
            case[state] = {"scores": errors, "exact_continuous_chroma_mae": proof,
                           "hashes": hashes, "passed": {arm: passed_image(item) for arm, item in errors.items()}}
            if state == "authored":
                comparisons[key] = {"ordinary_13": prediction, "best_luma": bright, "best_chroma": color,
                                    "paired_reference": paired, "target_look": truth}
        cases[key] = case
    board = panel(out / "compare.png", comparisons)
    json_to(out / "axis-results.json", {"strength": STRENGTH, "model": CHECKPOINT,
                                       "source_manifests": MANIFESTS, "cases": cases, "board": board})
    print({key: {state: row["passed"] for state, row in case.items()} for key, case in cases.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
