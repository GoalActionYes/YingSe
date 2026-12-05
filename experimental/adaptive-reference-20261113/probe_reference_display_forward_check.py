"""Check whether display-consistent work colours improve a paired reference diagnostic."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from probe_display_reference_inverse import (
    NATIVE_RESULTS_SHA, REFERENCE_ROLES, RGB8_RESULTS_SHA, compare_targets,
    inverse_reference, make_atlas, packed_rgb, reference_errors,
)
from probe_native_balance_transfer import (
    ARCHIVE, ARCHIVE_SHA, CLI_SHAS, PROFILE_PATH, PROFILE_SHA, capture, fitted_field, read_pfm,
)
from probe_target_mirror_chroma import checked_json, digest


NATIVE = "native-balance-transfer-20261205-checked-b"
RGB8 = "display-reference-inverse-20261205-aligned-b"
RGB16 = "display-reference-depth-20261205-b"
RGB16_SHA = "beef4551d9ff861782cb9b617c0c5c72914fb837b6aa6ec3ec2566b37de8ef6e"
PROTOCOL = Path(__file__).with_name("reference-display-forward-check-protocol.md")
SAMPLE = slice(None, None, 8)
BUDGET = 480


def read_rgb(path, pixels_sha256, bits):
    if bits == 8:
        with Image.open(path) as image:
            rgb = np.asarray(image.convert("RGB"))
    else:
        decoded = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        if decoded is None or decoded.dtype != np.uint16 or decoded.shape[2] not in (3, 4):
            raise ValueError(f"Expected a colour RGB16 PNG: {path}")
        rgb = decoded[..., 2::-1]
    if sha256(rgb.tobytes()).hexdigest() != pixels_sha256:
        raise ValueError(f"Unexpected displayed reference: {path}")
    return rgb


def observed_display(chart, coordinates):
    vertices = coordinates.T
    return np.column_stack([map_coordinates(chart[..., ch], vertices, order=1, mode="nearest", prefilter=False)
                            for ch in range(3)])


def outside_bin(actual, observed):
    low = np.maximum(observed - .5, 0.)
    high = np.minimum(observed + .5, 255.)
    return actual - np.clip(actual, low, high)


def refine(chart, initial, observed):
    high = np.array(chart.shape[:3]) - 1
    coordinates = np.clip(initial, 0, high)
    residual = outside_bin(observed_display(chart, coordinates), observed)
    energy = np.sum(residual**2, axis=1)
    initial_error = residual.copy()
    delta = .15 * np.eye(3)
    damping = .25**2 * np.eye(3)
    for _ in range(6):
        moving = energy > 0
        if not moving.any():
            break
        at = coordinates[moving]
        residual_at = residual[moving]
        jacobian = np.stack([
            (observed_display(chart, at + column) - observed_display(chart, at - column)) / .3
            for column in delta
        ], axis=-1)
        derivative = jacobian * (residual_at != 0)[..., None]
        transposed = np.swapaxes(derivative, -1, -2)
        gradient = (transposed @ residual_at[..., None])
        step = np.linalg.solve(transposed @ derivative + damping, -gradient)[..., 0]
        step = np.clip(step, -3., 3.)
        best = energy[moving].copy()
        new_pos = at.copy()
        new_error = residual_at.copy()
        for factor in (1., .5):
            pos = np.clip(at + step * factor, 0, high)
            err = outside_bin(observed_display(chart, pos), observed[moving])
            val = np.sum(err**2, axis=1)
            update = val < best
            best[update] = val[update]
            new_pos[update] = pos[update]
            new_error[update] = err[update]
        coordinates[moving], energy[moving], residual[moving] = new_pos, best, new_error
    return coordinates, initial_error, residual


def coordinates_for_axis(values, axis):
    index = np.arange(len(axis), dtype=float)
    return np.column_stack([np.interp(component, axis, index) for component in values.T])


def apply_refinement(initial, observed, chart, axis):
    region = initial[SAMPLE, SAMPLE]
    rgb = observed[SAMPLE, SAMPLE]
    sample, locations, inverse, count = np.unique(packed_rgb(rgb, 8).ravel(), return_index=True,
                                                   return_inverse=True, return_counts=True)
    start_values = region.reshape(-1, 3)[locations]
    observed_values = rgb.reshape(-1, 3)[locations].astype(float)
    pos = coordinates_for_axis(start_values, axis)
    changed, before, after = refine(chart, pos, observed_values)
    reconstructed = np.column_stack([np.interp(channel, np.arange(len(axis)), axis) for channel in changed.T])
    used = np.any(changed != pos, axis=1)
    reconstructed[~used] = start_values[~used]
    region[:] = reconstructed[inverse].reshape(rgb.shape)
    touched = count[used].sum()
    stats = {"sampled_pixels": int(count.sum()), "unique_codes": len(sample), "working_values_changed": int(touched)}
    for label, residuals in (("initial", before), ("refined", after)):
        stats[label] = dict(mean_outside_bin=float(np.average(np.abs(residuals).mean(axis=1), weights=count)),
                            in_bin_fraction=float(np.average(np.all(residuals == 0, axis=1), weights=count)))
    return stats


def controls():
    chart = np.stack(np.meshgrid(*([np.linspace(0, 240, 9)] * 3), indexing="ij"), axis=-1)
    pos = np.array(((2., 3., 4.), (1., 1., 1.), (4., 4., 4.)))
    desired = np.array(((60., 90., 120.), (65., 42., 27.), (125., 156., 165.)))
    adjusted, before, after = refine(chart, pos, desired)
    np.testing.assert_array_equal(adjusted[0], pos[0])
    if np.abs(after).sum() > .01 or np.abs(before).sum() < 60.:
        raise ValueError("Synthetic display consistency control failed")
    return {"in_bin_kept": True, "initial_residual_sum": float(np.abs(before).sum()),
            "refined_residual_sum": float(np.abs(after).sum())}


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Use absolute ASCII paths for darktable")
    if digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Wrong darktable version")
    checks = controls()
    source, rgb8, rgb16 = (base / item for item in (NATIVE, RGB8, RGB16))
    native_record = checked_json(source / "results.json", NATIVE_RESULTS_SHA)
    low_record = checked_json(rgb8 / "results.json", RGB8_RESULTS_SHA)
    high_record = checked_json(rgb16 / "results.json", RGB16_SHA)
    archived = checked_json(base / ARCHIVE / "results.json", ARCHIVE_SHA)
    if any(not (source / "capture" / role / "native.png").is_file() for role in native_record["capture"]):
        raise ValueError("Incomplete frozen working capture")
    shots, captures = capture(base, cli, base / ARCHIVE, archived, source, reverse)
    if captures != native_record["capture"]:
        raise ValueError("Working capture no longer matches its frozen receipt")
    with Image.open(base / PROFILE_PATH) as image:
        profile = image.info["icc_profile"]
    if sha256(profile).hexdigest() != PROFILE_SHA:
        raise ValueError("Wrong working profile")

    atlas = make_atlas()
    chart8 = read_rgb(rgb8 / "atlas/native.png", low_record["atlas_rgb8_sha256"], 8)
    chart16 = read_rgb(rgb16 / "atlas/native.png", high_record["atlas_rgb16_sha256"], 16)
    np.testing.assert_array_equal(np.rint(chart16 / 257).astype(np.uint8), chart8)
    color_axis = atlas.reshape(100, 100, 100, 3)[:, 0, 0, 0]
    forward_chart = chart16.reshape(100, 100, 100, 3).astype(np.float32) * (255. / 65535.)
    visible = [read_rgb(rgb8 / role / "full/native.png",
                        low_record["reference_controls"][role]["decoded_rgb8_sha256"], 8)
               for role in REFERENCE_ROLES]
    estimated, _ = inverse_reference(atlas, chart8, visible)
    measurement = {}
    for index in (0, 1)[::(-1 if reverse else 1)]:
        measurement[REFERENCE_ROLES[index]] = apply_refinement(estimated[index], visible[index], forward_chart, color_axis)
    model, fit = fitted_field(*estimated)
    out.mkdir()
    result = compare_targets(cli, profile, shots, model, out, native_record["results"], reverse)
    truths = [read_pfm(shots["olympus"][i][0]) for i in (0, 1)]
    errors = reference_errors(truths, estimated)
    report = {"previous": {"native": NATIVE_RESULTS_SHA, "rgb8": RGB8_RESULTS_SHA, "rgb16": RGB16_SHA},
              "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "controls": checks, "fit": fit, "reference_display": measurement, "reference_working_error": errors,
              "previous_8bit_working_error": low_record["reference_error"], "targets": result,
              "diagnostic_pass": bool(result["sony"]["score"]["joint"]
                                      and max(result["portrait"]["added_mae_rgb8"].values()) <= .5),
              "both_targets_joint": all(item["score"]["joint"] for item in result.values())}
    (out / "results.json").write_bytes((json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    elapsed = monotonic() - start
    if elapsed > BUDGET:
        raise TimeoutError("Exceeded the preregistered time cap")
    print(f"{elapsed:.2f}s", "diagnostic", report["diagnostic_pass"], "joint", report["both_targets_joint"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "cli", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
