"""Attribute real lamp changes to a fixed spot and its surroundings in 13's exports."""

from argparse import ArgumentParser
from pathlib import Path

import cv2
import numpy as np
import torch

from probe_coincident_light_edit import CASES, export, source_targets, target_areas
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from spatial_workbench import make_spatial_workbench


PARENT = "coincident-light-edit-a"
PARENT_RESULTS = "e29c4881abbf5feb50c4f4cd27eb4996a01a33449b160eb16468247b28fe9a58"
PARENT_EXPORTS = "8a4293ed9444ac165df6fcf7aedeb1c9e4440a32ff858aa5b580c371594b325b"
ARMS = ("spot", "surround")
CONTROLS = ("base", "captured", "identical")


def mae(values):
    return float(np.abs(values).mean())


def split_reference(original, captured, footprint):
    if original.shape != captured.shape or not footprint.any() or footprint.all():
        raise ValueError("Expected equal-size photos and a nontrivial lamp footprint")
    blank = (~footprint).astype(np.uint8)
    distance = cv2.distanceTransform(blank, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    small_weight = np.clip(1 - distance / 3, 0, 1)
    weight = cv2.resize(small_weight, original.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    weight = np.clip(weight, 0, 1)
    delta = captured.astype(np.int16) - original
    local_change = np.rint(delta * weight[..., None]).astype(np.int16)
    spot = original + local_change
    surround = captured - local_change
    if min(spot.min(), surround.min()) < 0 or max(spot.max(), surround.max()) > 255:
        raise ValueError("Complementary split went out of gamut")
    if (not np.array_equal(spot + surround, original.astype(np.int16) + captured)
            or not np.array_equal(spot[weight == 1], captured[weight == 1])
            or not np.array_equal(surround[weight == 1], original[weight == 1])
            or not np.array_equal(spot[weight == 0], original[weight == 0])
            or not np.array_equal(surround[weight == 0], captured[weight == 0])):
        raise ValueError("Complement failure in original-size references")
    full = float(np.abs(delta).sum())
    if full == 0:
        raise ValueError("Photographs do not change under the actual lamp switch")
    details = {
        "core": float((weight == 1).mean()),
        "feather": float(((weight > 0) & (weight < 1)).mean()),
        "outside": float((weight == 0).mean()),
        "changed_fraction": [float(np.any(value, axis=-1).mean()) for value in (delta, local_change, delta-local_change)],
        "rgb_absolute_mass": full,
        "spot_mass_fraction": float(np.abs(local_change).sum() / full),
        "surround_mass_fraction": float(np.abs(delta-local_change).sum() / full),
    }
    return spot.astype(np.uint8), surround.astype(np.uint8), details


def save_inputs(parent, out, frozen):
    if set(frozen["references"]) != set(CASES):
        raise ValueError("Changed lamp cohort")
    inputs = {}
    for case, evidence in frozen["references"].items():
        if not evidence["passed"]:
            raise ValueError("Unqualified previous reference")
        source = parent / case
        original, captured = [checked_rgb(source / f"{role}.png", evidence["hashes"][role])
                              for role in CONTROLS[:2]]
        footprint_rgb = checked_rgb(source / "lamp-footprint.png", evidence["mask"])
        if not np.isin(footprint_rgb, [0, 255]).all():
            raise ValueError("Lamp footprint is not binary")
        spot, surround, details = split_reference(original, captured, footprint_rgb[:, :, 0] > 0)
        folder = out / case
        folder.mkdir(parents=True)
        references = dict(base=original, captured=captured, spot=spot, surround=surround)
        hashes = {role: save(folder / f"{role}.png", image) for role, image in references.items()}
        if any(hashes[role] != evidence["hashes"][role] for role in CONTROLS[:2]):
            raise ValueError("Existing reference did not replay byte for byte")
        inputs[case] = dict(details, hashes=hashes)
    return inputs


@torch.inference_mode()
def reference_statistics(root, cases, engine):
    convert = engine.api["srgb_to_ycbcr"]
    histogram = engine.api["batch_histogram_1D"]
    result = {}
    for case, conditions in cases.items():
        folder = root / case
        thumbs, histograms = {}, {}
        for role, identity in conditions["hashes"].items():
            frame = checked_rgb(folder / f"{role}.png", identity)
            tensor = engine.analysis(frame)
            thumbs[role] = np.rint(tensor[0].permute(1, 2, 0).cpu().numpy()*255).astype(np.uint8)
            histograms[role] = histogram(convert(tensor)).cpu().numpy()[0]
        base, full = histograms["base"], histograms["captured"]
        h_spot, h_surround = (histograms[role]-base for role in ARMS)
        a, b = (thumbs[role].astype(np.int16) for role in CONTROLS[:2])
        remainder = b + a - thumbs["spot"] - thumbs["surround"]
        result[case] = dict(
            thumbs={role: save(folder / f"small-{role}.png", image) for role, image in thumbs.items()},
            thumbnail_additivity_mae=mae(remainder),
            histogram_tv_from_base={role: (.5 * np.abs(values-base).sum(axis=1)).tolist()
                                    for role, values in histograms.items()},
            surround_to_full_histogram_tv=(.5 * np.abs(histograms["surround"]-full).sum(axis=1)).tolist(),
            histogram_additivity_tv=(.5 * np.abs(full-base-h_spot-h_surround).sum(axis=1)).tolist(),
            board=panel(folder / "references.png", {"reference": thumbs}),
        )
    return result


def measure(original, frames, area):
    before, full, spot, surround = [frames[key][area].astype(np.int16)
                                   for key in ("base", "captured", "spot", "surround")]
    reference = full-before
    moved = {"spot": spot-before, "surround": surround-before,
             "interaction": reference-(spot-before)-(surround-before)}
    reference_f = reference.astype(np.float64)
    energy = float(np.sum(reference_f**2))
    projection = {name: float(np.sum(values*reference_f) / energy) if energy else None
                  for name, values in moved.items()}
    from_baseline = {name: mae(values) for name, values in moved.items()}
    from_full = {"spot": mae(spot-full), "surround": mae(surround-full)}
    pressure = mae(reference) > 3
    qualifies = {part: bool(pressure and projection[part] >= .75 and abs(projection[other]) <= .25
                            and from_full[part] <= 1 and from_baseline["interaction"] <= 1)
                 for part, other in (ARMS, ARMS[::-1])}
    desired = original[area].astype(np.int16)
    return dict(pressure=pressure, full_change=mae(reference), projection=projection, from_base=from_baseline,
                from_full=from_full, reproduces=qualifies,
                original_error={key: mae(frame-desired)
                                for key, frame in zip(("base", "captured", "spot", "surround"),
                                                      (before, full, spot, surround), strict=True)})


def score_result(out, targets, inputs, exports, parent_exports):
    summaries, cases = {}, {}
    for case, combinations in exports.items():
        reference_dir = out / case
        reference_frames = {role: checked_rgb(reference_dir / f"{role}.png", identity)
                            for role, identity in inputs[case]["hashes"].items()}
        evaluated = cases[case] = {}
        for name, grades in combinations.items():
            folder = reference_dir / name
            before = parent_exports[case][name]
            if any(grades[role] != before[role] for role in CONTROLS):
                raise ValueError(f"Existing reference export drift: {case}/{name}")
            family, _, settings, _, original = targets[name]
            rendered = {role: checked_rgb(folder / f"{role}.png", identity) for role, identity in grades.items()}
            if not np.array_equal(rendered.pop("identical"), original):
                raise ValueError("Same-image regression")
            if any(frame.shape != original.shape for frame in rendered.values()):
                raise ValueError(f"Changed export size at {case}/{name}")
            areas = target_areas(original, settings, family == "gros")
            rows = {region: measure(original, rendered, area) for region, area in areas.items()}
            board = panel(folder / "comparison.png", {"target": {"original": original},
                          "reference": reference_frames, "workbench": rendered})
            evaluated[name] = dict(regions=rows, board=board)
        rows = [region for target in evaluated.values() for region in target["regions"].values()]
        pressure = sum(row["pressure"] for row in rows)
        count = {key: sum(row["reproduces"][key] for row in rows) for key in ARMS}
        summaries[case] = dict(total=len(rows), pressure=pressure, reproduces=count,
                               dominant={key: bool(pressure and value / pressure >= .75) for key, value in count.items()})
    return cases, summaries


def run(base, out):
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    if STRENGTH != .8:
        raise ValueError("Unexpected strength")
    parent = base / PARENT
    previous = checked_json(parent / "results.json", PARENT_RESULTS)
    parent_exports = checked_json(parent / "exports.json", PARENT_EXPORTS)
    out.mkdir()
    inputs = save_inputs(parent, out, previous)
    targets = source_targets(base)
    with serving(make_spatial_workbench(out / "session", enhanced=True)) as server:
        engine = server.store.engine
        if engine.checkpoint_sha != CHECKPOINT or CHECKPOINT != previous["checkpoint"]:
            raise ValueError("Unexpected workbench model")
        stats = reference_statistics(out, inputs, engine)
        json_to(out / "inputs.json", dict(references=inputs, stats=stats))
        exports = export(server, out, inputs, targets)
    json_to(out / "exports.json", exports)
    cases, summaries = score_result(out, targets, inputs, exports, parent_exports)
    dominance = {key: sum(row["dominant"][key] for row in summaries.values()) for key in ARMS}
    result = dict(inputs=digest(out / "inputs.json"), receipt=digest(out / "exports.json"),
                  protocol=digest(Path(__file__).with_name("lamp-spot-surround-protocol.md")),
                  script=digest(Path(__file__)), parent=PARENT_RESULTS, checkpoint=CHECKPOINT, strength=STRENGTH,
                  references=inputs, stats=stats, workbench=cases, summaries=summaries, dominant=dominance,
                  prioritize_surround=dominance["surround"] >= 3 and dominance["spot"] == 0)
    json_to(out / "results.json", result)
    print(summaries, "prioritize_surround =", result["prioritize_surround"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
