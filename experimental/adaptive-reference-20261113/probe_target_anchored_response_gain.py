"""Test the best target-anchored gains along saved two-workbench edit directions."""

from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np

from probe_grade_drift_removal import FILM_REGIONS, REGIONS, areas_and_weight, evaluate, film_areas, frozen_json
from probe_matched_wall_warmth_workbench import target_areas
from probe_partial_semantic_color import BASELINE, BASELINE_EXPORTS
from probe_playraw_flash_room_workbench import added_endpoints
from probe_target_mirror_chroma import save
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, checked_json, checked_rgb, digest, input_cases, json_to, read_export, read_manifest, score_cases,
)

BASELINES = ("13", "stable")
CANDIDATES = ("gain-13", "gain-stable", "select")
BUDGET_SECONDS = 240
CHUNK_PIXELS = 100_000


def optimum(slopes, desired, initial=None):
    """Find the nonnegative L1-optimal scalar for all channels in a row."""
    masses = np.abs(slopes)
    breaks = np.divide(desired, slopes, out=np.zeros_like(slopes, dtype=np.float64), where=slopes != 0)
    order = np.argsort(breaks, axis=-1, kind="stable")
    sorted_mass = np.take_along_axis(masses, order, axis=-1)
    half = masses.sum(axis=-1, keepdims=True) / 2
    rank = (sorted_mass.cumsum(axis=-1) < half).sum(axis=-1, keepdims=True)
    choice = np.take_along_axis(order, rank, axis=-1)
    median = np.take_along_axis(breaks, choice, axis=-1)
    gain = np.maximum(median, 0)
    if initial is not None:
        limit = np.where(slopes > 0, 255 - initial, initial)
        cap = np.divide(limit, masses, out=np.full_like(breaks, np.inf), where=masses != 0).min(axis=-1, keepdims=True)
        gain = np.minimum(gain, cap)
    return gain


def lamps(tag):
    if tag.startswith("wall/"):
        return (("base", "edited"), ("captured", "captured_edited"))
    return (("cold-off", "cold-on"), ("warm-off", "warm-on"))


def spatial_scope(tag, original, manifest, skin, film):
    suite, key = tag.split("/")
    if suite == "wall":
        areas = target_areas(original, manifest["families"][key]["target"], False)
        return areas, ~areas["outside"]
    if suite == "skin":
        subject = key.split("-from-")[0]
        areas, alpha = areas_and_weight(skin[subject], skin["screen"])
        return areas, alpha > 0
    subject = key.split("-from-")[0]
    areas = film_areas(film[subject]["cold"], film["screen"], original.shape[:2])
    return areas, np.ones(original.shape[:2], dtype=bool)


def fit_case(original, wanted, exported, tag, support):
    flat = original.reshape(-1, 3).astype(np.int16)
    target = wanted.reshape(-1, 3).astype(np.int16)
    desired = target - flat
    open_states = [opened for _, opened in lamps(tag)]
    deltas = {arm: np.stack([np.subtract(frames[opened], frames[closed], dtype=np.int16).reshape(-1, 3)
                              for closed, opened in lamps(tag)], axis=1)
              for arm, frames in exported.items()}
    results = {arm: np.empty((len(flat), 2, 3), dtype=np.uint8) for arm in CANDIDATES}
    lower = np.empty((len(flat), 3), dtype=np.float64)
    choice = np.empty(len(flat), dtype=np.bool_)
    coefficients = np.empty(len(flat), dtype=np.float32)
    permitted = support.ravel()
    for start in range(0, len(flat), CHUNK_PIXELS):
        segment = slice(start, start + CHUNK_PIXELS)
        base = np.tile(flat[segment], (1, 2))
        goal = np.tile(desired[segment], (1, 2))
        errors, unbound, gains = [], [], []
        for direction in BASELINES:
            name = f"gain-{direction}"
            values = deltas[direction][segment]
            slopes = values.reshape(-1, 6)
            gain = optimum(slopes, goal, base)
            gain[~permitted[segment]] = 0
            shifted = slopes * gain
            pixel = shifted + base
            if pixel.min() < -1e-9 or pixel.max() > 255 + 1e-9:
                raise ValueError("A gain exceeded the shared gamut constraint")
            results[name][segment] = np.rint(pixel).reshape(-1, 2, 3).astype(np.uint8)
            errors.append(np.abs(shifted - goal).mean(axis=-1))
            two_lamps = values.reshape(-1, 3)
            goal_separate = goal.reshape(-1, 3)
            best_separate = optimum(two_lamps, goal_separate)
            unbound.append(np.abs(two_lamps * best_separate - goal_separate).mean(axis=-1).reshape(-1, 2))
            gains.append(gain[:, 0])
        prefer_stable = errors[1] < errors[0]
        choice[segment] = prefer_stable
        coefficients[segment] = np.where(prefer_stable, gains[1], gains[0])
        results["select"][segment] = np.where(prefer_stable[:, None, None],
                                              results["gain-stable"][segment], results["gain-13"][segment])
        lower[segment, 0] = np.minimum(*errors)
        lower[segment, 1:] = np.minimum(*unbound)
    arms = {name: {role: original for role in exported["13"]} for name in CANDIDATES}
    for name, frames in results.items():
        for index, role in enumerate(open_states):
            arms[name][role] = frames[:, index].reshape(original.shape).copy()
    return arms, lower.reshape((*original.shape[:2], 3)), choice.reshape(support.shape), coefficients.reshape(support.shape)


def evaluate_bounds(areas, lower):
    summary = {}
    for name, mask in areas.items():
        constrained, relaxed_a, relaxed_b = lower[mask].mean(axis=0).tolist()
        summary[name] = dict(shared_min_mean=constrained, independent_min_mae=[relaxed_a, relaxed_b],
                             shared_excludes=constrained > 3.5, independent_excludes=[relaxed_a > 3.5, relaxed_b > 3.5])
    return summary


