"""Compare repeated artifacts and independently score the exported RGB PNGs."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def png(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.mode != "RGB":
            raise ValueError(f"Expected an RGB PNG: {path}")
        return np.asarray(image, dtype=np.int64)


def artifact_paths(root, result, receipt):
    paths = {"reference-inputs.png"}
    for target, cases in receipt["outputs"].items():
        comparison = f"target-{target}-compare.png"
        assert result["comparisons"][target] == checksum(root / comparison)
        paths.add(comparison)
        paths.update(f"bench/cases/{target}/{role}.png" for role in cases)
    paths.update(f"bench/identity-{name}.png" for name in receipt["identities"])
    paths.update(f"resized/{path.name}" for path in (root / "resized").glob("*.png"))
    assert result["reference_panel"] == checksum(root / "reference-inputs.png")
    assert result["render_receipt"] == checksum(root / "render-receipt.json")
    return paths


def scores(root, archive, report, receipt):
    counts = {"outputs": 0, "same_image": 0, "mae_values": 0, "projections": 0}
    for target, cases in receipt["outputs"].items():
        source = archive / "inputs" / f"{target}-original.png"
        identity = root / "bench" / f"identity-{receipt['targets'][target]}.png"
        np.testing.assert_array_equal(png(source), png(identity))
        assert report["scores"][target]["same_image"]
        counts["same_image"] += 1
        frames = {}
        for name, row in cases.items():
            path = root / "bench" / "cases" / target / f"{name}.png"
            assert checksum(path) == row["output"]
            frames[name] = png(path)
            counts["outputs"] += 1
        with np.load(archive / f"1831-to-{target}" / "areas.npz") as masks:
            for platform, case in report["scores"][target]["platforms"].items():
                for state, regions in case["rgb8_mae"].items():
                    prev, actual, resized = (frames[f"{prefix}-{state}"]
                                             for prefix in ("PRE", platform, f"resize-{platform}"))
                    differences = [np.abs(left - right) for left, right in
                                   ((actual, prev), (resized, prev), (actual, resized))]
                    for name, reported in regions.items():
                        area = masks[name]
                        actual_maes = [abs_diff[area].sum() / (3 * np.count_nonzero(area))
                                       for abs_diff in differences]
                        keys = ("native_to_pre", "resized_to_pre", "native_to_resized")
                        np.testing.assert_allclose(actual_maes, [reported[metric] for metric in keys])
                        counts["mae_values"] += 3
                        if state == "base":
                            continue
                        before = (prev - frames["PRE-base"])[area]
                        response = (actual - frames[f"{platform}-base"])[area]
                        stored = case["style_response"][state][name]
                        np.testing.assert_allclose(np.abs(before).mean(), stored["pre_effect_mae"])
                        if stored["response_projection"] is not None:
                            np.testing.assert_allclose((before * response).sum() / (before ** 2).sum(),
                                                       stored["response_projection"])
                            counts["projections"] += 1
    return counts


def verify(archive, first, repeat):
    roots = (first, repeat)
    first_result, repeat_result = (json.loads((root / "results.json").read_bytes()) for root in roots)
    first_receipt, repeat_receipt = (json.loads((root / "render-receipt.json").read_bytes()) for root in roots)
    paths = artifact_paths(first, first_result, first_receipt)
    assert paths == artifact_paths(repeat, repeat_result, repeat_receipt)
    assert all(checksum(first / file) == checksum(repeat / file) for file in paths)
    assert first_receipt == repeat_receipt
    assert {**first_result, "render_receipt": None} == {**repeat_result, "render_receipt": None}
    counts = scores(first, archive, first_result, first_receipt)
    print(json.dumps(dict(counts, matching_pngs=len(paths),
                          report_sha256=checksum(first / "results.json"),
                          repeat_report_sha256=checksum(repeat / "results.json")), indent=2))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("archive", "first", "repeat"):
        parser.add_argument(arg, type=Path)
    verify(**vars(parser.parse_args()))
