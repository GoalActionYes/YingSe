"""Verify the target-light comparison from native PNG files, independent of the scorer."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def read_png(path, checksum=None):
    if checksum is not None and digest(path) != checksum:
        raise ValueError(f"Unexpected PNG bytes: {path}")
    with Image.open(path) as file:
        return np.asarray(file)


def compare_runs(first, second):
    paths = sorted(p.relative_to(first) for p in first.rglob("*.png")
                   if "session" not in p.relative_to(first).parts)
    other = sorted(p.relative_to(second) for p in second.rglob("*.png")
                   if "session" not in p.relative_to(second).parts)
    if paths != other or any(digest(first/p) != digest(second/p) for p in paths):
        raise ValueError("Run images differ")
    for name in ("inputs.json", "exports.json", "replays.json", "results.json"):
        before, after = load(first/name), load(second/name)
        if name == "results.json":
            # Content is equal after removing byte-level hashes of order-dependent receipts.
            before.pop("receipts")
            after.pop("receipts")
        if before != after:
            raise ValueError("Semantic receipts differ: " + name)
    return len(paths)


def measure(original, expected, off, on):
    signal = expected - original
    response = on - off
    square = np.dot(signal.ravel(), signal.ravel())
    return {
        "projection": float(np.dot(signal.ravel(), response.ravel()) / square) if square else None,
        "response_mae": float(np.abs(response - signal).mean()),
        "off_matches_original_mae": float(np.abs(off - original).mean()),
        "on_matches_authored_mae": float(np.abs(on - expected).mean()),
        "original_matches_authored_mae": float(np.abs(signal).mean()),
    }


def assert_close(actual, expected, label):
    if actual is None and expected is None:
        return
    if actual is None or expected is None or not np.allclose(actual, expected, atol=1e-12, rtol=0):
        raise ValueError(f"Verification mismatch at {label}")


def verify(root):
    receipts = {name: load(root/f"{name}.json") for name in ("inputs", "exports", "replays", "results")}
    result = receipts["results"]
    for name, expected in result["receipts"].items():
        if digest(root/f"{name}.json") != expected:
            raise ValueError(f"Changed prerequisite receipt: {name}")
    verified, error_vectors = 0, {}
    for case, case_result in result["cases"].items():
        family, target = case.split("/")
        source_root = root/"input"/family
        row = receipts["inputs"][family]
        ident = row["target"][target]["png"]
        original = read_png(source_root/f"{target}.png", ident)
        control = read_png(root/"normal"/f"identity-{ident}.png", receipts["exports"]["identities"][ident])
        if not np.array_equal(original, control):
            raise ValueError("Identity control fails")
        expected = read_png(root/"offline"/case/"expected.png", case_result["expected"])
        regions = {
            name: read_png(source_root/f"region-{name}.png", checksum) == 255
            for name, checksum in row["regions"].items()
        }
        error_vectors[case] = {}
        for arm, arm_result in case_result["scores"].items():
            if not arm_result["complete"]:
                continue
            arm_frames = {}
            for role, info in receipts["exports"]["outputs"][case].items():
                if arm == "13":
                    if info["reference"] != row["reference"][role]:
                        raise ValueError("Unexpected reference for actual workbench export")
                    path = root/"normal"/"cases"/case/f"{role}.png"
                    checksum = info["output"]
                else:
                    path = root/"offline"/case/f"{arm}-{role}.png"
                    checksum = receipts["replays"][case][role][arm]
                arm_frames[role] = read_png(path, checksum)
            vectors = {}
            error_vectors[case][arm] = vectors
            for zone, mask in regions.items():
                if mask.shape != original.shape[:2] or int(mask.sum()) < 256:
                    raise ValueError(f"Invalid frozen region {zone}")
                base, truth = original[mask].astype(float), expected[mask].astype(float)
                saved = arm_result["areas"][zone]
                vectors[zone] = {}
                for lamp in ("base", "captured"):
                    off, on = (arm_frames[f"{lamp}-{state}"][mask].astype(float) for state in ("off", "on"))
                    for name, value in measure(base, truth, off, on).items():
                        assert_close(value, saved["lights"][lamp][name], f"{case}:{arm}:{zone}:{lamp}:{name}")
                        verified += 1
                    for state, frame, expected_frame in (("off", off, base), ("on", on, truth)):
                        role = f"{lamp}-{state}"
                        vector = (frame - expected_frame).mean(axis=0)
                        assert_close(vector, saved["mean_signed_error"][role], f"{case}:{arm}:{zone}:{role}")
                        vectors[zone][role] = vector
    for family, arms in result["comparisons"].items():
        first, second = (error_vectors[f"{family}/{state}"] for state in ("target-base", "target-relit"))
        for arm, row in arms.items():
            if not row["complete"]:
                continue
            for zone, values in row["target_light_mae"].items():
                for role, value in values.items():
                    actual = float(np.abs(second[arm][zone][role] - first[arm][zone][role]).mean())
                    assert_close(actual, value, f"{family}:{arm}:{zone}:{role}")
                    verified += 1
    return verified


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    options = parser.parse_args()
    count = compare_runs(options.first, options.second)
    checks = verify(options.first)
    if verify(options.second) != checks:
        raise ValueError("Measurement counts differ between runs")
    print(f"{count} matching PNG files; {checks} independently verified measurements")
