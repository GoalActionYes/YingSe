"""Test a paired lightness curve where colour replay lacks sample support."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import isotonic_regression
from scipy.spatial import cKDTree

from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_commons_authored_portrait_replay import regions
from probe_contentauth_real_edit import FILES
from probe_log_affine_colour_replay import FILMIC_SHA, film_cases
from probe_reference_signed_parent import decode
from probe_shared_rgb_author_replay import score_frame
from probe_social_signed_edit_profile import pinned_media
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from segment import Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("paired-tone-support-protocol.md")
CAI_REPORT = "74185180a321b694f3306aa6e656ad7c0b74568190cbff651036555ddee95e98"
BUDGET = 360


def tone_curve(before, after):
    source, grade = before @ LUMA, after @ LUMA
    rows, cols = np.indices(source.shape)
    train = (rows // 16 + cols // 16) % 2 == 0
    bins = (source // 8).astype(np.int32)
    observed = []
    for band in range(32):
        supported = train & (bins == band)
        count = int(supported.sum())
        if count >= 64:
            source_light = float(np.median(source[supported]))
            if 0 < source_light < 255:
                observed.append((source_light, float(np.median(grade[supported])), count))
    if len(observed) < 2:
        return None, {"supported_bins": len(observed)}
    nodes, values, counts = np.asarray(observed, dtype=np.float64).T
    curve = isotonic_regression(values, weights=counts).x
    nodes = np.r_[0., nodes, 255.]
    curve = np.clip(np.r_[0., curve, 255.], 0, 255)
    if np.any(np.diff(nodes) <= 0) or np.any(np.diff(curve) < 0):
        raise ValueError("Invalid monotone tone curve")
    holdout = float(np.abs(np.interp(source[~train], nodes, curve) - grade[~train]).mean())
    return (nodes, curve), dict(supported_bins=len(observed), nodes=nodes.tolist(), curve=curve.tolist(),
                                holdout_luma_mae=holdout)


def distances(reference, target):
    source_colors = np.unique(reference.reshape(-1, 3), axis=0)
    colors, inverse = np.unique(target.reshape(-1, 3), axis=0, return_inverse=True)
    nearest, _ = cKDTree(source_colors).query(colors, p=np.inf, workers=2)
    return nearest[inverse].reshape(target.shape[:2])


def predict(before, after, target, cubic, distance=None):
    if np.array_equal(before, after):
        return {"tone": target.copy(), "supported": target.copy()}, {"route": "identity"}, None
    fitted, receipt = tone_curve(before, after)
    if fitted is None:
        return {"tone": target.copy(), "supported": cubic.copy()}, {"route": "fallback", **receipt}, None
    light = target @ LUMA
    target_light = light + STRENGTH * (np.interp(light, *fitted) - light)
    tone, compressed = render(chroma(target, light), target_light)
    if distance is None:
        distance = distances(before, target)
    ramp = np.clip((12 - distance) / 8, 0., 1.)
    weight = (ramp * ramp * (3. - 2. * ramp))[..., None]
    output = np.rint(tone + weight * (cubic.astype(np.int16) - tone)).astype(np.uint8)
    return {"tone": tone, "supported": output}, dict(route="blend", gamut_compressed=compressed, **receipt), distance


def controls():
    level = np.broadcast_to(np.arange(256, dtype=np.uint8)[None, :, None], (64, 256, 3)).copy()
    # A known brightening preserves black/white endpoints and does not change hue.
    edited = np.rint(np.sqrt(level / 255.) * 255).astype(np.uint8)
    result, proof, dist = predict(level, edited, level, edited)
    expected = finish_spatial(level, edited, STRENGTH)
    assert proof["route"] == "blend" and proof["supported_bins"] >= 25
    assert np.abs(result["tone"].astype(np.int16) - expected)[..., 16:248, :].mean() < 1.5
    assert not np.any(dist) and np.array_equal(result["supported"], edited)
    assert np.array_equal(result["tone"][..., 0], result["tone"][..., 2])
    same, _, _ = predict(level, level, edited, level.copy())
    np.testing.assert_array_equal(same["supported"], edited)
    np.testing.assert_array_equal(same["tone"], edited)


def coverage(distance, masks):
    if distance is None:
        return {}
    return {area: dict(pixels=int(mask.sum()), close=float((distance[mask] <= 4).mean()),
                       tone_only=float((distance[mask] >= 12).mean()))
            for area, mask in masks.items() if mask.any()}


def diagnose_lake(base, out, reverse):
    source = base / "contentauth-real-photo-intake-20261205"
    previous = base / "contentauth-real-edit-20261205-checked-b"
    evidence = checked_json(previous / "results.json", CAI_REPORT)
    assert evidence["parent_check"]["matched"] and not evidence["automatic_admission"]
    parent = checked_rgb(previous / "inputs/parent.png", evidence["preview_png"])
    full, after = (decode(pinned_media(source / name, *FILES[name]), parent.shape[1::-1])
                   for name in ("crater-lake.jpeg", "crater-lake-cr.jpg"))
    cases = evidence["exports"]
    rows, boards = {}, {}
    segmenter = Segmenter()
    try:
        for name in sorted(cases, reverse=reverse):
            target = checked_rgb(previous / "inputs" / f"{name}.png",
                                 evidence["baseline_exports"]["spatial"]["targets"][name])
            masks = {k: v for k, v in regions(segmenter, target).items() if k in ("whole", "face", "pale")}
            originals = {key: checked_rgb(previous / f"{name}-{key}.png", identity)
                         for key, identity in cases[name]["estimated"].items()}
            paths, observations, supports = {}, {}, {}
            for donor, reference in (("earlier", full), ("parent", parent)):
                rendered, observations[donor], support = predict(reference, after, target, originals[donor])
                supports[donor] = coverage(support, masks)
                paths[donor] = {key: save(out / f"lake-{name}-{donor}-{key}.png", image)
                                for key, image in rendered.items()}
            rows[name] = dict(fit=observations, support=supports, outputs=paths, metrics={})
            for arm, identity in paths["earlier"].items():
                a = checked_rgb(out / f"lake-{name}-earlier-{arm}.png", identity)
                b = checked_rgb(out / f"lake-{name}-parent-{arm}.png", paths["parent"][arm])
                rows[name]["metrics"][arm] = {
                    zone: dict(mae=float(np.abs(a[mask].astype(np.int16) - b[mask]).mean()),
                               first_luma=float(np.median((a[mask].astype(np.int16) - target[mask]) @ LUMA)),
                               second_luma=float(np.median((b[mask].astype(np.int16) - target[mask]) @ LUMA)))
                    for zone, mask in masks.items() if mask.any()
                }
                if arm == "supported":
                    boards[name] = {"target": target, "earlier / cubic": originals["earlier"],
                                    "preview / cubic": originals["parent"], "earlier / blend": a, "preview / blend": b}
    finally:
        segmenter.close()
    panel(out / "lake-compare.png", dict(sorted(boards.items())))
    return rows


def authored(base, out, reverse):
    references = dict(reference_pairs(base))
    cases = [(name, original, wanted, references[name], areas, existing)
             for name, original, wanted, _, areas, existing in cohort(base)]
    cases.extend(film_cases(base))
    if reverse:
        cases.reverse()
    prepared = {}
    for name, target, _, reference, masks, cubic in cases:
        before, after = reference["unchanged"], reference["authored"]
        rendered, details, support = predict(before, after, target, cubic)
        negative, _, _ = predict(before, before, target, cubic)
        assert np.array_equal(negative["tone"], target) and np.array_equal(negative["supported"], target)
        rendered["half"] = np.rint((target.astype(np.int16) + cubic) / 2).astype(np.uint8)
        images = {arm: save(out / f"{name}-{arm}.png", frame) for arm, frame in rendered.items()}
        prepared[name] = dict(fit=details, images=images, support=coverage(support, masks))
    (out / "authored-predictions.json").write_text(json.dumps(prepared, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    boards = {}
    for name, target, edited, _, areas, cubic in cases:
        row = prepared[name]
        images = {arm: checked_rgb(out / f"{name}-{arm}.png", identity) for arm, identity in row["images"].items()}
        expected = finish_spatial(target, edited, STRENGTH)
        row["metrics"] = {arm: score_frame(name, target, expected, frame, areas)
                          for arm, frame in {"cubic": cubic, **images}.items()}
        boards[name] = {"target": target, "cubic": cubic, "tone": images["tone"],
                        "supported": images["supported"], "author": expected}
    panel(out / "author-compare.png", dict(sorted(boards.items())))
    return prepared


def run(base, out, reverse):
    start = monotonic()
    controls()
    out.mkdir(parents=True)
    cases = authored(base, out, reverse)
    lake = diagnose_lake(base, out, reverse)
    summary = {arm: sum(row["metrics"][arm]["passed"] for row in cases.values())
               for arm in ("cubic", "half", "tone", "supported")}
    report = dict(cases=cases, lake=lake, passed=summary, checkpoint=CHECKPOINT, manifests=MANIFESTS,
                  strength=STRENGTH, filmic=FILMIC_SHA, lake_receipt=CAI_REPORT,
                  protocol=digest(PROTOCOL), code=digest(Path(__file__)))
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if monotonic() - start > BUDGET:
        raise TimeoutError("Exceeded preregistered machine budget")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.resolve(), args.out.resolve(), args.reverse)
