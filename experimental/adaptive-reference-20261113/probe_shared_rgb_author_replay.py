"""Separate missing colour support from a shared-map conflict on authored grades."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_leniwiec_single_mapper import score as film_scores
from probe_log_affine_colour_replay import FILMIC_SHA, film_cases
from probe_lumiere_grain_color_bound import lower_bound, median_table, pack
from probe_lutbench_shared_look_coverage import measure
from probe_shared_look_rgb_bound import direct_controls, jointly_optimal, mae
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("shared-rgb-author-replay-protocol.md")
BUDGET_SECONDS = 180


def shared_table(before, after):
    keys = pack(before)
    rows, columns = np.indices(keys.shape)
    first = (rows // 16 + columns // 16) % 2 == 0
    grade = finish_spatial(before, after, STRENGTH)
    colors, _, counts, medians = median_table(keys.ravel(), grade.reshape(-1, 3))
    supported = (counts >= 4) & np.isin(colors, keys[first]) & np.isin(colors, keys[~first])
    return colors[supported], medians[supported], keys, grade


def replay(reference, before, baseline):
    first, last = (reference[key] for key in ("unchanged", "authored"))
    colors, medians, source_keys, source_grade = shared_table(first, last)
    keys = pack(before)
    index = np.searchsorted(colors, keys)
    if not len(colors):
        return baseline.copy(), np.zeros(keys.shape, bool), source_keys, source_grade
    bounded = np.minimum(index, len(colors) - 1)
    present = (index < len(colors)) & (colors[bounded] == keys)
    result = baseline.copy()
    result[present] = medians[index[present]]
    return result, present, source_keys, source_grade


def region_explanation(source_keys, source_grade, target_keys, target_grade, candidate, baseline, supported):
    coverage = float(np.mean(supported)) if len(supported) else 0.
    matched_keys = target_keys[supported]
    count = int(supported.sum())
    if not count:
        return dict(pixels=len(target_keys), supported=count, coverage=coverage, conflict=False)
    match = np.unique(matched_keys)
    ref_support = np.isin(source_keys, match)
    a = source_keys[ref_support]
    b = matched_keys
    first, second = source_grade[ref_support], target_grade[supported]
    independent_ref = lower_bound(a, first)[0]["full_mae"]
    independent_target = lower_bound(b, second)[0]["full_mae"]
    both_first, both_second = jointly_optimal(a, first, b, second)
    separate = (independent_ref + independent_target) / 2
    joint = (mae(both_first, first) + mae(both_second, second)) / 2
    if joint < separate - 1e-9:
        raise ValueError("Joint map fell below independent lower bound")
    direct = mae(candidate[supported], second)
    excess = joint - separate
    return dict(pixels=len(target_keys), supported=count, coverage=coverage, common_keys=len(match),
                ref_pixels=len(a), candidate_mae=direct, cubic_mae=mae(baseline[supported], second),
                reference_lower_bound=independent_ref, target_lower_bound=independent_target,
                shared_lower_bound=joint, shared_excess=excess,
                conflict=coverage >= .20 and direct > 3 and excess >= 1)


def controls():
    direct_controls()
    before = np.tile(np.array([42, 78, 126], np.uint8), (32, 32, 1))
    before[:16, :16] = [10, 70, 160]
    reference = {"unchanged": before, "authored": np.minimum(before.astype(int) + 10, 255).astype(np.uint8)}
    target = np.roll(before, 18, 0)
    expected = finish_spatial(target, np.minimum(target.astype(int) + 10, 255).astype(np.uint8), STRENGTH)
    candidate, matched, keys, first_grade = replay(reference, target, expected)
    assert 0 < matched.sum() < matched.size
    np.testing.assert_array_equal(candidate, expected)
    parameters = (keys, first_grade, pack(target).ravel(), expected.reshape(-1, 3),
                  candidate.reshape(-1, 3), expected.reshape(-1, 3), matched.ravel())
    shared = region_explanation(*parameters)
    assert shared["shared_lower_bound"] == 0 and shared["candidate_mae"] == 0
    drifted = np.minimum(expected.astype(int) + 12, 255).astype(np.uint8)
    conflict = region_explanation(keys, first_grade, pack(target).ravel(), drifted.reshape(-1, 3),
                                  candidate.reshape(-1, 3), expected.reshape(-1, 3), matched.ravel())
    assert conflict["shared_excess"] == 6 and conflict["target_lower_bound"] == 0 and conflict["conflict"]
    return dict(fixed_global=shared, different_scene_grade=conflict)


def score_frame(name, original, expected, frame, areas):
    if name.startswith("film-"):
        score = film_scores(original, expected, {"off": original, "on": frame}, areas, True)
        return dict(regions=score["metrics"]["on"], passed=score["passed"])
    regions = {area: measure(frame, original, expected, mask) for area, mask in areas.items()}
    return dict(regions=regions, passed=passed_image(regions))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(base, out, reverse):
    started = monotonic()
    check = controls()
    refs = dict(reference_pairs(base))
    cases = [(name, original, wanted, refs[name], areas, existing)
             for name, original, wanted, _, areas, existing in cohort(base)]
    cases.extend(film_cases(base))
    if reverse:
        cases.reverse()
    out.mkdir()
    receipts, prepared = {}, {}
    for name, target, _, reference, _, baseline in cases:
        image, support, keys, grades = replay(reference, target, baseline)
        identity, _, _, _ = replay({"unchanged": reference["unchanged"], "authored": reference["unchanged"]},
                                   target, target)
        np.testing.assert_array_equal(identity, target)
        if not np.array_equal(baseline[~support], image[~support]):
            raise ValueError("Unmatched colours changed")
        receipts[name] = {role: save(out / f"{name}-{role}.png", value)
                          for role, value in (("exact-on", image), ("exact-off", identity))}
        prepared[name] = support, keys, grades
    write_json(out / "predictions.json", receipts)

    results, boards = {}, {}
    for name, target, edited, _, areas, baseline in cases:
        rendered = checked_rgb(out / f"{name}-exact-on.png", receipts[name]["exact-on"])
        expected = finish_spatial(target, edited, STRENGTH)
        support, source_keys, source_grade = prepared.pop(name)
        keys = pack(target)
        explanations = {}
        for area, mask in areas.items():
            explanations[area] = region_explanation(source_keys, source_grade, keys[mask], expected[mask],
                                                    rendered[mask], baseline[mask], support[mask])
        previous = score_frame(name, target, expected, baseline, areas)
        exact = score_frame(name, target, expected, rendered, areas)
        results[name] = dict(previous=previous, exact=exact, regions=explanations,
                             changed_pixels=int(np.count_nonzero(np.any(rendered != baseline, axis=-1))))
        boards[name] = {"target": target, "cubic replay": baseline, "shared colours": rendered, "expected": expected}
        print(name, {area: (round(row["coverage"], 3), row["conflict"]) for area, row in explanations.items()},
              previous["passed"], exact["passed"], flush=True)
        if monotonic() - started >= BUDGET_SECONDS:
            raise TimeoutError("The prescribed run budget elapsed")

    retained = sum(case["previous"]["passed"] and case["exact"]["passed"] for case in results.values())
    improved_film = sum(row["exact"]["passed"] and not row["previous"]["passed"]
                        for name, row in results.items() if name.startswith("film-"))
    write_json(out / "results.json", dict(source=digest(Path(__file__)), checkpoint=CHECKPOINT,
                                          protocol=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                                          manifests=MANIFESTS, filmic_sha256=FILMIC_SHA, strength=STRENGTH,
                                          controls=check, cases=results, retained_positive=retained,
                                          improved_film=improved_film,
                                          continuation=retained == 4 and improved_film >= 1,
                                          predictions=digest(out / "predictions.json"),
                                          board=panel(out / "compare.png", dict(sorted(boards.items())))))
    print(f"{retained}/4 retained, {improved_film}/2 Film Stock improved, {monotonic()-started:.2f}s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
