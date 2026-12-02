"""Recheck deterministic replay assets, independent scoring, and fallback frames."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_certified_library_look import PREVIOUS, checked_receipts, inputs
from probe_paired_look_basis import CERTIFIED, LUTBENCH, LUT_RECEIPT, grade, lutbench_inputs
from probe_target_mirror_chroma import checked_json, digest, json_to
from verify_reference_original_library import read_rgb, summary


def score(frame, original, desired, masks, recorded, minimum):
    count = 0
    for zone, mask in masks.items():
        row = recorded[zone]
        if np.count_nonzero(mask) < minimum:
            assert not row["available"]
            continue
        error, response = summary(frame, original, desired, mask)
        np.testing.assert_allclose(row["mae"], error, atol=1e-12, rtol=0.)
        if response is None:
            assert row["projection"] is None
        else:
            np.testing.assert_allclose(row["projection"], response, atol=1e-12, rtol=0.)
        count += 1
    return count


def validate_route(frame, fallback, original, receipt):
    route = receipt["decision"]["route"]
    assert receipt["fallback_equal"] == bool(np.array_equal(frame, fallback))
    if route in ("identity", "same_image"):
        np.testing.assert_array_equal(frame, original)
    elif route == "basis_replay":
        detail = receipt["decision"]
        assert detail["holdout_mae"] <= 3
        assert 0 <= detail["weight_sum"] <= 1.000001
        assert "golden-hour" not in detail["weights"]
        assert all(item > 0 for item in detail["weights"].values())
        assert abs(sum(detail["weights"].values()) - detail["weight_sum"]) < 1e-5
    else:
        np.testing.assert_array_equal(frame, fallback)
    return route


def verify(base, first, second, output):
    paths = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    assert paths == sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    for path in paths:
        if digest(first / path) != digest(second / path):
            raise ValueError(f"Non-reproducible artifact: {path}")
    archived = base / "reference-original-library-a"
    latest = base / "certified-library-look-a"
    prior = checked_json(archived / "results.json", PREVIOUS)
    current = checked_json(latest / "results.json", CERTIFIED)
    results = json.loads((first / "results.json").read_bytes())
    receipt = json.loads((first / "render-receipt.json").read_bytes())
    measured = 0
    rerenders = 0
    controls = {}
    for label, role, target, reference, _, _, path in inputs(checked_receipts(base)):
        row = receipt["controlled"][label][role]
        frame = read_rgb(first / label / f"{role}.png", row["sha256"])
        expected_hash = prior["scores"][label]["scenes"][role]["expected_sha256"]
        expected = read_rgb(archived / label / f"desired-{role}.png", expected_hash)
        if role == "base-on":
            fallback = read_rgb(archived / label / f"{role}.png", prior["render"][label][role]["sha256"])
        else:
            fallback = read_rgb(latest / label / f"{role}.png", current["decisions"][label][role]["candidate_sha256"])
        route = validate_route(frame, fallback, target, row)
        rerenders += route == "basis_replay"
        if role == "captured-off":
            assert route == results["relights"][label]
        if label == "gros-png" and role == "base-on":
            expected_source = base / "shared-warm-look-shading-bend-a/inputs/gros/png/base-off.png"
            original = read_rgb(expected_source, digest(expected_source))
            for name, library, ref, expected_frame in (
                ("same_image", {}, target, target),
                ("missing_original", {}, reference, fallback),
                ("ambiguous_original", {"one": original, "two": original.copy()}, reference, fallback),
            ):
                guarded, decision = grade(target, ref, library, path, None, fallback)
                np.testing.assert_array_equal(guarded, expected_frame)
                controls[name] = decision["route"]
        areas = {}
        for zone in prior["scores"][label]["coverage"]:
            path = archived / label / f"area-{zone}.png"
            areas[zone] = read_rgb(path, digest(path))[..., 0] > 0
        measured += score(frame, target, expected, areas, results["controlled"][label][role]["metrics"]["candidate"], 256)

    gallery = base / "lutbench-published-look-run-a"
    items = checked_json(gallery / "results.json", LUTBENCH)
    exports = checked_json(gallery / "render-receipt.json", LUT_RECEIPT)
    for label, target, _, _, fallback in lutbench_inputs(gallery, items, exports):
        row = receipt["published"][label]
        frame = read_rgb(first / f"{label}.png", row["sha256"])
        name, phase = label.split("-")
        authored = read_rgb(gallery / "input" / f"{label}.png", items["crops"][name][phase])
        expected = ((target.astype(np.uint16) + 4 * authored.astype(np.uint16) + 2) // 5).astype(np.uint8)
        rerenders += validate_route(frame, fallback, target, row) == "basis_replay"
        with np.load(gallery / label / "regions.npz", allow_pickle=False) as masks:
            measured += score(frame, target, expected, masks, results["published"][label]["metrics"], 64)
    audit = {"reproduced_artifacts": len(paths), "scores_checked": measured, "basis_renders": rerenders,
             "results_sha256": digest(first / "results.json"), "controls": controls}
    json_to(output, audit)
    print(json.dumps(audit))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for label in ("base", "first", "second", "output"):
        parser.add_argument(label, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second, args.output)
