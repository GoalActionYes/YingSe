"""Recalculate REPID gates from saved integer pixels and compare repetitions."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


def json_at(path):
    return json.loads(path.read_bytes())


def hash_at(path):
    return sha256(path.read_bytes()).hexdigest()


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int64)


def check_run(parent, folder):
    report = json_at(folder / "results.json")
    receipt = json_at(folder / "render-receipt.json")
    assert report["receipt"] == hash_at(folder / "render-receipt.json")
    frames = {}
    for key, hashes in receipt["predictions"].items():
        original = rgb(folder / "input" / key / f"{key}_input.png")
        full = folder / "raw" / f"{key}_retouched.png"
        output = folder / f"{key}.png"
        assert (hash_at(full), hash_at(output)) == (hashes["raw"], hashes["blended"])
        frames[key] = rgb(output)
        np.testing.assert_array_equal(frames[key], (original + 4 * rgb(full) + 2) // 5)

    old_scores = json_at(parent / "results.json")["pairs"]
    old_dark, new_dark = 0., 0.
    shadows = {}
    all_checks = []
    for key, row in report["cases"].items():
        path = parent / key
        source, desired, old = (rgb(path / f"{arm}.png") for arm in ("original", "desired", "cubic"))
        new = frames[key]
        dark = source @ [2126, 7152, 722] <= 320_000
        shadows[key] = [float(np.abs((image - desired)[dark]).mean()) for image in (old, new)]
        best = min(old_scores[key]["scores"][arm]["whole"]["mae"] for arm in ("stable-on", "13-on", "half"))
        checks = {"whole_gain": float(np.abs(new - desired).mean()) <= best - .25}
        with np.load(path / "areas.npz") as areas:
            for zone in areas.files:
                mask = areas[zone]
                base = source[mask]
                dst = desired[mask]
                keep = (base >= 1) & (base <= 254)
                endpoints = [np.count_nonzero(keep & ((image[mask] == 0) | (image[mask] == 255))) / base.size
                             for image in (desired, old, new)]
                expected, old_rate, new_rate = endpoints
                previous, changed = max(0, old_rate - expected), max(0, new_rate - expected)
                checks[f"{zone}_endpoint"] = changed <= previous + .005
                np.testing.assert_allclose([previous, changed],
                                           [row["old_excess"][zone], row["new_excess"][zone]])
                target_delta, made_delta = dst - base, new[mask] - base
                mae = np.abs(new[mask] - dst).mean()
                np.testing.assert_allclose(mae, row["scores"]["spatial"][zone]["mae"])
                if zone in ("whole", "face", "pale"):
                    response = (made_delta * target_delta).sum() / (target_delta ** 2).sum() if (
                        np.abs(target_delta).mean() >= 1) else None
                    assert response is None or np.isclose(response, row["scores"]["spatial"][zone]["projection"])
                    checks[f"{zone}_absolute"] = mae <= 3
                    checks[f"{zone}_response"] = response is None or .75 <= response <= 1.25
                    checks[f"{zone}_relative"] = mae <= np.abs(old[mask] - dst).mean() + .25
                if zone == "face" and key.endswith("4639"):
                    old_dark += previous
                    new_dark += changed
        assert checks == row["checks"], key
        all_checks.extend(checks.values())
    for key, zones in report["no_reference_edit"].items():
        path = parent / f"1831-to-{key}"
        source = rgb(path / "original.png")
        with np.load(path / "areas.npz") as areas:
            for zone, row in zones.items():
                error = np.abs(frames[f"identity-{key}"] - source)[areas[zone]].mean()
                np.testing.assert_allclose(error, row["mae"])
                all_checks.append(error <= 3)
    np.testing.assert_allclose([old_dark, new_dark], [report["old_dark_excess"], report["new_dark_excess"]])
    assert report["passed"] == (all(all_checks) and new_dark <= old_dark / 2)
    return frames, report, shadows


def compare(parent, first, repeat):
    outputs, report, shadows = check_run(parent, first)
    remade, other, repeat_shadows = check_run(parent, repeat)
    assert outputs.keys() == remade.keys()
    difference = {key: float(np.abs(image - remade[key]).mean()) for key, image in outputs.items()}
    assert max(difference.values()) <= .05
    assert report["passed"] == other["passed"]
    for key, row in report["cases"].items():
        assert row["checks"] == other["cases"][key]["checks"]
        for zone, excess in row["new_excess"].items():
            assert abs(excess - other["cases"][key]["new_excess"][zone]) <= .001
    print(json.dumps({"repeated_output_mae": difference, "passed": report["passed"],
                      "shadow_mae": shadows, "repeat_shadow_mae": repeat_shadows,
                      "first_sha256": hash_at(first / "results.json"),
                      "repeat_sha256": hash_at(repeat / "results.json")}, indent=2))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("parent", "first", "repeat"):
        parser.add_argument(name, type=Path)
    compare(**vars(parser.parse_args()))
