"""Compare reference density drift with density-ratio drift on ordinary image pairs."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.ndimage import gaussian_filter

from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_leniwiec_single_mapper import score as film_scores
from probe_log_affine_colour_replay import CONTROL, FILMIC_SHA, film_cases
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("colour-density-ratio-protocol.md")
BINS = 64
SIGMA = 4.
FLOOR = 1e-8
MAX_SHIFT = 8.
GRID = np.stack(np.meshgrid(*([np.arange(BINS, dtype=float)] * 3), indexing="ij"), axis=-1)
METHODS = ("reference_density", "density_ratio")
STATES = ("unchanged", "authored")
BUDGET = 135


def log_density(rgb):
    coordinates = np.rint(rgb.reshape(-1, 3).astype(float) * ((BINS - 1) / 255)).astype(np.intp)
    packed = (coordinates[:, 0] * BINS + coordinates[:, 1]) * BINS + coordinates[:, 2]
    hist = np.bincount(packed, minlength=BINS**3).reshape((BINS,) * 3).astype(float)
    smoothed = gaussian_filter(hist / len(packed), sigma=SIGMA, mode="reflect")
    return np.log(smoothed + FLOOR)


def make_mapping(score):
    delta = SIGMA**2 * np.stack(np.gradient(score), axis=-1)
    norm = np.linalg.norm(delta, axis=-1, keepdims=True)
    step = np.minimum(1., np.divide(MAX_SHIFT, norm, out=np.ones_like(norm), where=norm != 0))
    delta *= step
    room = np.where(delta > 0, BINS - 1 - GRID, -GRID)
    bounds = np.divide(room, delta, out=np.full_like(delta, np.inf), where=delta != 0)
    travel = np.minimum(1., bounds.min(axis=-1, keepdims=True))
    table = (GRID + travel * delta) / (BINS - 1)
    if np.any(table < -1e-12) or np.any(table > 1 + 1e-12):
        raise ValueError("The table left the declared RGB space")
    layer = np.clip(table, 0, 1).astype(np.float32)
    return Mapping(np.stack((layer, layer)), {})


def render(target, score):
    mapped = apply_mapping(target, make_mapping(score), 1.)
    return finish_spatial(target, mapped, STRENGTH)


def controls():
    rng = np.random.default_rng(1205)
    before = np.clip(np.rint(rng.normal(123, 10, size=(96, 96, 3))), 40, 205).astype(np.uint8)
    after = (before.astype(np.int16) + (12, 0, -12)).astype(np.uint8)
    background = log_density(before)
    neutral = render(before, background - background)
    np.testing.assert_array_equal(neutral, before)
    shifted = render(before, log_density(after) - background)
    difference = np.median((shifted.astype(np.int16) - before).reshape(-1, 3), axis=0)
    if difference[0] < 3 or difference[2] > -3 or abs(difference[1]) > 1:
        raise ValueError("Known color displacement failed")
    return {"null_identity": True, "known_reference_shift": [12, 0, -12], "target_median_shift": difference.tolist()}


def sources(base):
    refs = dict(reference_pairs(base))
    yield from ((name, original, edited, refs[name], baseline, masks)
                for name, original, edited, baseline, masks, _ in cohort(base))

    folder = base / CONTROL
    record = checked_json(folder / "results.json", FILMIC_SHA)
    if record["checkpoint"] != CHECKPOINT or record["strength"] != STRENGTH:
        raise ValueError("The base workbench version changed")
    for name, original, edited, references, masks, _ in film_cases(base):
        key = name.removeprefix("film-")
        states = (("unchanged", "off"), ("authored", "on"))
        baseline = {role: checked_rgb(folder / "13" / "cases" / key / f"{phase}.png",
                                      record["cases"][key]["outputs"]["13"][phase]) for role, phase in states}
        yield name, original, edited, references, baseline, masks


def predict(original, references, directory):
    stats = log_density(original)
    output = {}
    for state, reference in references.items():
        values = log_density(reference)
        output[state] = {}
        for mode, score in zip(METHODS, (values, values - stats), strict=True):
            frame = original if np.array_equal(original, reference) else render(original, score)
            output[state][mode] = save(directory / f"{state}-{mode}.png", frame)
    return output


def evaluate(case_name, original, expected, frames, masks):
    before, after = (frames[role] for role in STATES)
    if case_name.startswith("film-"):
        result = film_scores(original, expected, {"off": before, "on": after}, masks, True)
        return {"regions": result["metrics"], "both_states_pass": result["passed"]}
    readings = {
        "off": {label: measure(before, original, original, mask) for label, mask in masks.items()},
        "on": {label: measure(after, original, expected, mask) for label, mask in masks.items()},
        "difference": {label: measure(after, original, expected, mask, before=before) for label, mask in masks.items()},
    }
    return {"regions": readings, "both_states_pass": all(passed_image(readings[phase]) for phase in ("off", "on"))}


def run(base, out, reverse):
    started = monotonic()
    control = controls()
    cases = list(sources(base))
    if reverse:
        cases.reverse()
    out.mkdir()
    predictions = {}
    for name, original, _, refs, _, _ in cases:
        directory = out / name
        directory.mkdir()
        predictions[name] = predict(original, refs, directory)
        same = predict(original, {"identity": original}, directory)["identity"]
        for mode, identity in same.items():
            np.testing.assert_array_equal(checked_rgb(directory / f"identity-{mode}.png", identity), original)
        predictions[name]["identity"] = same
        if monotonic() - started > BUDGET:
            raise TimeoutError("The fixed comparison has reached its compute budget")
    json_to(out / "predictions.json", dict(sorted(predictions.items())))

    results, panels = {}, {}
    for name, original, edited, refs, baseline, masks in cases:
        expected = finish_spatial(original, edited, STRENGTH)
        frames = {mode: {role: checked_rgb(out / name / f"{role}-{mode}.png", predictions[name][role][mode])
                         for role in STATES} for mode in METHODS}
        frames["13"] = baseline
        frames["13_half"] = {role: finish_spatial(original, frame, .5) for role, frame in baseline.items()}
        results[name] = {mode: evaluate(name, original, expected, rendered, masks) for mode, rendered in frames.items()}
        for role in STATES:
            panels[f"{name} / {role}"] = {
                "reference": refs[role], "13": baseline[role], "reference density": frames[METHODS[0]][role],
                "density ratio": frames[METHODS[1]][role], "expected": expected if role == "authored" else original,
            }
        print(name, {mode: record["both_states_pass"] for mode, record in results[name].items()}, flush=True)
    json_to(out / "results.json", {
        "checks": control, "manifests": MANIFESTS, "filmic_sha256": FILMIC_SHA, "strength": STRENGTH,
        "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
        "prediction_sha256": digest(out / "predictions.json"),
        "cases": dict(sorted(results.items())), "board_sha256": panel(out / "compare.png", dict(sorted(panels.items()))),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
