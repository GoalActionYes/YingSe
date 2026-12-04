"""Find the best simultaneous nonnegative mixture of frozen two-workbench edit changes."""

from argparse import ArgumentParser
from functools import lru_cache
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np
from scipy.optimize import linprog
import torch

from probe_grade_drift_removal import FILM_REGIONS, REGIONS, evaluate, frozen_json
from probe_target_anchored_response_gain import BASELINES, lamps, optimum, spatial_scope
from probe_target_mirror_chroma import save
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, checked_json, checked_rgb, digest, input_cases, read_export, read_manifest, score_cases,
)


PROTOCOL = Path(__file__).with_name("two-direction-replay-protocol.md")
SIGNED_PROTOCOL = PROTOCOL.with_name("signed-direction-replay-protocol.md")
NONNEGATIVE_RESULT = "515413ab6c6de50e00ccbc4803d74df355c8fcc3271b47b369bedadb4e0887c9"
PARENT = "target-anchored-response-gain-a"
PARENT_RESULT = "0db6abe7dc642b937dab4ab81e61db3ddca8aeee218709ff29b01f08bded73ce"
PARENT_EXPORTS = "f9198949f2bdada9b3d3b509048a04274f5835ccb9adef78ff61b3ec5de544da"
ARMS = (*BASELINES, "select", "mixture")
CHUNK = 8192
TOLERANCE = 1e-8
MACHINE_SECONDS = 300


def write_report(path, payload):
    path.write_bytes((json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))


@lru_cache(maxsize=4)
def intersection_indices(count, device):
    return torch.triu_indices(count, count, offset=1, device=device).unbind()


def fit_vertices(slopes, desired, initial=None, *, signed=False):
    """Minimize L1 over two gains, optionally constrained by both lamp gamuts."""
    count, width, _ = slopes.shape
    axes = torch.eye(2, dtype=slopes.dtype, device=slopes.device).expand(count, -1, -1)
    zero = torch.zeros_like(desired[:, :2])
    if initial is None:
        lines = torch.cat((axes, slopes), dim=1)
        bounds = torch.cat((zero, desired), dim=1)
    else:
        lines = torch.cat((axes, slopes, slopes, slopes), dim=1)
        bounds = torch.cat((zero, desired, -initial, 255 - initial), dim=1)
    first, second = intersection_indices(lines.shape[1], slopes.device)
    u, v = lines[:, first], lines[:, second]
    a, b = bounds[:, first], bounds[:, second]
    determinant = u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    crossing = determinant != 0
    divisor = torch.where(crossing, determinant, 1.)
    first_gain = (a * v[..., 1] - u[..., 1] * b) / divisor
    second_gain = (u[..., 0] * b - a * v[..., 0]) / divisor
    gains = torch.stack((first_gain, second_gain), dim=-1)
    valid = crossing if signed else crossing & (gains >= 0).all(dim=-1)
    changes = torch.bmm(gains, slopes.transpose(1, 2))
    if initial is not None:
        values = changes + initial[:, None]
        valid &= ((values >= -TOLERANCE) & (values <= 255 + TOLERANCE)).all(dim=-1)
    distances = (changes - desired[:, None]).abs().sum(dim=-1)
    errors = torch.where(valid, distances, torch.inf)
    best = errors.argmin(dim=1)
    sample = torch.arange(count, device=slopes.device)
    return gains[sample, best], changes[sample, best], errors[sample, best] / width


def independent_check(device, *, signed=False):
    rng = np.random.default_rng(20261204)
    rows = 36
    data = []
    for width in (3, 6):
        slopes = rng.integers(-40, 41, size=(rows, width, 2)).astype(np.float64)
        slopes[0] = 0
        slopes[1, :, 1] = 2 * slopes[1, :, 0]
        slopes[2, :, 1] = -slopes[2, :, 0]
        slopes[3, :, 1] = 0
        start = rng.integers(0, 256, size=(rows, width)).astype(np.float64)
        start[4:8, 0] = 255
        start[8:12, 0] = 0
        goal = rng.integers(0, 256, size=start.shape) - start
        tensors = [torch.as_tensor(array, device=device) for array in (slopes, goal, start)]
        for constrained in (False, True):
            gains, values, losses = fit_vertices(*tensors[:2], tensors[2] if constrained else None, signed=signed)
            errors = losses.cpu().numpy()
            if not torch.isfinite(losses).all() or (not signed and (gains < 0).any()):
                raise ValueError("Solver returned an invalid optimum")
            if constrained and (((values + tensors[2]) < -TOLERANCE) |
                                ((values + tensors[2]) > 255 + TOLERANCE)).any():
                raise ValueError("Solver gamut control failed")
            identity = np.eye(width)
            objective = np.r_[0., 0., np.ones(width)] / width
            for i, (slope, wanted, original) in enumerate(zip(slopes, goal, start, strict=True)):
                constraints = [np.c_[slope, -identity], np.c_[-slope, -identity]]
                caps = [wanted, -wanted]
                if constrained:
                    constraints += [np.c_[slope, np.zeros_like(identity)],
                                    np.c_[-slope, np.zeros_like(identity)]]
                    caps += [255 - original, original]
                limits = ([(None, None)] * 2 + [(0, None)] * width) if signed else (0, None)
                ref = linprog(objective, A_ub=np.concatenate(constraints), b_ub=np.concatenate(caps),
                              bounds=limits, method="highs")
                if not ref.success or not np.isclose(errors[i], ref.fun, rtol=0, atol=TOLERANCE):
                    raise ValueError(f"Independent linear program mismatch at width {width}, row {i}")
                data.append(abs(errors[i] - ref.fun))
    return {"linear_programs": len(data), "max_absolute_difference": float(max(data))}


