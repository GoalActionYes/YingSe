"""Remove one common color direction fitted without the evaluated light setting."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_split_components import reconstruct
from probe_gros_video_light_compare import INPUT_TARGET, STYLES, STRENGTH, load, score
from probe_lutbench_shared_look_coverage import LUMA
from probe_openstill_look_intake import apply_table, read_tables
from probe_reference_clipped_chroma import GROS_RECEIPT, GROS_ROOT, clipping
from probe_target_mirror_chroma import digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("gros-held-light-projection-protocol.md")
PHASES = ("off", *STYLES)


def chroma(frame):
    return frame - (frame @ LUMA)[..., None]


def direction(target, controls):
    sample_set = np.stack([chroma(frame.astype(float) - target).ravel() for frame in controls])
    covariance = sample_set @ sample_set.T
    values, vectors = np.linalg.eigh(covariance)
    if values[-1] <= 0:
        raise ValueError("No color variation in the fixed correction set")
    axis = (vectors[:, -1] @ sample_set) / np.sqrt(values[-1])
    return axis.reshape(target.shape), float(values[-1] / values.sum())


def remove_projection(frame, target, axis):
    delta = chroma(frame.astype(float) - target)
    length = float(np.sum(delta * axis))
    desired_chroma = chroma(frame) - length * axis
    result, scaled = reconstruct(frame @ LUMA, desired_chroma)
    worst_brightness = float(np.max(np.abs((result.astype(float) - frame) @ LUMA)))
    if worst_brightness > .51:
        raise AssertionError("Chroma projection changed encoded brightness beyond rounding")
    return result, {"removed_chroma_mae": float(np.abs(length * axis).mean()), "gamut_scaled": scaled,
                    "maximum_luma_rounding": worst_brightness}


def synthetic_control():
    baseline = np.full((12, 16, 3), 110, np.uint8)
    near = chroma(np.array([18., 0., -12.]))
    far = chroma(np.array([3., 7., 10.]))
    far -= near * (float(far @ near) / float(near @ near))
    original = np.rint(baseline + near).astype(np.uint8)
    axis, explained = direction(baseline, [original, original])
    np.testing.assert_array_equal(remove_projection(baseline, baseline, axis)[0], baseline)
    np.testing.assert_array_equal(remove_projection(original, baseline, axis)[0],
                                  np.rint(np.broadcast_to((original @ LUMA)[..., None], original.shape)).astype(np.uint8))
    requested = np.rint(baseline + near + far).astype(np.uint8)
    projected, _ = remove_projection(requested, baseline, axis)
    np.testing.assert_allclose(projected, baseline + far, rtol=0, atol=1)
    return explained


def judge(scores, original):
    passed, regressions = {}, []
    for setting, areas in scores.items():
        passed[setting] = True
        for area, row in areas.items():
            prior = original[setting][area]
            passed[setting] &= row["off_mae"] <= 3
            if row["off_mae"] > prior["off_mae"] + 1:
                regressions.append(f"{setting}/off/{area}")
            for style, candidate in row["styles"].items():
                if candidate["absolute_mae"] > prior["styles"][style]["absolute_mae"] + 1:
                    regressions.append(f"{setting}/{style}/{area}")
                passed[setting] &= candidate["absolute_mae"] <= 3
                if candidate["response_percent"] is not None:
                    passed[setting] &= 75 <= candidate["response_percent"] <= 125 and candidate["edit_delta_mae"] <= 3
    return passed, sorted(regressions)


def run(base, out, reverse):
    started = monotonic()
    origin = base / GROS_ROOT
    receipt = origin / "results.json"
    if digest(receipt) != GROS_RECEIPT:
        raise ValueError("Frozen course output receipt changed")
    history = json.loads(receipt.read_bytes())
    target = load(origin / "input-target.png", INPUT_TARGET[1])
    archive = {setting: {phase: load(origin / f"output-{setting}-{phase}.png", hashes[phase]) for phase in PHASES}
               for setting, hashes in history["rendered_sha256"].items()}
    out.mkdir()
    test = synthetic_control()
    corrected, observations, axes, views = {}, {}, {}, {}
    for setting in sorted(archive, reverse=reverse):
        train = sorted(set(archive) - {setting})
        axes[setting], explained = direction(target, [archive[key]["off"] for key in train])
        corrected[setting], details = {}, {}
        for phase, frame in archive[setting].items():
            result, row = remove_projection(frame, target, axes[setting])
            path = out / f"{setting}-{phase}.png"
            corrected[setting][phase] = load(path, save(path, result))
            details[phase] = dict(row, new_endpoints=clipping(frame, result))
        observations[setting] = {"train": train, "first_direction_energy": explained, "phases": details}
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    expected = {style: finish_spatial(target, apply_table(target, tables[style]), STRENGTH) for style in STYLES}
    original = score(target, expected, archive)
    if original != history["scores"]:
        raise AssertionError("Historical course measurements did not reproduce")
    measured = score(target, expected, corrected)
    projected_style = {}
    for setting, axis in axes.items():
        projected_style[setting] = {"off": target, **{style: remove_projection(expected[style], target, axis)[0]
                                                      for style in STYLES}}
        for phase in ("off", "golden-hour"):
            views[f"{setting}/{phase}"] = {"original": archive[setting][phase], "candidate": corrected[setting][phase],
                                          "expected": expected.get(phase, target)}
    panel(out / "comparison.png", dict(sorted(views.items())))
    effect_on_known_edit = score(target, expected, projected_style)
    passed, regressions = judge(measured, original)
    worst_clip = max(record["new_endpoints"] for row in observations.values() for record in row["phases"].values())
    eligible = sum(passed.values()) >= 3 and not regressions and worst_clip <= .01
    result = {"protocol_sha256": digest(PROTOCOL), "course_receipt_sha256": GROS_RECEIPT, "synthetic_axis_energy": test,
              "measurements": measured, "correct_edit_projection_control": effect_on_known_edit, "passed": passed,
              "regressions": regressions, "correction": observations, "max_new_endpoint_fraction": worst_clip,
              "eligible": eligible, "png_sha256": {file.name: digest(file) for file in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Fixed leave-one-light-out comparison exceeded its budget")
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Joint passes {sum(passed.values())}/5, eligible={eligible}, elapsed={elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
