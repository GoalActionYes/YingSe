"""Test whether relative band amplitudes reveal a fixed local contrast edit."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageOps

from probe_author_contrast_resolution import CASES, PHASES
from probe_canon_authored_cross_scene import reference_pairs
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import regions_for
from probe_equalizer_reference_identifiability import load_archive
from probe_luma_chroma_decouple import LUMA, linear
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


RAW = ("author-contrast-equalizer-20261205-c", "14ac52acaaf4823f40375bb977cf0c7da451b8c54783deb271a9159b478f3007")
REPLAY = ("author-contrast-jpeg-curve-20261206-e", "35f195b2e08b940af899664a7ab7f1268789e14fde69437038413355f89f9519")
RENDER_HASHES = {
    "copyroom-0": ("f5c8761a0c00f5610b88672715716709a0c0a2520f09dba881dfe17d6ca79e32",
                   "3427af3f6c3581e99a87a4dfee21aa0216b66d0e3e7c36ba26a24b9098715d99"),
    "living-0": ("e5efe07758646006a700ff5278217ca9991a5de5825fda4082fbe942bc067aba",
                 "828a1435d97f405e5aee5855e086dae5276737447a6253d9cf7053ea966d1b16"),
    "home": ("6627d9267456f973b784343bc2eb80163d58443f6b4e3d6baa359851de28b258",
             "0291a2cab8dab3bb270defbd8f3a80e33d88df39bf564f8f8215f872a72fca9f"),
}
MODES = ("amplitudes", "relative")
SIGMAS = (1, 2, 4, 8, 16)
SWITCHES = {"copyroom-0": ("living-0", "living-4"), "living-0": ("copyroom-0", "copyroom-4")}


def thumb(image, size=512):
    return np.array(ImageOps.contain(Image.fromarray(image), (size, size), Image.Resampling.LANCZOS))


def jpeg(image):
    buffer = BytesIO()
    Image.fromarray(image).save(buffer, format="JPEG", quality=95, subsampling=0)
    buffer.seek(0)
    with Image.open(buffer) as file:
        return np.array(file.convert("RGB"))


def profile(image):
    y = (linear(thumb(image)) @ LUMA).astype(np.float32)
    lower, upper = np.quantile(y, [.10, .90])
    valid = (y >= lower) & (y <= upper)
    logs = np.log(np.maximum(y, 1e-5))
    smoothed = [cv2.GaussianBlur(logs, (0, 0), sigma, borderType=cv2.BORDER_REFLECT_101) for sigma in SIGMAS]
    return np.array([np.log(max(float(np.quantile(np.abs(a[valid] - b[valid]), .75)), 1e-5))
                     for a, b in zip(smoothed[:-1], smoothed[1:], strict=True)])


def project(original, proposed, reference, normalize):
    effect, observed = proposed - original, reference - original
    if normalize:
        effect -= effect.mean()
        observed -= observed.mean()
    magnitude = float(np.linalg.norm(effect))
    if magnitude < .06:
        return {"apply": False, "effect_norm": magnitude, "amplitude": None, "relative_residual": None}
    amplitude = float(observed @ effect / (effect @ effect))
    residual = float(np.linalg.norm(observed - amplitude * effect) / magnitude)
    return {"apply": .75 <= amplitude <= 1.25 and residual <= .65,
            "effect_norm": magnitude, "amplitude": amplitude, "relative_residual": residual,
            "effect": effect.tolist(), "observed": observed.tolist()}


def choose(reference, target, candidate_profiles, preferred):
    if np.array_equal(target, reference):
        return {mode: {"apply": False, "identity": True} for mode in MODES}
    values = profile(reference)
    return {mode: project(*candidate_profiles, values, mode == "relative") for mode in preferred}


def sources(base):
    folder = base / RAW[0]
    native = checked_json(folder / "results.json", RAW[1])["targets"]
    result = {}
    for name in CASES:
        record = native[name]["native"]["raw"]["render"]
        result[name] = {phase: checked_rgb(folder / name / "raw" / f"{phase}.png", record[phase]["pixels_sha256"])
                        for phase in PHASES}
    return result


def replay_sources(base):
    folder = base / REPLAY[0]
    verified = checked_json(folder / "results.json", REPLAY[1])["cases"]
    cases = {}
    for name in CASES:
        receipt = verified[name]["default"]
        path = folder / name / "default"
        target = checked_rgb(path / "input.jpg", receipt["paths"]["input"]["sha256"])
        native = {phase: checked_rgb(path / "matched" / phase / "native.png", identity)
                  for phase, identity in zip(PHASES, RENDER_HASHES[name], strict=True)}
        width, height = native["off"].shape[:2][::-1]
        decoded = np.array(Image.fromarray(target).resize((width, height), Image.Resampling.LANCZOS))
        frames = {phase: finish_spatial(decoded, image, STRENGTH) for phase, image in native.items()}
        cases[name] = (target, tuple(profile(native[phase]) for phase in PHASES), frames)
    return cases


def candidates(base, native):
    comparisons = {}
    for target in CASES:
        for donor in CASES:
            if donor != target:
                comparisons[f"{target}-from-{donor}"] = (target, "edit", native[donor])
    states, _ = load_archive(base)
    for target, (first, second) in SWITCHES.items():
        comparisons[f"{target}-light"] = (target, "light", {"off": states[first]["off"], "on": states[second]["off"]})
    for i, (name, reference) in enumerate(reference_pairs(base)):
        comparisons[f"{name}-other-author"] = (
            CASES[i % len(CASES)], "other", {"off": reference["unchanged"], "on": reference["authored"]})
    return comparisons


def render(out, groups, renders, reverse):
    report = {}
    for name in sorted(groups, reverse=reverse):
        target_name, kind, references = groups[name]
        target, template, frames = renders[target_name]
        scores, outputs = {}, {}
        for phase in PHASES:
            source = jpeg(references[phase])
            scores[phase] = choose(source, target, template, MODES)
            outputs[phase] = {}
            for mode, record in scores[phase].items():
                state = "on" if record["apply"] else "off"
                outputs[phase][mode] = save(out / f"{name}-{phase}-{mode}.png", frames[state])
        duplicate = choose(target, target, template, MODES)
        if not all(item.get("identity") and not item["apply"] for item in duplicate.values()):
            raise ValueError("Same input must stay outside the edit selector")
        report[name] = {"target": target_name, "kind": kind, "scores": scores, "png": outputs}
    return report


def evaluate(out, guesses, natives, replays):
    rows, boards = {}, {}
    for label, record in sorted(guesses.items()):
        target = record["target"]
        original = natives[target]["off"]
        is_style = record["kind"] == "edit"
        expected = finish_spatial(original, natives[target]["on"], STRENGTH) if is_style else original
        masks = regions_for(target, original, expected)
        rows[label] = {}
        for mode in MODES:
            frames = {p: checked_rgb(out / f"{label}-{p}-{mode}.png", record["png"][p][mode]) for p in PHASES}
            values = output_metrics(original, expected, frames, masks)
            rows[label][mode] = {"full": bool(values["joint"] and values["results"]["off"]["whole"]["mae"] <= .5),
                                 "scores": values}
            boards.setdefault(label, {"target": original, "expected": expected})[mode] = frames["on"]
        if is_style:
            known = output_metrics(original, expected, replays[target][2], masks)
            rows[label]["known_edit"] = bool(known["joint"] and known["results"]["off"]["whole"]["mae"] <= .5)
            boards[label]["known edit"] = replays[target][2]["on"]
    return rows, panel(out / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    cv2.setNumThreads(1)
    out.mkdir()
    # Freeze references independently of target scoring data.
    native = sources(base)
    replays = replay_sources(base)
    groups = candidates(base, native)
    predictions = render(out, groups, replays, reverse)
    json_to(out / "predictions.json", predictions)
    rows, board = evaluate(out, predictions, native, replays)
    json_to(out / "evidence.json", {"cases": rows, "board_sha256": board, "archives": [RAW, REPLAY],
                                   "jpeg_replay_native_sha256": RENDER_HASHES})
    print(f"Completed the fixed comparison in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
