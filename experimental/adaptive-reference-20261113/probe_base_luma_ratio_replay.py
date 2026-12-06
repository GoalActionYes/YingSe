"""Measure how much existing style response survives an offline luminance re-anchor."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_authored_portrait_axis_limits import cohort
from probe_authored_split_components import signed_component
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_luma_chroma_decouple import LUMA, combine_linear, linear
from probe_near_ps_all_lit import GAINS, TAGS
from probe_near_ps_real_light_response import PEOPLE, regions, read_capture, measure_zones
from probe_signature_portrait_opposed_grades import passed_image
from probe_lightstage_face_intake import display
from probe_target_mirror_chroma import checked_rgb, checked_json, digest, json_to, panel, save
from spatial_render import finish_spatial


ARMS = ("additive", "relative")
PHASES = ("off", "on")
PROTOCOL = Path(__file__).with_name("base-luma-ratio-replay-protocol.md")
ALL_LIT = "near-ps-all-lit-run-20261206-c"


def replay(target, baseline):
    curves = {phase: linear(baseline[phase]) for phase in PHASES}
    base, edited = (curves[phase] @ LUMA for phase in PHASES)
    anchor = linear(target) @ LUMA
    add = anchor + (edited - base)
    support = base >= float(linear(np.array(4)))
    ratio = np.divide(edited, base, out=np.ones_like(base), where=support)
    desired = {"additive": add, "relative": np.where(support, anchor * ratio, add)}

    def generate(level, chroma):
        gray = np.broadcast_to(level[..., None], chroma.shape)
        return combine_linear(display(gray), chroma)[0]

    unchanged = generate(anchor, curves["off"])
    return {key: {"off": unchanged, "on": generate(level, curves["on"])}
            for key, level in desired.items()}, {
        "near_black_fallback": float((~support).mean()),
        "tone_clipped": {key: float(((level < 0) | (level > 1)).mean()) for key, level in desired.items()},
    }


def controls():
    target = np.full((16, 16, 3), 132, dtype=np.uint8)
    base = np.full_like(target, 70)
    edited = display(linear(base) * 1.5)
    expected = display(linear(target) * 1.5)
    predicted, _ = replay(target, {"off": base, "on": edited})
    np.testing.assert_array_equal(predicted["relative"]["off"], target)
    errors = {key: float(np.abs(value["on"].astype(np.int16) - expected).mean())
              for key, value in predicted.items()}
    assert errors["relative"] <= 1 and errors["additive"] >= 5
    identity, _ = replay(target, {"off": target, "on": target})
    for element in identity.values():
        np.testing.assert_array_equal(element["on"], target)
    black = np.zeros_like(target)
    guard, stats = replay(target, {"off": black, "on": edited})
    np.testing.assert_array_equal(guard["additive"]["on"], guard["relative"]["on"])
    assert stats["near_black_fallback"] == 1
    return errors


def lit_data(base):
    folder = base / ALL_LIT
    receipt = json.loads((folder / "evidence.json").read_bytes())
    manifest = base / "near-ps-portrait-intake-v1/tree.json"
    if digest(manifest) != receipt["source_manifest_sha256"] or receipt["gains_linear_srgb"] != GAINS.tolist():
        raise ValueError("Changed full-light intake")
    entries = {row["path"]: row for row in json.loads(manifest.read_bytes())["tree"] if row["type"] == "blob"}
    for person in PEOPLE:
        pixels, source = read_capture(base / "near-ps-real-light-20261206", entries, person, TAGS)
        if source != receipt["sources"][person]:
            raise ValueError("Changed full-light source")
        artifacts = receipt["results"][person]["strengths"]["13"]["outputs"]
        baseline = {key: checked_rgb(folder / f"{person}-13-{name}.png", artifacts[name])
                    for key, name in zip(PHASES, ("base", "edited"), strict=True)}
        target = pixels["base"]
        expected = finish_spatial(target, display(linear(target) * GAINS), .8)
        yield f"full-light-{person}", target, baseline, expected, regions(pixels["mask"])


def ratings(target, expected, frames, areas, full_light):
    if not full_light:
        return output_metrics(target, expected, frames, areas)
    phases = {"off": measure_zones(frames["off"], target, target, areas),
              "on": measure_zones(frames["on"], target, expected, areas),
              "response": measure_zones(frames["on"], target, expected, areas, frames["off"])}
    measurable = all(row.get("projection") is not None for row in phases["response"]["metrics"].values())
    return {"results": {key: row["metrics"] for key, row in phases.items()}, "measurable": measurable,
            "joint": measurable and all(row["passed"] for row in phases.values())}


def run(base, out, reverse):
    synthetic = controls()
    frozen = checked_json(base / BASELINE / "results.json", BASELINE_SHA)
    records, states = build_inputs(base, frozen)
    selected = {key: (row["kind"], row["target"], row["baseline"]) for key, row in records.items()
                if row["kind"] in ("author", "capture")}
    assert len(selected) == 6
    with_light = {key: (target, baseline, expected, areas)
                  for key, target, baseline, expected, areas in lit_data(base)}
    selected.update({key: ("full-light", target, baseline)
                     for key, (target, baseline, _, _) in with_light.items()})
    out.mkdir()
    predictions = {}
    for name in sorted(selected, reverse=reverse):
        _, target, baseline = selected[name]
        arms, receipt = replay(target, baseline)
        predictions[name] = {"diagnostics": receipt, "files": {
            key: {phase: save(out / f"{name}-{key}-{phase}.png", image)
                  for phase, image in pair.items()} for key, pair in arms.items()
        }}
    json_to(out / "predictions.json", dict(sorted(predictions.items())))

    authors = {name: (original, edited, masks) for name, original, edited, _, masks, _ in cohort(base)}
    report, boards = {}, {}
    for name, (kind, target, baseline) in sorted(selected.items()):
        is_lit = kind == "full-light"
        expected, areas = with_light[name][2:] if is_lit else truth(base, states, records[name], authors)
        images = {"13": baseline}
        for arm, paths in predictions[name]["files"].items():
            images[arm] = {phase: checked_rgb(out / f"{name}-{arm}-{phase}.png", hashval)
                           for phase, hashval in paths.items()}
        scores = {key: ratings(target, expected, value, areas, is_lit) for key, value in images.items()}
        component = {key: {zone: signed_component(pair["on"], target, expected, mask, pair["off"])
                            for zone, mask in areas.items() if np.count_nonzero(mask) >= 64}
                     for key, pair in images.items()}
        previous = scores["13"]["results"]
        losses = {arm: [[phase, zone] for phase, rows in previous.items() for zone, row in rows.items()
                        if passed_image({zone: row})
                        and not passed_image({zone: scores[arm]["results"][phase][zone]})]
                  for arm in ARMS}
        report[name] = {"kind": kind, "scores": scores, "component_response": component, "losses": losses}
        boards[name] = {"original": target, **{key: pair["on"] for key, pair in images.items()},
                        "expected": expected}
    json_to(out / "evidence.json", {
        "protocol_sha256": digest(PROTOCOL), "baseline_sha256": BASELINE_SHA,
        "near_ps_receipt_sha256": digest(base / ALL_LIT / "evidence.json"),
        "predictions_sha256": digest(out / "predictions.json"), "synthetic": synthetic, "cases": report,
        "board_sha256": panel(out / "compare.png", boards),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
