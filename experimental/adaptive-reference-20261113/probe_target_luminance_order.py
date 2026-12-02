"""Keep the 13 luma distribution and test redistributing it in original target order."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_cross_source_output_direction import inputs, subchecks
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import LOOKS, grade
from probe_playraw_flash_room import read
from probe_portrait_author_tonal_edits import measure_chroma
from probe_portrait_intent_scope import selected_pair
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS
from probe_portrait_published_edits import source_areas
from probe_portrait_white_balance_choice import common_interior
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial


WHITE_BALANCE = "96f96872427f7c05d9f68e4519d08d794fbddfb2cc41ff7b406620e735983c25"
AUTHOR_TONE = "6b66892e5966ab36920c89da11696e1a2067bb43fee13db4b608b5c22c596cd5"
ORDER_WEIGHTS = np.rint(10000 * LUMA).astype(np.int32)
BUDGET = 240


def redistribute(target, graded):
    if target.shape != graded.shape or target.dtype != np.uint8 or graded.dtype != np.uint8:
        raise ValueError("Expected matching RGB8 images")
    if np.array_equal(target, graded):
        return graded.copy(), dict(distribution_mae=0., tie_mae=0., quantization_max=0.,
                                   chroma_compressed=0., percentile_difference=[0.] * 3)
    scores = (target @ ORDER_WEIGHTS).ravel()
    order = np.argsort(scores, kind="stable")
    starts = np.r_[0, np.flatnonzero(np.diff(scores[order])) + 1]
    sizes = np.diff(np.r_[starts, scores.size])
    grade_y = graded @ LUMA
    sorted_y = np.sort(grade_y.ravel())
    means = np.add.reduceat(sorted_y, starts) / sizes
    ranked = np.empty_like(sorted_y)
    ranked[order] = np.repeat(means, sizes)
    np.testing.assert_allclose(ranked.mean(), grade_y.mean(), atol=1e-9, rtol=0)
    intended = ranked.reshape(grade_y.shape)
    image, compressed = render(chroma(graded, grade_y), intended)
    actual = image @ LUMA
    ordered = np.sort(actual.ravel())
    marks = np.rint(np.array([.01, .5, .99])*(ordered.size-1)).astype(int)
    return image, dict(distribution_mae=float(np.abs(ordered-sorted_y).mean()),
                       tie_mae=float(np.abs(np.repeat(means, sizes)-sorted_y).mean()),
                       percentile_difference=(ordered[marks]-sorted_y[marks]).tolist(),
                       quantization_max=float(np.abs(actual-intended).max()), chroma_compressed=compressed)


def controls():
    line = np.arange(32, 220, dtype=np.uint8)
    original = np.broadcast_to(line[None, :, None], (12, len(line), 3))
    dark = np.rint(original.astype(float)*.75 + 10).astype(np.uint8)
    np.testing.assert_array_equal(redistribute(original, dark)[0], dark)
    np.testing.assert_array_equal(redistribute(original, original)[0], original)
    patches = np.broadcast_to(np.array([60, 120, 180], dtype=np.uint8)[None, :, None], (1, 3, 3))
    expected = np.broadcast_to(np.array([50, 110, 170], dtype=np.uint8)[None, :, None], (1, 3, 3))
    np.testing.assert_array_equal(redistribute(patches, expected[:, [1, 2, 0], :])[0], expected)
    ties = patches.copy()
    ties[:, 1] = ties[:, 0]
    blended = np.broadcast_to(np.array([80, 80, 170], dtype=np.uint8)[None, :, None], (1, 3, 3))
    np.testing.assert_array_equal(redistribute(ties, expected)[0], blended)


def generate(folder, target, frames):
    folder.mkdir(parents=True)
    variants, payload = {}, {}
    for role, frame in frames.items():
        converted, row = redistribute(target, frame)
        variants[role] = converted
        payload[role] = dict(row, sha256=save(folder / f"{role}.png", converted))
    return variants, payload


def comparison_groups(base, out, fixtures, photos, tables):
    groups, renders = {}, {}
    archive = base / "partial-palette-transport-a"
    for family, group in photos.items():
        target, frames = group["target"], group["output"]
        variants, records = generate(out / "fixed" / family, target, {**frames, "same": group["same"]})
        np.testing.assert_array_equal(variants["same"], target)
        renders[family] = records
        half = {}
        for role, old in frames.items():
            path = archive / "half" / family / f"{role}.png"
            half[role] = read_export(path, digest(path), target.shape)
            np.testing.assert_array_equal(half[role], np.rint((target.astype(np.float32)+old)/2).astype(np.uint8))
        groups[family] = {}
        for look in LOOKS:
            intended = apply_table(target, tables[look])
            pairs = {mode: selected_pair(frames, look) for mode, frames in
                     (("13", frames), ("half", half), ("order", variants))}
            scores = {mode: grade(target, intended, states, fixtures[family][3]) for mode, states in pairs.items()}
            old, new = (subchecks(scores[mode]) for mode in ("13", "order"))
            lost = [key for key, passed in old.items() if passed and not new[key]]
            recovered = [key for key, passed in new.items() if passed and not old[key]]
            board = panel(out / "fixed" / family / f"compare-{look}.png", {
                "target": {"original": target, "intended": intended}, **pairs,
            })
            groups[family][look] = dict(arms={mode: row["passed"] for mode, row in scores.items()},
                                        lost=lost, gained=recovered, scores=scores, board=board)
    return groups, renders


def measure_white_balance(base, out, gros_masks):
    archive = base / "portrait-white-balance-choice-a"
    history = checked_json(archive / "results.json", WHITE_BALANCE)
    anchors = checked_json(archive / "exports.json", history["exports"])["13"]
    portraits, hashes = {}, {}
    for family in ("gros", "linus"):
        declared = anchors["outputs"][family]
        shape = tuple(declared["window"]["shape"])
        target = read_export(archive / "inputs" / f"{family}.png", anchors["targets"][family], shape)
        frames = {role: read_export(archive / "13/cases" / family / f"{role}.png", declared[role]["output"], shape)
                  for role in ("window", "wall")}
        folder = out / "author" / family
        candidate, hashes[family] = generate(folder, target, frames)
        masks = gros_masks if family == "gros" else source_areas(target)
        common = common_interior(*frames.values(), *candidate.values())
        coverage = {zone: float(common[mask].mean()) for zone, mask in masks.items()}
        shared = {zone: common & mask for zone, mask in masks.items() if coverage[zone] >= .5}
        original_color = measure_chroma(frames["window"], frames["wall"], shared)
        new_color = measure_chroma(candidate["window"], candidate["wall"], shared)
        endpoint_color = {role: measure_chroma(frames[role], candidate[role], shared) for role in frames}
        readings = {}
        for name, mask in masks.items():
            modes = {}
            for mode, items in (("13", frames), ("order", candidate)):
                drift = np.subtract(items["window"][mask], target[mask], dtype=np.int16) @ LUMA
                delta = np.subtract(items["wall"][mask], items["window"][mask], dtype=np.int16)
                modes[mode] = dict(luma_drift=float(np.median(drift)),
                                   warm_red_blue=float(np.median(delta[:, 0]-delta[:, 2])))
            readings[name] = modes
        portraits[family] = dict(areas=readings, coverage=coverage, common_chroma={"13": original_color, "order": new_color},
                                 chroma_change_by_endpoint=endpoint_color, board=panel(folder / "compare.png", {
            "target": {"original": target}, "13": frames, "order": candidate,
        }))
    return portraits, hashes


def local_edit_control(base, out):
    source = base / "gros-author-tone-switch-v1"
    verified = checked_json(source / "results.json", AUTHOR_TONE)
    regions = frozen_json(Path(__file__).with_name("gros-local-editor-cross-regions.json"), REGIONS)
    compare, hashes = {}, {}
    for subject in ("2", "4"):
        arrays = {}
        for role in ("off", "on"):
            path = source / subject / "target" / f"editor-{role}.png"
            arrays[role], _, info = read(path, False)
            if info["pixels_sha256"] != verified["receipts"][subject]["cases"]["target"]["output_pixels"][role]:
                raise ValueError("Changed local author-edit pixels")
        target = arrays["off"]
        full = finish_spatial(target, arrays["on"], STRENGTH)
        candidate, hashes[subject] = generate(out / "local" / subject, target, {"on": full})
        masks, _ = areas_and_weight(regions[subject], regions["screen"])
        area = masks["cheek_right"]
        known = np.subtract(full[area], target[area], dtype=np.int16) @ LUMA
        actual = np.subtract(candidate["on"][area], target[area], dtype=np.int16) @ LUMA
        projection = float((actual@known)/(known@known))
        cheek_error = float(np.abs(np.subtract(candidate["on"][area], full[area], dtype=np.int16)).mean())
        walls = {wall: float(np.abs(np.subtract(candidate["on"][masks[wall]], full[masks[wall]], dtype=np.int16)
                                  @ LUMA).mean()) for wall in ("screen_left", "screen_right")}
        compare[subject] = dict(projection=projection, wall_luma_added_mae=walls, cheek_rgb_mae=cheek_error,
                                passed=.75 <= projection <= 1.25 and max(walls.values()) <= 3. and cheek_error <= 3.,
                                board=panel(out / "local" / subject / "compare.png", {
                                    "local": {"target": target, "intended": full, "order": candidate["on"]},
                                }))
    return compare, hashes


def run(base, pack, out):
    start = monotonic()
    controls()
    archive = base / "partial-palette-transport-a"
    old = checked_json(archive / "results.json", ORIGINAL_RESULTS)
    history = checked_json(archive / "exports.json", ORIGINAL_EXPORTS)
    tables, registries, _ = read_tables(pack)
    if STRENGTH != .8 or any(registries[look] != old["looks"][look] for look in LOOKS):
        raise ValueError("Frozen development grading changed")
    fixtures, photos, inputs_receipt = inputs(base, history)
    out.mkdir()
    existing, fixed_hashes = comparison_groups(base, out, fixtures, photos, tables)
    authors, authored_hashes = measure_white_balance(base, out, fixtures["gros"][3])
    local, local_hashes = local_edit_control(base, out)
    color_inputs = {"fixed": fixed_hashes, "author": authored_hashes, "local": local_hashes}
    json_to(out / "renders.json", dict(inputs=inputs_receipt, outputs=color_inputs))
    screen = authors["gros"]["areas"]["screen_right"]
    improvement = abs(screen["13"]["luma_drift"]) - abs(screen["order"]["luma_drift"])
    cheeks = [authors["gros"]["areas"][key] for key in ("cheek_left", "cheek_right")]
    cheeks.append(authors["linus"]["areas"]["cheek"])
    cheek_chroma = [authors[family]["common_chroma"]["order"].get(zone, {}).get("signed_red_blue")
                    for family, zone in (("gros", "cheek_left"), ("gros", "cheek_right"), ("linus", "cheek"))]
    gained = sum(row["arms"]["order"] and not row["arms"]["13"] for looks in existing.values() for row in looks.values())
    checks = dict(distribution=max(row["distribution_mae"] for group in color_inputs.values()
                                   for cases in group.values() for row in cases.values()) <= .55,
                  unique_complete_group=gained >= 1,
                  no_new_gros_failure=not any(existing["gros"][look]["lost"] for look in ("golden-hour", "lift-shadows")),
                  milder_white_screen=improvement >= 5.,
                  warmth_preserved=(all(reading is not None and reading > 0 for reading in cheek_chroma)
                                    and all(row["order"]["warm_red_blue"] > 0 and
                                            row["order"]["warm_red_blue"] >= row["13"]["warm_red_blue"] - 1 for row in cheeks)),
                  local=all(record["passed"] for record in local.values()))
    if monotonic() - start > BUDGET:
        raise TimeoutError("Target brightness ordering exceeded its fixed budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(fixed=existing, authored=authors, local=local, checks=checks,
                                      passed=all(checks.values()), script=digest(script),
                                      protocol=digest(script.with_name("target-luminance-order-protocol.md")),
                                      renders=digest(out / "renders.json")))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "pack", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base, args.pack, args.out)
    print(f"Elapsed: {monotonic()-began:.2f} seconds")
