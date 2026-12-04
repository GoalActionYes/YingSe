"""Evaluate the frozen CanonCGT model on authored edit and unchanged references."""

from argparse import ArgumentParser
from pathlib import Path

from canonical_final import CanonicalFinal
from probe_authored_portrait_axis_limits import GOLD_INPUTS, MANIFESTS, REPID, checked_record, cohort
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


def reference_pairs(base):
    gold = checked_record(base, "gold_inputs")
    repid = checked_record(base, "repid_exports")
    for target, donor in (("home", "statue"), ("statue", "home")):
        hashes = gold["photos"][donor]["pngs"]["a"]
        yield f"gold-{target}", {
            phase: checked_rgb(base / GOLD_INPUTS / "a" / f"{donor}-{state}.png", hashes[state])
            for phase, state in (("unchanged", "off"), ("authored", "on"))
        }
    for target, donor in (("0804", "1831"), ("1831", "0804")):
        identities = repid["input"][donor]
        yield f"repid-{target}", {
            phase: checked_rgb(base / REPID / "inputs" / f"{donor}-{state}.png", identities[state]["png"])
            for phase, state in (("unchanged", "original"), ("authored", "plus25"))
        }


def run(base, output):
    model = CanonicalFinal("cuda")
    output.mkdir()
    references = dict(reference_pairs(base))
    cases, pictures = {}, {}
    for name, original, edited, baseline, masks, known_pair in cohort(base):
        case = {}
        for phase, reference in references[name].items():
            prediction, _ = model.predict(original, reference)
            automatic = finish_spatial(original, prediction, STRENGTH)
            desired = finish_spatial(original, edited, STRENGTH) if phase == "authored" else original
            frames = {
                "13": baseline[phase],
                "13-half": finish_spatial(original, baseline[phase], .5),
                "CanonCGT": automatic,
                "known-pair": known_pair if phase == "authored" else original,
            }
            hashes = {method: save(output / f"{name}-{phase}-{method}.png", frame)
                      for method, frame in frames.items()}
            scores = {method: {region: measure(frame, original, desired, mask) for region, mask in masks.items()}
                      for method, frame in frames.items()}
            case[phase] = {"passed": {method: passed_image(score) for method, score in scores.items()},
                           "scores": scores, "png_sha256": hashes}
            pictures[f"{name} / {phase}"] = {
                "reference": reference, "13": frames["13"], "CanonCGT": automatic,
                "paired replay": frames["known-pair"], "desired": desired,
            }
        cases[name] = case
    json_to(output / "evidence.json", {"strength": STRENGTH, "baseline": CHECKPOINT,
                                     "external_model": model.provenance, "manifests": MANIFESTS,
                                     "board_sha256": panel(output / "compare.png", pictures), "cases": cases})
    for name, case in cases.items():
        print(name, {phase: row["passed"] for phase, row in case.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base, args.output)
