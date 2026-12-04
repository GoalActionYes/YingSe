"""Measure how well 64 paired RGB measurements recover authored reference edits."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


SAMPLES = 64


def by_color(original, eligible):
    values = original.reshape(-1, 3)[eligible].astype(np.int32)
    first = np.argmin(np.square(values - values.mean(axis=0)).sum(axis=1))
    nearest = np.full(len(values), np.iinfo(np.int32).max)
    selected = []
    cursor = first
    for _ in range(SAMPLES):
        if nearest[cursor] == 0:
            raise ValueError("Too few distinct colors in the reference")
        selected.append(cursor)
        distances = np.square(values - values[cursor]).sum(axis=1)
        np.minimum(nearest, distances, out=nearest)
        cursor = np.argmax(nearest)
    return eligible[selected]


def fit(before, after, train, points, target):
    if points is None:
        colors = (before, after)
        mask = train.ravel()
    else:
        colors = tuple(image.reshape(-1, 3)[points] for image in (before, after))
        mask = np.ones(len(points), dtype=bool)
    coefficients = learn(*colors, mask)
    if coefficients is None:
        return target, {"accepted": False, "reason": "rank", "sample_count": int(mask.sum())}
    mapping = cubic_mapping(coefficients)
    error = np.abs(apply_mapping(before, mapping, 1).astype(np.int16) - after)[~train]
    mae = float(error.mean())
    return finish_spatial(target, apply_mapping(target, mapping, 1), STRENGTH), {
        "accepted": mae <= 3, "sample_count": int(mask.sum()), "held_mae": mae,
        "held_pixels": int((~train).sum()),
    }


def run(base, output, reverse):
    references = dict(reference_pairs(base))
    all_cases = list(cohort(base))
    output.mkdir()
    cases, pictures = {}, {}
    for name, original, edited, baseline, regions, known_pair in all_cases[::(-1 if reverse else 1)]:
        before = references[name]["unchanged"]
        yy, xx = np.indices(before.shape[:2])
        train = (xx // 16 + yy // 16) % 2 == 0
        eligible = np.flatnonzero(train)
        chosen = {
            "spatial64": eligible[np.linspace(0, len(eligible), SAMPLES, endpoint=False, dtype=int)],
            "colors64": by_color(before, eligible),
        }
        for sample in chosen.values():
            if len(np.unique(sample)) != SAMPLES or not train.ravel()[sample].all():
                raise ValueError("Invalid training sample")
        case = {}
        for phase, after in references[name].items():
            target = original if phase == "unchanged" else finish_spatial(original, edited, STRENGTH)
            rendered = {method: fit(before, after, train, points, original)
                        for method, points in {"full": None, **chosen}.items()}
            archived = original if phase == "unchanged" else known_pair
            np.testing.assert_array_equal(rendered["full"][0], archived)
            frames = {"13": baseline[phase], **{arm: item[0] for arm, item in rendered.items()}}
            scores = {arm: {zone: measure(frame, original, target, area) for zone, area in regions.items()}
                      for arm, frame in frames.items()}
            hashes = {arm: save(output / f"{name}-{phase}-{arm}.png", frame) for arm, frame in frames.items()}
            passes = {arm: passed_image(score) and (arm not in rendered or rendered[arm][1]["accepted"])
                      for arm, score in scores.items()}
            case[phase] = {"passed": passes, "reference_fit": {arm: info for arm, (_, info) in rendered.items()},
                           "scores": scores, "png_sha256": hashes}
            pictures[f"{name} {phase}"] = {**frames, "desired": target}
        cases[name] = case
    cases = dict(sorted(cases.items()))
    json_to(output / "evidence.json", {"strength": STRENGTH, "samples": SAMPLES,
                                     "manifests": MANIFESTS, "cases": cases,
                                     "board_sha256": panel(output / "compare.png", dict(sorted(pictures.items())))})
    for name, case in cases.items():
        print(name, {phase: value["passed"] for phase, value in case.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