def replay(original, expected, frames, support, tag, device, *, signed=False):
    base = original.reshape(-1, 3)
    desired = expected.reshape(-1, 3).astype(np.int16) - base
    direction = np.stack([
        np.stack([np.subtract(frames[mode][on], frames[mode][off], dtype=np.int16).reshape(-1, 3)
                  for off, on in lamps(tag)], axis=1) for mode in BASELINES
    ], axis=-1)
    area = support.ravel()
    lower = np.empty((len(base), 3), dtype=np.float64)
    output = np.empty((len(base), 2, 3), dtype=np.uint8)
    shared_wins = 0
    count_both = 0
    negative_count = 0
    max_abs_gain = 0.
    gain_tolerance = 1e-8
    for start in range(0, len(base), CHUNK):
        portion = slice(start, start + CHUNK)
        original_batch = base[portion]
        initial = np.tile(original_batch, (1, 2))
        target = np.tile(desired[portion], (1, 2))
        directions = direction[portion].reshape(-1, 6, 2)
        t_slopes, t_goal, t_base = (torch.as_tensor(x, dtype=torch.float64, device=device)
                                   for x in (directions, target, initial))
        gains, changes, shared = fit_vertices(t_slopes, t_goal, t_base, signed=signed)
        shared, gains, changes = (x.cpu().numpy() for x in (shared, gains, changes))
        outside = ~area[portion]
        changes[outside] = 0
        gains[outside] = 0
        shared[outside] = np.abs(target[outside]).mean(axis=-1)
        pixel = initial + changes
        if pixel.min() < -TOLERANCE or pixel.max() > 255 + TOLERANCE:
            raise ValueError("Mixed output exceeded RGB gamut")
        output[portion] = np.rint(pixel).reshape(-1, 2, 3).astype(np.uint8)
        lower[portion, 0] = shared
        _, _, relaxed = fit_vertices(t_slopes.reshape(-1, 3, 2), t_goal.reshape(-1, 3), signed=signed)
        lower[portion, 1:] = relaxed.cpu().numpy().reshape(-1, 2)
        old_losses = []
        for arm in range(2):
            slopes = directions[..., arm]
            best = optimum(slopes, target, initial)
            best[outside] = 0
            old_losses.append(np.abs(best * slopes - target).mean(axis=-1))
        previous = np.minimum(*old_losses)
        if np.any(shared > previous + TOLERANCE):
            raise ValueError("Mixed optimum is worse than a single feasible direction")
        shared_wins += np.count_nonzero(shared < previous - gain_tolerance)
        count_both += np.count_nonzero((gains > gain_tolerance).all(axis=1))
        if signed:
            negative_count += np.count_nonzero((gains < -gain_tolerance).any(axis=1))
            max_abs_gain = max(max_abs_gain, float(np.abs(gains).max()))
    new_frames = {role: original for role in frames["13"]}
    for light, (_, on) in enumerate(lamps(tag)):
        new_frames[on] = output[:, light].reshape(original.shape).copy()
    stats = {"both_gains_pixels": int(count_both), "lower_than_single_pixels": int(shared_wins),
             "support_pixels": int(area.sum()), "total_pixels": len(area)}
    if signed:
        stats.update(negative_gain_pixels=int(negative_count), max_abs_gain=max_abs_gain)
    return new_frames, lower.reshape((*original.shape[:2], 3)), stats


def summarize(areas, lower):
    bounds = {}
    for zone, mask in areas.items():
        shared, first, second = lower[mask].mean(axis=0).tolist()
        bounds[zone] = {"shared_min_mae": shared, "per_lamp_min_mae": [first, second],
                        "shared_excludes": shared > 3.5, "per_lamp_excludes": [first > 3.5, second > 3.5]}
    return bounds


