"""Check style information retained after removing a known reference baseline."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_cl3an_real_light_global_fit import encode, linearize
from probe_colour_density_ratio import evaluate
from probe_signature_portrait_opposed_grades import passed_image
from spatial_render import finish_spatial


NEW_MODES = ("additive", "relative")
S24_RECEIPT = "eac4bd5aeacf262a73fcd0c1cee6f532288080d823e0a205d91942b0e885ac40"
STRENGTH = .8


def rebase(target, before, after):
    if target.shape != before.shape or target.shape != after.shape:
        raise ValueError("The three RGB images must have the same geometry.")
    direct = target.astype(np.int16) + after.astype(np.int16) - before.astype(np.int16)
    original, off, on = [linearize(rgb.astype(float) / 255.) for rgb in (target, before, after)]
    relative = np.clip((original + .01) / (off + .01), .25, 4.)
    estimated = original + (on - off) * relative
    return {"additive": np.clip(direct, 0, 255).astype(np.uint8),
            "relative": np.rint(255. * encode(estimated)).astype(np.uint8)}


def controls():
    baseline = np.array([[[23, 59, 120], [70, 96, 163], [110, 141, 201]]], np.uint8)
    edited = baseline + np.array([[[8, 4, 2]]], np.uint8)
    original = np.array([[[10, 26, 108], [120, 109, 102], [156, 111, 74]]], np.uint8)
    for result in rebase(original, baseline, baseline).values():
        np.testing.assert_array_equal(result, original)
    for result in rebase(baseline, baseline, edited).values():
        np.testing.assert_array_equal(result, edited)
    control = rebase(original, baseline, edited)
    np.testing.assert_array_equal(control["additive"], original + np.array([[[8, 4, 2]]], np.uint8))
    if np.array_equal(control["additive"], control["relative"]):
        raise AssertionError("An additive code shift and a radiometric relative shift must be distinct here.")


def reveal(original, output):
    newly = (((output == 0) & (original != 0)) | ((output == 255) & (original != 255))).any(axis=-1)
    return float(newly.mean())


def save(out, folder, state):
    for arm, image in state.items():
        Image.fromarray(image).save(out / f"{folder}-{arm}.png")


def author_screen(base, out, reverse):
    from probe_authored_portrait_axis_limits import cohort

    looks, photos = {}, {}
    for case, source, edited, prior, masks, reference_pair in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        candidates = rebase(source, prior["unchanged"], prior["authored"])
        arms = {"13": prior, "paired": {"unchanged": source, "authored": reference_pair},
                **{mode: {"unchanged": source, "authored": effect} for mode, effect in candidates.items()}}
        expected = finish_spatial(source, edited, STRENGTH)
        rows = {}
        for name, frames in arms.items():
            evidence = evaluate(case, source, expected, frames, masks)["regions"]
            newly_clipped = reveal(source, frames["authored"])
            rows[name] = {"zones": evidence, "newly_clipped": newly_clipped,
                          "joint_pass": all(passed_image(detail) for detail in evidence.values()) and
                          (name not in NEW_MODES or newly_clipped <= .01)}
        save(out, case, {"truth": expected, **candidates})
        looks[case] = rows
        photos[case] = {"target": source, "13": prior["authored"], **candidates, "expected": expected}
    return looks, photos


def s24_screen(base, output, reverse):
    from probe_cic33_mixed_light_portrait import RESULT_AREAS
    from probe_s24_preference_wb import metrics
    from probe_target_mirror_chroma import checked_rgb

    folder = base / "s24-wb-preference-20261207/forward"
    receipt = (folder / "evidence.json").read_bytes()
    if sha256(receipt).hexdigest() != S24_RECEIPT:
        raise ValueError("Expected the frozen S24 comparison receipt.")
    record = json.loads(receipt)
    hashes = record["artifacts"]

    def load(name):
        return checked_rgb(folder / name, hashes[name])

    rows, photos = {}, {}
    for label in sorted(record["cases"], reverse=reverse):
        target = label.split("-", 1)[0]
        source = load(f"identical-{target}.png")
        off = load(f"target-{label}-neutral.png")
        on = load(f"target-{label}-preference.png")
        candidates = rebase(source, off, on)
        save(output, label, candidates)
        expected = load(f"expected-{label}.png")
        known = load(f"paired-{label}.png")
        intensity = source @ np.array([.2126, .7152, .0722])
        masks = {"whole": np.ones(source.shape[:2], bool),
                 "pale": (np.ptp(source, axis=-1) <= 22) & (intensity >= 95) & (intensity <= 220)}
        if target == "portrait":
            for zone, (left, top, right, bottom) in RESULT_AREAS.items():
                masks[zone] = np.zeros(source.shape[:2], bool)
                masks[zone][top:bottom, left:right] = True
        arms = {"ordinary": (off, on), "paired": (source, known),
                **{mode: (source, effect) for mode, effect in candidates.items()}}
        rows[label] = {mode: {"zones": {zone: metrics(source, expected, state[0], state[1], mask)
                                      for zone, mask in masks.items()},
                             "newly_clipped": reveal(source, state[1])}
                       for mode, state in arms.items()}
        baseline = record["cases"][label]["regions"]
        for zone, value in rows[label]["ordinary"]["zones"].items():
            if value != baseline[zone]["ordinary"]:
                raise AssertionError("Rebasing must keep the full ordinary comparison as a control.")
        photos[label] = {"target": source, "ordinary": on, **candidates, "expected": expected}
    return rows, photos


def run(base, output, reverse):
    from probe_target_mirror_chroma import panel

    started = monotonic()
    controls()
    output.mkdir()
    authors, boards = author_screen(base, output, reverse)
    s24, photos = s24_screen(base, output, reverse)
    panel(output / "author-comparison.png", dict(sorted(boards.items())))
    panel(output / "s24-comparison.png", dict(sorted(photos.items())))
    author_count = {mode: sum(row[mode]["joint_pass"] for row in authors.values()) for mode in ("13", *NEW_MODES, "paired")}
    s24_results = {mode: [value["passed"] for case in s24.values() for value in case[mode]["zones"].values()
                          if value["passed"] is not None] for mode in ("ordinary", *NEW_MODES, "paired")}
    if {len(flags) for flags in s24_results.values()} != {11}:
        raise AssertionError("The S24 valid style regions changed.")
    s24_count = {mode: sum(flags) for mode, flags in s24_results.items()}
    eligible = [mode for mode in NEW_MODES if author_count[mode] >= 3 and s24_count[mode] >= 9 and
                all(case[mode]["newly_clipped"] <= .01 for case in s24.values())]
    evidence = {"authors": authors, "s24": s24, "authors_passed": author_count, "s24_passed": s24_count,
                "eligible": eligible, "clip_limit": .01,
                "hashes": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.glob("*.png"))}}
    (output / "evidence.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                          encoding="utf-8")
    elapsed = monotonic() - started
    print(author_count, s24_count, f"completed in {elapsed:.2f}s", flush=True)
    if elapsed > 120:
        raise TimeoutError("The fixed run exceeded the 120 second budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("base", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