def check_optimum():
    rng = np.random.default_rng(101)
    slope = rng.integers(-14, 15, (180, 6))
    goal = rng.integers(-31, 32, slope.shape)
    original = rng.integers(0, 256, slope.shape)
    slope[0] = 0
    for scale, row, target, base in zip(optimum(slope, goal, original)[:, 0], slope, goal, original, strict=True):
        ceiling = min(((255 - start if value > 0 else start) / abs(value)
                       for start, value in zip(base, row, strict=True) if value), default=0.)
        grid = [0., ceiling] + [float(np.clip(v / d, 0, ceiling))
                               for v, d in zip(target, row, strict=True) if d]
        best = min(np.sum(np.abs(point * row - target)) for point in grid)
        if not np.isclose(np.sum(np.abs(scale * row - target)), best, atol=1e-10):
            raise ValueError("Weighted-median fit disagreed with explicit kink enumeration")


def run(base, out):
    began = monotonic()
    check_optimum()
    directories = {suite: (base / folder, checked_json(base / folder / "results.json", identity))
                   for suite, (folder, identity) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, directories, manifest)
    parent = base / BASELINE
    archived = checked_json(parent / "exports.json", BASELINE_EXPORTS)
    code = Path(__file__).resolve()
    skin = frozen_json(code.with_name("gros-local-editor-cross-regions.json"), REGIONS)
    film = checked_json(code.with_name("gros-portrait-light-regions.json"), FILM_REGIONS)

    out.mkdir()
    names = (*BASELINES, *CANDIDATES)
    receipts = {name: dict(targets={}, identities={}, outputs={}) for name in names}
    for name in names:
        (out / name).mkdir()
    fits = {}
    for tag, case in cases.items():
        picture = case.target
        original = checked_rgb(picture.path, picture.sha256)
        exports = {}
        for name in BASELINES:
            baseline = archived[name]
            if baseline["targets"][tag] != picture.sha256:
                raise ValueError("The baseline target changed")
            exports[name] = {}
            for role, member in case.references.items():
                row = baseline["outputs"][tag][role]
                if row["reference"] != member.sha256:
                    raise ValueError("The baseline reference changed")
                source = parent / name / "cases" / tag / f"{role}.png"
                exports[name][role] = read_export(source, row["output"], original.shape)

        if tag.startswith("neg/"):
            fit = {name: {role: original for role in case.references} for name in CANDIDATES}
            fits[tag] = {"identity_offline_control": True}
        else:
            _, wanted = evaluate(tag, base, original, {}, manifest, directories)
            areas, support = spatial_scope(tag, original, manifest, skin, film)
            fit, relaxed, choices, scales = fit_case(original, wanted, exports, tag, support)
            opened = [on for _, on in lamps(tag)]
            fits[tag] = dict(
                allowed_area=float(support.mean()),
                wanted_outside_support_mae=float(np.abs(np.subtract(original[~support], wanted[~support],
                                                                     dtype=np.int16)).mean()) if not support.all() else None,
                chooser_stable_nonzero_fraction=float((choices & (scales > 0)).mean()),
                gain_nonzero_fraction=float((scales > 0).mean()),
                gain_p95_nonzero=float(np.quantile(scales[scales > 0], .95)) if (scales > 0).any() else None,
                endpoints={name: {role: added_endpoints(original, fit[name][role]) for role in opened} for name in CANDIDATES},
                bounds=evaluate_bounds(areas, relaxed),
            )

        for name, receipt in receipts.items():
            root = out / name
            receipt["targets"][tag] = picture.sha256
            filename = f"identity-{picture.sha256}.png"
            if picture.sha256 not in receipt["identities"]:
                baseline_name = name if name in BASELINES else "13"
                source = parent / baseline_name / filename
                known = archived[baseline_name]["identities"][picture.sha256]
                if not np.array_equal(read_export(source, known, original.shape), original):
                    raise ValueError("The baseline no-op identity changed")
                copyfile(source, root / filename)
                receipt["identities"][picture.sha256] = known
            folder = root / "cases" / tag
            folder.mkdir(parents=True)
            output_records = receipt["outputs"][tag] = {}
            for role, member in case.references.items():
                filename = f"{role}.png"
                if name in BASELINES:
                    src = parent / name / "cases" / tag / filename
                    copyfile(src, folder / filename)
                    identity = archived[name]["outputs"][tag][role]["output"]
                elif not tag.startswith("neg/") and any(role == on for _, on in lamps(tag)):
                    identity = save(folder / filename, fit[name][role])
                else:
                    copyfile(root / f"identity-{picture.sha256}.png", folder / filename)
                    identity = receipt["identities"][picture.sha256]
                output_records[role] = dict(reference=member.sha256, output=identity, shape=list(original.shape))
        print(tag, flush=True)
    json_to(out / "exports.json", receipts)
    measurements, changes = score_cases(base, out, cases, directories, manifest, receipts)
    counts = {name: {suite: sum(row["passes"][name] for tag, row in measurements.items() if tag.startswith(suite+"/"))
                     for suite in CASE_COUNTS} for name in names}
    if monotonic() - began > BUDGET_SECONDS:
        raise TimeoutError("Exceeded four-minute machine budget")
    json_to(out / "results.json", dict(
        anchor=BASELINE_EXPORTS, protocol=digest(code.with_name("target-anchored-response-gain-protocol.md")),
        script=digest(code), receipt=digest(out / "exports.json"), complete=counts, fits=fits,
        cases=measurements, changes=changes,
    ))
    print(counts, flush=True)
    print(f"Elapsed {monotonic() - began:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