def load_frames(parent, archived, tag, case, original):
    exports = {}
    for name in (*BASELINES, "select"):
        baseline = archived[name]
        if baseline["targets"][tag] != case.target.sha256:
            raise ValueError(f"Changed original in {name}/{tag}")
        exports[name] = {}
        for role, reference in case.references.items():
            record = baseline["outputs"][tag][role]
            if record["reference"] != reference.sha256:
                raise ValueError(f"Changed reference in {name}/{tag}/{role}")
            source = parent / name / "cases" / tag / f"{role}.png"
            exports[name][role] = read_export(source, record["output"], original.shape)
    return exports


def store_case(out, parent, archived, receipts, tag, case, original, mixture):
    for name, receipt in receipts.items():
        origin_name = name if name != "mixture" else "13"
        origin = archived[origin_name]
        photo_id = case.target.sha256
        root = out / name
        receipt["targets"][tag] = photo_id
        if photo_id not in receipt["identities"]:
            identity = origin["identities"][photo_id]
            filename = f"identity-{photo_id}.png"
            src = parent / origin_name / filename
            np.testing.assert_array_equal(read_export(src, identity, original.shape), original)
            copyfile(src, root / filename)
            receipt["identities"][photo_id] = identity
        folder = root / "cases" / tag
        folder.mkdir(parents=True)
        files = receipt["outputs"][tag] = {}
        for role, reference in case.references.items():
            filename = f"{role}.png"
            if name == "mixture":
                identity = save(folder / filename, mixture[role])
            else:
                copyfile(parent / name / "cases" / tag / filename, folder / filename)
                identity = origin["outputs"][tag][role]["output"]
            files[role] = {"shape": list(original.shape), "output": identity, "reference": reference.sha256}


def run(base, out, device, reverse, signed):
    start = monotonic()
    torch.set_num_threads(2)
    controls = independent_check(device, signed=signed)
    nonnegative = checked_json(base / "two-direction-replay-final-a/results.json", NONNEGATIVE_RESULT) if signed else None
    archives = {key: (base / folder, checked_json(base / folder / "results.json", tag))
                for key, (folder, tag) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    parent = base / PARENT
    earlier = checked_json(parent / "results.json", PARENT_RESULT)
    archived = checked_json(parent / "exports.json", PARENT_EXPORTS)
    if earlier["receipt"] != PARENT_EXPORTS:
        raise ValueError("Archived baseline receipt changed")
    experiments = Path(__file__).parent
    skin = frozen_json(experiments / "gros-local-editor-cross-regions.json", REGIONS)
    film = checked_json(experiments / "gros-portrait-light-regions.json", FILM_REGIONS)
    out.mkdir()
    for name in ARMS:
        (out / name).mkdir()
    receipts = {name: {"targets": {}, "identities": {}, "outputs": {}} for name in ARMS}
    fits = {}
    for tag, case in sorted(cases.items(), reverse=reverse):
        original = checked_rgb(case.target.path, case.target.sha256)
        frames = load_frames(parent, archived, tag, case, original)
        if tag.startswith("neg/"):
            mixture = {role: original for role in case.references}
            fits[tag] = {"known_identity_control": True}
        else:
            _, expected = evaluate(tag, base, original, {}, manifest, archives)
            areas, support = spatial_scope(tag, original, manifest, skin, film)
            mixture, lower, stats = replay(original, expected, frames, support, tag, device, signed=signed)
            bounds = summarize(areas, lower)
            if nonnegative is not None:
                for zone, values in bounds.items():
                    old = nonnegative["fits"][tag]["bounds"][zone]
                    if (values["shared_min_mae"] > old["shared_min_mae"] + TOLERANCE or
                        any(new > prior + TOLERANCE for new, prior in
                            zip(values["per_lamp_min_mae"], old["per_lamp_min_mae"], strict=True))):
                        raise ValueError(f"Signed span worsened the continuous optimum at {tag}/{zone}")
            fits[tag] = {"bounds": bounds, **stats}
        store_case(out, parent, archived, receipts, tag, case, original, mixture)
        print(tag, f"{monotonic() - start:.2f}s", flush=True)
    write_report(out / "exports.json", receipts)
    measurements, changes = score_cases(base, out, cases, archives, manifest, receipts)
    counts = {name: {suite: sum(row["passes"][name] for tag, row in measurements.items()
                               if tag.startswith(suite + "/")) for suite in CASE_COUNTS} for name in ARMS}
    if monotonic() - start > MACHINE_SECONDS:
        raise TimeoutError("Exceeded five-minute machine budget")
    comparator = {"nonnegative_comparator": NONNEGATIVE_RESULT} if signed else {}
    write_report(out / "results.json", {"protocol": digest(SIGNED_PROTOCOL if signed else PROTOCOL),
                                       "driver": digest(Path(__file__)), **comparator,
                                       "parent": PARENT_RESULT, "receipt": digest(out / "exports.json"),
                                       "solver_check": controls, "complete": counts,
                                       "fits": fits, "cases": measurements, "changes": changes})
    print(counts, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--signed", action="store_true")
    run(**vars(parser.parse_args()))
