"""Compare portable color replay and an exact RGB8 lower bound on the frozen Film Stock pair."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_authored_sparse_correspondence import fit
from probe_lumiere_grain_color_bound import lower_bound, pack
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH
from spatial_render import finish_spatial


PARENT_SHA = "f9dd4311f76152702670bc3613178c0799d3bad3808b8638d0fd533b1c3e1037"
PROTOCOL = Path(__file__).with_name("leniwiec-paired-replay-protocol.md")
BOUNDS = {
    "arcade": {"skin": [(407, 264, 430, 287)], "light_material": [(496, 409, 535, 437)]},
    "brick": {"skin": [(408, 365, 420, 379)], "light_material": [(115, 232, 216, 258)]},
}
VIEWS = ("whole", "skin", "light_material")


def gate(scores, fit_accepted):
    return bool(fit_accepted and all(
        off["available"] and off["mae"] <= 3 and on["available"] and on["mae"] <= 3 and
        change["available"] and change["mae"] <= 3 and
        on["projection"] is not None and .75 <= on["projection"] <= 1.25 and
        change["projection"] is not None and .75 <= change["projection"] <= 1.25
        for off, on, change in zip(scores["off"].values(), scores["on"].values(),
                                   scores["difference"].values(), strict=True)
    ))


def make_prediction(reference, original, out, name):
    yy, xx = np.indices(reference["off"].shape[:2])
    train = (xx // 16 + yy // 16) % 2 == 0
    predictions = {}
    for phase in ("off", "on"):
        # This call can see the reference pair and target original only.
        predicted, proof = fit(reference["off"], reference[phase], train, None, original)
        if phase == "off":
            np.testing.assert_array_equal(predicted, original)
        filename = f"{name}-paired-{phase}.png"
        predictions[phase] = {"file": filename, "sha256": save(out / filename, predicted), "fit": proof}
    return predictions


def assess(source, archive, original, edited, out, name, predictions):
    original_hash = archive["native"][name]["off"]["app_sha256"]
    truth = finish_spatial(original, edited, STRENGTH)
    areas = areas_for(original, BOUNDS[name])
    masks = {zone: areas[zone] for zone in VIEWS}
    codes = pack(original)
    assessments, images = {}, {}
    for method, receipt in archive["scores"][name]["metrics"].items():
        if method == "half":
            path = lambda phase: source / f"{name}-half-{phase}.png"
        else:
            path = lambda phase: source / method / "cases" / name / f"{phase}.png"
            identity = source / method / f"identity-{original_hash}.png"
            np.testing.assert_array_equal(checked_rgb(identity, digest(identity)), original)
        images[method] = {phase: checked_rgb(path(phase), sha) for phase, sha in receipt["png"].items()}
    images["paired"] = {phase: checked_rgb(out / receipt["file"], receipt["sha256"])
                        for phase, receipt in predictions.items()}
    for method, frames in images.items():
        off, on = frames["off"], frames["on"]
        scores = {
            "off": {zone: measure(off, original, original, mask) for zone, mask in masks.items()},
            "on": {zone: measure(on, original, truth, mask) for zone, mask in masks.items()},
            "difference": {zone: measure(on, original, truth, mask, before=off) for zone, mask in masks.items()},
        }
        fit_accepted = method != "paired" or all(row["fit"]["accepted"] for row in predictions.values())
        assessments[method] = {"scores": scores, "complete_pass": gate(scores, fit_accepted)}
    bound = {zone: lower_bound(codes[mask], truth[mask])[0] for zone, mask in masks.items() if zone != "whole"}
    bound["whole"], best = lower_bound(codes.ravel(), truth.reshape(-1, 3))
    oracle = best.reshape(original.shape)
    comparison = {"original": original, "13": images["13"]["on"], "paired": images["paired"]["on"],
                  "RGB8 lower bound": oracle, "native look": truth}
    result = {"methods": assessments, "exact_rgb8_lower_bound": bound,
              "oracle_sha256": save(out / f"{name}-oracle.png", oracle), "paired_predictions": predictions}
    return result, comparison


def run(source, out, reverse):
    archive = checked_json(source / "results.json", PARENT_SHA)
    if (archive["stable_algorithm"], archive["candidate_checkpoint"], archive["strength"]) != (STABLE_SHA, CHECKPOINT, STRENGTH):
        raise ValueError("Unexpected baseline identity")
    order = tuple(sorted(BOUNDS, reverse=reverse))
    originals = {}
    for name in order:
        if archive["native"][name]["off_on_alignment"]["gradient_cosine"] < .90:
            raise ValueError(f"Native render pair is not aligned: {name}")
        originals[name] = {phase: checked_rgb(source / "native" / f"{name}-{phase}-app.png",
                                             archive["native"][name][phase]["app_sha256"])
                           for phase in ("off", "on")}
    out.mkdir()
    # Seal actual output hashes before any use of target truth in scoring.
    predictions = {name: make_prediction(originals[other], originals[name]["off"], out, name)
                   for name, other in zip(order, order[::-1], strict=True)}
    json_to(out / "predictions.json", dict(sorted(predictions.items())))
    result, boards = {}, {}
    for name in order:
        result[name], boards[name] = assess(source, archive, originals[name]["off"], originals[name]["on"],
                                            out, name, predictions[name])
        print(name, {method: row["complete_pass"] for method, row in result[name]["methods"].items()}, flush=True)
    json_to(out / "results.json", {"protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
                                   "parent_sha256": PARENT_SHA, "bounds": BOUNDS, "strength": STRENGTH,
                                   "cases": dict(sorted(result.items())),
                                   "board_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
