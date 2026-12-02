"""Recheck frozen inputs, actual exported frames and the originals lookup decisions."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_centered_chroma_quantiles import EXPORT_HASH, INPUT_HASH
from probe_reference_original_library import REPID_RECEIPT, extract_cases
from probe_target_mirror_chroma import checked_json, digest, json_to
from spatial_render import finish_spatial


def read_rgb(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"Changed output: {path}")
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def summary(frame, original, expected, mask):
    expected_delta = expected[mask].astype(np.float64) - original[mask]
    actual_delta = frame[mask].astype(np.float64) - original[mask]
    expected_mae = float(np.abs(expected_delta).mean())
    projection = float((actual_delta * expected_delta).sum() / (expected_delta ** 2).sum()) if expected_mae >= 1 else None
    return float(np.abs(actual_delta - expected_delta).mean()), projection


def verify(base, first, second, out):
    paths = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    assert paths == sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    for path in paths:
        if digest(first / path) != digest(second / path):
            raise ValueError(f"Repeat differs: {path}")

    report = json.loads((first / "results.json").read_bytes())
    receipt = json.loads((first / "render-receipt.json").read_bytes())
    assert receipt["candidates"] == report["render"] and receipt["controls"] == report["controls"]

    repid = base / "repid-replay-c"
    warm = base / "shared-warm-look-shading-bend-a"
    archives = (repid, checked_json(repid / "render-receipt.json", REPID_RECEIPT),
                warm, checked_json(warm / "inputs.json", INPUT_HASH),
                checked_json(warm / "exports.json", EXPORT_HASH))
    routes, counts = {}, 0
    for label, role, original, reference, old, stable in extract_cases(*archives):
        folder = first / label
        rows = report["scores"][label]["scenes"][role]
        record = report["render"][label][role]
        result = read_rgb(folder / f"{role}.png", record["sha256"])
        desired = read_rgb(folder / f"desired-{role}.png", rows["expected_sha256"])
        route = record["decision"]["route"]
        if route in ("fit_rejected", "ambiguous", "missing", "size_mismatch"):
            np.testing.assert_array_equal(result, old)
        if route == "archived_original":
            np.testing.assert_array_equal(result, original)
        if role == "original" or role.endswith("-off"):
            np.testing.assert_array_equal(desired, original)
        if role == "captured-off":
            routes[label] = {"route": route, "compared_to_13": record["change_from_13"]}
        frames = {"13": old, "half": finish_spatial(original, old, .5), "candidate": result}
        if stable is not None:
            frames["1.3"] = stable
        for area, expected_count in report["scores"][label]["coverage"].items():
            with Image.open(folder / f"area-{area}.png") as image:
                mask = np.array(image.convert("L")) > 0
            assert int(mask.sum()) == expected_count
            for arm, frame in frames.items():
                recorded = rows["metrics"][arm][area]
                if expected_count < 256:
                    assert not recorded["available"]
                    continue
                error, response = summary(frame, original, desired, mask)
                np.testing.assert_allclose(recorded["mae"], error, rtol=0, atol=1e-12)
                if response is None:
                    assert recorded["projection"] is None
                else:
                    np.testing.assert_allclose(recorded["projection"], response, rtol=0, atol=1e-12)
                counts += 1
    measured = {
        "artifacts": len(paths), "region_metrics": counts, "relight_routes": routes,
        "report_sha256": digest(first / "results.json"),
    }
    json_to(out, measured)
    print(json.dumps(measured, ensure_ascii=False))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second, args.output)
