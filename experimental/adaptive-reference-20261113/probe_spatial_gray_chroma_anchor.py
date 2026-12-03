"""Check a frozen spatial grid for color drift on a uniform virtual gray image."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_lutbench_shared_look_coverage import measure
from probe_preclip_warm_grid_replay import Case, PostGuide, cache_index, gros_cases, load_grid, preclip, zones
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial


STRENGTH = .8
LUMA = np.array([.2126, .7152, .0722], dtype=np.float64)
PROTOCOL = Path(__file__).with_name("spatial-gray-chroma-anchor-protocol.md")
SIGNATURE_EXPORT = "b36f4e7bd0d9266bd9bd1e16dbd41df0b0d3323d37fcdbfe680a0e241541eef7"
SIGNATURE_PREP = "e0d3da9da8811562ad273d2bb9ed540d9dda8425c1c411bb7aff729c84210baa"
AUTHOR_TONE = "d756aaf356d7ccd57cd724419061b2739f3f1f3e30e5e84beb1013d5ebb54a73"


def images_for(base):
    root = base / "signature-portrait-opposed-grades-run-a"
    prepared = base / "signature-portrait-opposed-grades-prepared-a"
    export = checked_json(root / "exports.json", SIGNATURE_EXPORT)["13"]
    prepared_rows = checked_json(prepared / "sources.json", SIGNATURE_PREP)["images"]
    for target, roles in export["outputs"].items():
        for donor in sorted({name.rsplit("-", 1)[0] for name in roles}):
            rows = {phase: roles[f"{donor}-{phase}"] for phase in ("off", "warm", "cool")}
            yield f"signature-{target}-from-{donor}", Case(
                prepared / f"{target}-off.png", export["targets"][target], root / "13/cases" / target,
                {phase: (f"{donor}-{phase}.png", row["output"]) for phase, row in rows.items()},
                {phase: row["reference"] for phase, row in rows.items()},
                None, None, {}, root / "13",
            ), {phase: (prepared / f"{target}-{phase}.png", prepared_rows[target]["images"][phase]["sha256"])
                for phase in ("warm", "cool")}
    for name, case in gros_cases(base):
        yield name, case, {"on": (case.expected, case.expected_sha)}
    root = base / "portrait-author-tonal-a"
    receipt = checked_json(root / "results.json", AUTHOR_TONE)["exports"]["13"]
    for target, rows in receipt["outputs"].items():
        yield f"author-{target}", Case(
            root / "inputs" / f"{target}.png", receipt["targets"][target], root / "13/cases" / target,
            {phase: (f"{phase}.png", rows[phase]["output"]) for phase in ("first", "second")},
            {phase: rows[phase]["reference"] for phase in ("first", "second")},
            None, None, {}, root / "13/session",
        ), {}


def adjust(baseline, gray):
    chroma = gray - (gray @ LUMA)[..., None]
    delta = -STRENGTH * 255. * (chroma - chroma.mean(axis=(0, 1)))
    if np.abs(delta).max() < 1e-9:
        return baseline.copy(), {"limited": 0., "maximum_luma_error": 0.}
    upper = np.where(delta > 0, 255. - baseline, baseline)
    capacity = np.ones(delta.shape, dtype=np.float64)
    np.divide(upper, np.abs(delta), out=capacity, where=np.abs(delta) > 1e-12)
    amount = np.minimum(capacity.min(axis=-1, keepdims=True), 1.)
    values = np.clip(baseline + amount * delta, 0., 255.)
    out = np.rint(values).astype(np.uint8)
    error = float(np.abs((out.astype(np.int16) - baseline) @ LUMA).max())
    if error > .50001:
        raise ValueError("Unexpected luma change from the chroma correction")
    return out, {"limited": float((amount < 1.).mean()), "maximum_luma_error": error,
                 "mean_absolute_change": float(np.abs(out.astype(np.int16) - baseline).mean())}


def verify_controls():
    baseline = np.full((16, 20, 3), 128, np.uint8)
    uniform = np.broadcast_to(np.array([.62, .47, .35]), baseline.shape)
    np.testing.assert_array_equal(adjust(baseline, uniform)[0], baseline)
    varied = uniform.copy()
    varied[:, :10, 0] += .06
    balanced, _ = adjust(baseline, varied)
    assert balanced[:, 0, 0].max() < 128 < balanced[:, -1, 0].min()
    return {"constant_edit_preserved": True, "local_variation_corrected": True}


def outputs_for(engine, post, index, name, case, output):
    target = checked_rgb(case.target, case.target_sha)
    normal, rendered, audit = {}, {}, {}
    for phase, (filename, checksum) in case.outputs.items():
        frame = checked_rgb(case.old / filename, checksum)
        grid, identity = load_grid(case, index, phase)
        raw = preclip(engine, target, [grid])[0]
        expected = finish_spatial(target, np.rint(post(raw) * 255).astype(np.uint8), STRENGTH)
        error = np.abs(expected.astype(np.int16) - frame)
        if error.max() > 1 or error.mean() > .001:
            raise ValueError(f"Archived workbench reconstruction failed: {name} / {phase}")
        gray = np.full_like(target, 128)
        origin = post(preclip(engine, gray, [grid])[0])
        image, trace = adjust(frame, origin)
        record = {"grid": identity, "normal": checksum, "anchor": save(output / f"{name}-{phase}.png", image),
                  "reconstruction_max": int(error.max()), **trace}
        normal[phase] = frame
        rendered[phase] = image
        audit[phase] = record
    return target, normal, rendered, audit


def within_limits(scores):
    return all(row["available"] and row["mae"] <= 3 and (
        row["projection"] is None or .75 <= row["projection"] <= 1.25
    ) for row in scores.values())


def score(base, name, case, answers, target, normal, candidate):
    if name.startswith("author-"):
        change = {arm: float(np.median((frames["second"].astype(np.int16) - frames["first"]) @ LUMA))
                  for arm, frames in (("13", normal), ("anchor", candidate))}
        ratio = change["anchor"] / change["13"]
        return {"luma_step": change, "kept_darkening": bool(change["anchor"] < 0 and .75 <= ratio <= 1.25)}
    if name.startswith("signature-"):
        bounds_path = base / "signature-portrait-opposed-grades-run-a/results.json"
        prior = checked_json(bounds_path, "bfb67c2fe76d66d29fdb4bd96a9ce977a2f3b6b0e1e69ecb632cb23421e5f0e5")
        key, donor = name.removeprefix("signature-").split("-from-")
        known = zones_from_bounds(target, prior["regions"][key])
        truth = {phase: finish_spatial(target, checked_rgb(*value), STRENGTH) for phase, value in answers.items()}
    else:
        known = zones(case, target)
        truth = {key: checked_rgb(*value) for key, value in answers.items()}
    truth["off"] = target
    arms = {"13": normal, "half": {key: finish_spatial(target, rgb, .5) for key, rgb in normal.items()},
            "anchor": candidate}
    detail = {}
    for label, frames in arms.items():
        absolute = {phase: {k: measure(frame, target, truth[phase], mask) for k, mask in known.items()}
                    for phase, frame in frames.items()}
        style = {phase: {k: measure(frame, target, truth[phase], mask, frames["off"]) for k, mask in known.items()}
                 for phase, frame in frames.items() if phase != "off"}
        detail[label] = {"absolute": absolute, "response": style,
                         "passes": {phase: within_limits(row) for phase, row in absolute.items()}}
    return detail


def zones_from_bounds(target, bounds):
    from probe_rawmakase_warm_portraits import areas_for
    return areas_for(target, bounds)


def run(base, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    engine = SpatialEngine("multiref-v1")
    post = PostGuide(engine)
    control = verify_controls()
    entries = sorted(images_for(base), key=lambda entry: entry[0], reverse=reverse)
    indices = {case.source_store: cache_index(case.source_store) for _, case, _ in entries}
    output.mkdir()
    material, exports = {}, {}
    for name, case, answers in entries:
        target, normal, rendered, audit = outputs_for(engine, post, indices[case.source_store], name, case, output)
        material[name] = (case, answers, target, normal, rendered)
        exports[name] = audit
        print(name, max(x["maximum_luma_error"] for x in audit.values()), flush=True)
    json_to(output / "exports.json", dict(sorted(exports.items())))
    details, boards = {}, {}
    for name, data in material.items():
        case, answers, target, normal, rendered = data
        details[name] = score(base, name, *data)
        if name.startswith(("author-", "signature-")):
            phase = "second" if name.startswith("author-") else "warm"
            boards[name] = {"target": target, "13": normal[phase],
                            "half": finish_spatial(target, normal[phase], .5), "anchor": rendered[phase]}
    visual = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {"protocol": digest(PROTOCOL), "model": engine.checkpoint_sha,
                                      "controls": control, "cases": dict(sorted(details.items())),
                                      "comparison": visual, "exports": digest(output / "exports.json")})
    print(f"Completed in {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    params = parser.parse_args()
    run(params.base, params.output, params.reverse)
