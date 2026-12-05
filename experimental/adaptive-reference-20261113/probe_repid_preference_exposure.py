"""Gate previously rendered exposure alternatives with an external human-preference prior."""

from argparse import ArgumentParser
import csv
from hashlib import file_digest
from itertools import combinations_with_replacement
import json
from pathlib import Path
from shutil import copyfile
from time import monotonic

import cv2
import numpy as np
from PIL import Image

from probe_exposure_residual_selection import author_check, checks
from probe_paired_style_axis_control import CONTROL, look_at
from probe_paired_style_response import EXPORTS, REGIONS, grade, read_photo
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS


TRAIN_SHA = "6cec5d80fcbffca18d6953d358ee73c1b3eb2b6c192c906f7863cc6e326b5c1e"
TEST_SHA = "77d0fbc03ddba677ee79ca38778e333ed948a5a1196c4ebbd5aef5f9a56c1d4e"
PARENT_SHA = "800afcf50b9b834154cdf95810681e9f896df504083811927820c190c06fcb56"
FEATURES = ("hue", "std", "chroma_u", "chroma_v", "lightness", "saturation")
PRODUCT_ARMS = ("zero", "luminance")
THRESHOLD = .65
PENALTY = .01


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def tables(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected dataset file: {path.name}")
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ids = {row["name"] for row in rows}
    labels = np.array([float(row["mos"]) for row in rows])
    pairs = [np.array([[float(row[f"{field}_{side}"]) for field in FEATURES] for row in rows])
             for side in ("left", "right")]
    if not all(np.isfinite(x).all() for x in (*pairs, labels)):
        raise ValueError("Nonfinite REPID values")
    if np.any((labels < 0) | (labels > 1)):
        raise ValueError("Invalid labels")
    return ids, pairs, labels


class Preference:
    def __init__(self, train, labels):
        members = np.concatenate(train)
        self.mean = members.mean(axis=0)
        self.scale = members.std(axis=0)
        self.quadratic = list(combinations_with_replacement(range(len(FEATURES)), 2))
        features = self.design(train[0]) - self.design(train[1])
        count = len(labels)
        normal = features.T @ features / count + PENALTY * np.eye(features.shape[1])
        self.weights = np.linalg.solve(normal, features.T @ (labels - .5) / count)

    def design(self, raw):
        x = (raw - self.mean) / self.scale
        products = np.stack([x[..., left] * x[..., right] for left, right in self.quadratic], axis=-1)
        return np.concatenate((x, products), axis=-1)

    def score(self, left, right):
        return np.clip(.5 + (self.design(left) - self.design(right)) @ self.weights, 0, 1)


def evaluate_test(model, pairs, labels):
    left, right = pairs
    scores = model.score(left, right)
    np.testing.assert_allclose(scores + model.score(right, left), 1, atol=1e-14)
    distinct = labels != .5
    strong = np.abs(labels - .5) >= THRESHOLD - .5
    bright = left[:, 4] - right[:, 4]
    correct = ((scores > .5) == (labels > .5)) & (scores != .5)
    bright_correct = ((bright > 0) == (labels > .5)) & (bright != 0)
    confident = np.abs(scores - .5) >= THRESHOLD - .5
    return dict(
        rows=len(labels), tied=int((~distinct).sum()), decisive=int(strong.sum()),
        accuracy_all_nontied=float(correct[distinct].mean()),
        strong_accuracy=float(correct[strong].mean()),
        brighter_strong_accuracy=float(bright_correct[strong].mean()),
        confident=int(confident.sum()),
        confident_coverage=float(confident.mean()),
        confident_nontied_accuracy=float(correct[confident & distinct].mean()) if (confident & distinct).any() else None,
    )


def stats(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    yuv = cv2.cvtColor(rgb, cv2.COLOR_RGB2YUV)
    return np.array([hsv[..., 0].mean(), gray.std(), yuv[..., 1].mean(),
                     yuv[..., 2].mean(), hsv[..., 2].mean(), hsv[..., 1].mean()])


def pixels(path):
    with Image.open(path) as im:
        return np.array(im.convert("RGB"))


def choose(model, paths, hashes, out):
    old, selected = {}, {}
    out.mkdir(parents=True)
    decisions = {}
    for key, options in sorted(paths.items()):
        for arm, source in options.items():
            if digest(source) != hashes[key][arm]:
                raise ValueError(f"Frozen output changed: {source}")
        zero, lum = (pixels(options[arm]) for arm in PRODUCT_ARMS)
        same = hashes[key]["zero"] == hashes[key]["luminance"]
        score = float(model.score(stats(zero), stats(lum))) if not same else .5
        choice = "zero" if not same and score >= THRESHOLD else "luminance"
        path = out / f"{key}.png"
        copyfile(options[choice], path)
        output_hash = digest(path)
        if output_hash != hashes[key][choice]:
            raise ValueError(f"Choice not reproduced: {path}")
        selected[key] = zero if choice == "zero" else lum
        old[key] = lum
        decisions[key] = dict(arm=choice, zero_preference=score, identical=same, sha256=output_hash)
    return selected, old, decisions


def path_table(root, cases, is_authored):
    if is_authored:
        hashes = cases
    else:
        hashes = {f"{case}-{role}": identities for case, states in cases.items()
                  for role, identities in states.items()}
    return {stem: {arm: root / arm / f"{stem}.png" for arm in PRODUCT_ARMS} for stem in hashes}, hashes


def grades(flat):
    frames = {}
    for key, values in sorted(flat.items()):
        name, role = key.rsplit("-", 1)
        frames.setdefault(name, {})[role] = values
    return frames


def measure_product(model, base, out, reverse):
    source = base / "exposure-residual-selection-20261205-a"
    previous = json_from(source / "results.json", PARENT_SHA)
    bounds = json_from(BOUNDS, REGIONS)
    target_ids = json_from(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    result, author, decisions = {}, {}, {}
    for name, records in sorted(previous["exports"].items(), reverse=reverse):
        original = read_photo(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", target_ids[name])
        assert float(model.score(stats(original), stats(original))) == .5
        same = source / name / "same.png"
        np.testing.assert_array_equal(original, pixels(same))
        result[name], author[name], decisions[name] = {}, {}, {}
        for group, cases in sorted(records.items(), reverse=reverse):
            authored = group in ("warmth", "exposure")
            paths, hashes = path_table(source / name / group, cases, authored)
            new, old, decisions[name][group] = choose(model, paths, hashes, out / name / group)
            if authored:
                zones = ("cheek",) if name == "linus" else ("cheek_left", "cheek_right")
                author[name][group] = author_check(new, name, group, zones, bounds)
                continue
            record = previous["results"][name][group]
            zones = tuple(record["scores"]["luminance"])
            params = CONTROL["gros" if group == "gros" else "clemons"]
            expected = {key: grade(original, value) for key, value in params.items()}
            def evaluate(frames):
                organized = grades(frames)
                return {zone: look_at(organized, expected, original, name, zone, bounds) for zone in zones}
            control = evaluate(old)
            if control != record["scores"]["luminance"]:
                raise ValueError(f"Historical score changed: {name}/{group}")
            scores = evaluate(new)
            flags, baseline = checks(scores), checks(control)
            lost = sorted(key for key in flags if baseline[key] and not flags[key])
            result[name][group] = dict(passed=all(value["passed"] for value in scores.values()),
                                       scores=scores, lost_luminance_checks=lost)
    return result, author, decisions, previous


def main(args):
    start = monotonic()
    cv2.setNumThreads(1)
    train_ids, train, labels = tables(args.assets / "train_processed_markup.csv", TRAIN_SHA)
    test_ids, test, test_labels = tables(args.assets / "test_processed_markup.csv", TEST_SHA)
    if train_ids & test_ids:
        raise ValueError("Shared filenames between the published splits")
    model = Preference(train, labels)
    benchmark = evaluate_test(model, test, test_labels)
    args.output.mkdir()
    result, author, decisions, previous = measure_product(model, args.base, args.output, args.reverse)
    controlled_passed = sum(row["passed"] for groups in result.values() for row in groups.values())
    author_passed = sum(all(row["passed"] for row in entry.values()) for groups in author.values()
                        for entry in groups.values())
    lost = sum(len(row["lost_luminance_checks"]) for groups in result.values() for row in groups.values())
    count = sum(len(group) for sets in decisions.values() for group in sets.values())
    switch = sum(row["arm"] == "zero" for sets in decisions.values() for group in sets.values()
                 for row in group.values())
    assert count == 66, count
    benchmark_passed = (benchmark["strong_accuracy"] - benchmark["brighter_strong_accuracy"] >= .05
                        and benchmark["confident_coverage"] >= .15)
    advance = (benchmark_passed and controlled_passed >= 4 and result["linus"]["gros"]["passed"]
               and author_passed == 4 and lost == 0)
    report = dict(train_sha256=TRAIN_SHA, test_sha256=TEST_SHA, source_sha256=PARENT_SHA,
                  train_count=len(labels), train_scenes=len(train_ids), test_scenes=len(test_ids),
                  train_normalization=dict(mean=model.mean.tolist(), scale=model.scale.tolist()),
                  weights=model.weights.tolist(), feature_names=list(FEATURES), benchmark=benchmark,
                  benchmark_gate=benchmark_passed, case_gate=controlled_passed,
                  author_gate=author_passed, lost_luminance_checks=lost,
                  candidate_zero_switches=switch, cases=result, authors=author, decisions=decisions,
                  old_gates=previous["through_gate"], old_author_gates=previous["authors_through_gate"],
                  advance=advance)
    path = args.output / "results.json"
    path.write_bytes((json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode())
    elapsed = monotonic() - start
    print(f"switches={switch}, controlled={controlled_passed}/5, author={author_passed}/4, "
          f"lost={lost}, benchmark={benchmark_passed}, advance={advance}, seconds={elapsed:.2f}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    main(parser.parse_args())
