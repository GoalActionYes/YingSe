"""Replay real edits from reference originals with only one original color component."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import (
    GOLD_INPUTS, MANIFESTS, REPID, REPID_MASKS, checked_record, cohort,
)
from probe_authored_sparse_correspondence import fit
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate
from probe_lutbench_shared_look_coverage import LUMA
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


BUDGET = 120
ARMS = ("full", "original-luma", "original-chroma")
PHASES = ("unchanged", "authored")


def mix_components(luma_source, chroma_source):
    """Combine encoded luma and RGB chroma without changing the chroma direction."""
    luma = (luma_source @ LUMA)[..., None]
    chroma = chroma_source - (chroma_source @ LUMA)[..., None]
    room = np.where(chroma > 0, 255 - luma, luma)
    limit = np.divide(room, np.abs(chroma), out=np.full_like(chroma, np.inf), where=chroma != 0)
    scale = np.minimum(1.0, limit.min(axis=-1, keepdims=True))
    combined = luma + scale * chroma
    assert combined.min() >= -1e-8 and combined.max() <= 255 + 1e-8
    output = np.rint(combined).astype(np.uint8)
    luma_error = float(np.abs((output @ LUMA) - luma[..., 0]).max())
    if luma_error > .50000001:
        raise ValueError("Encoded luma differs by more than half a code after rounding")
    return output, {
        "max_luma_rounding_error": luma_error,
        "gamut_limited_fraction": float(np.mean(scale < 1 - 1e-8)),
        "max_gamut_chroma_reduction": float(np.abs((1 - scale) * chroma).max()),
    }


def originals(base):
    gold = checked_record(base, "gold_inputs")
    repid = checked_record(base, "repid_exports")
    images = {}
    for name in ("home", "statue"):
        images[f"gold-{name}"] = checked_rgb(
            base / GOLD_INPUTS / "a" / f"{name}-off.png", gold["photos"][name]["pngs"]["a"]["off"]
        )
    for name in REPID_MASKS:
        images[f"repid-{name}"] = checked_rgb(
            base / REPID / "inputs" / f"{name}-original.png", repid["input"][name]["original"]["png"]
        )
    return images


def predict(base, output, reverse, deadline):
    references = dict(reference_pairs(base))
    images = originals(base)
    records = {}
    for name in sorted(images, reverse=reverse):
        records[name] = {}
        before = references[name]["unchanged"]
        yy, xx = np.indices(before.shape[:2])
        train = (xx // 16 + yy // 16) % 2 == 0
        for phase in PHASES[::(-1 if reverse else 1)]:
            after = references[name][phase]
            variants = {
                "full": (before, None),
                "original-luma": mix_components(before, after),
                "original-chroma": mix_components(after, before),
            }
            records[name][phase] = {}
            for arm in ARMS[::(-1 if reverse else 1)]:
                if monotonic() >= deadline:
                    raise TimeoutError("Reached the fixed replay budget")
                source, audit = variants[arm]
                if phase == "unchanged":
                    np.testing.assert_array_equal(source, before)
                frame, info = fit(source, after, train, None, images[name])
                path = output / f"{name}-{phase}-{arm}.png"
                records[name][phase][arm] = {"png": save(path, frame), "reference_fit": info, "components": audit}
        print(name, "predictions saved", flush=True)
    json_to(output / "predictions.json", records)
    return records


def score(base, output, records):
    cases, pictures = {}, {}
    for name, original, edited, baseline, regions, paired in cohort(base):
        expected = finish_spatial(original, edited, STRENGTH)
        frames = {"13": baseline, **{arm: {} for arm in ARMS}}
        for phase in PHASES:
            desired = original if phase == "unchanged" else expected
            for arm in ARMS:
                record = records[name][phase][arm]
                path = output / f"{name}-{phase}-{arm}.png"
                frames[arm][phase] = checked_rgb(path, record["png"])
                if phase == "unchanged":
                    np.testing.assert_array_equal(frames[arm][phase], original)
            np.testing.assert_array_equal(frames["full"][phase], original if phase == "unchanged" else paired)
            pictures[f"{name} / {phase}"] = {
                **{arm: states[phase] for arm, states in frames.items()}, "desired": desired,
            }

        cases[name] = {}
        for arm, states in frames.items():
            values = evaluate(name, original, expected, states, regions)["regions"]
            passed = {phase: passed_image(rows) for phase, rows in values.items()}
            if arm != "13":
                for phase, gate in (("off", "unchanged"), ("on", "authored")):
                    passed[phase] &= records[name][gate][arm]["reference_fit"]["accepted"]
            passed["joint"] = all(passed.values())
            cases[name][arm] = {"scores": values, "passed": passed}

        if not cases[name]["full"]["passed"]["joint"]:
            raise ValueError(f"Known paired result failed the joint control: {name}")
        print(name, {arm: result["passed"] for arm, result in cases[name].items()}, flush=True)

    json_to(output / "evidence.json", {
        "strength": STRENGTH, "manifests": MANIFESTS, "predictions": records, "cases": cases,
        "board_sha256": panel(output / "compare.png", pictures),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    args.output.mkdir()
    deadline = monotonic() + BUDGET
    score(args.base, args.output, predict(args.base, args.output, args.reverse, deadline))
    if monotonic() > deadline:
        raise TimeoutError("Scoring finished past the fixed replay budget")
