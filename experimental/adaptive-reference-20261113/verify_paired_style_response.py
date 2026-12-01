"""Recompute the rendered RGB8 output from a per-channel LUT and audit the archived report."""

from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from probe_paired_style_response import EXPORTS, REGIONS
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, rgb, strength_mix


def independent_grade(source, controls):
    if controls is None or not any(controls):
        return source
    warmth, exposure = controls
    points = np.arange(256) / 255
    light = np.where(points > .04045, ((points + .055) / 1.055) ** 2.4, points / 12.92)
    scaled = np.minimum(1., light[:, None] * np.exp([exposure, exposure, exposure - warmth]))
    srgb = np.where(scaled <= .0031308, scaled * 12.92, 1.055 * scaled ** (1 / 2.4) - .055)
    table = np.rint(srgb * 255).astype(np.int32)
    out = np.stack([table[source[..., index], index] for index in range(3)], axis=-1)
    return np.rint((source.astype(np.float32) / 255 * .2 + out.astype(np.float32) / 255 * .8) * 255).astype(np.int32)


def verify(base, first, second):
    identity = fingerprint(first)
    assert identity == fingerprint(second)
    report = json.loads((first / "results.json").read_bytes())
    receipts = json_from(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    bounds = json_from(BOUNDS, REGIONS)
    checked = 0
    for target, results in report["rendered"].items():
        original = rgb(base / "portrait-white-balance-choice-a/inputs" / f"{target}.png", receipts[target])
        for group, item in results.items():
            if group in report["inputs"]:
                item = item["paired"]
            images = {}
            for role, content in item["hashes"].items():
                if group in report["inputs"]:
                    key, state = role.rsplit("-", 1)
                    controls = report["inputs"][group][key][state]["native"]["paired"]
                else:
                    controls = report["author"][group][role]["native"]["paired"]
                path = first / target / group / f"{role}.png"
                images[role] = rgb(path, content)
                np.testing.assert_array_equal(images[role], independent_grade(original, controls))
                checked += 1
            if group in report["author"]:
                change = images["on"] - images["off"]
                np.testing.assert_allclose(np.median(change @ WEIGHTS) / 10000, item["delta_luma"], atol=1e-10)
                np.testing.assert_allclose(np.median(change[..., 0] - change[..., 2]), item["delta_rb"], atol=0)
                for zone, recorded in item["regions"].items():
                    crops = [crop(images[role], target, zone, bounds) for role in ("off", "on")]
                    on_both = np.logical_and.reduce([np.all((f >= 16) & (f <= 239), axis=-1) for f in crops])
                    np.testing.assert_allclose(recorded["coverage"], on_both.mean(), atol=1e-12)
                    if not on_both.any():
                        assert recorded["delta"] is None
                    else:
                        delta = (crops[1] - crops[0])[on_both]
                        value = delta[:, 0] - delta[:, 2] if group == "warmth" else delta @ WEIGHTS / 10000
                        np.testing.assert_allclose(np.median(value), recorded["delta"], atol=1e-10)
            else:
                for zone, score in item["scores"].items():
                    area = crop(original, target, zone, bounds)
                    expected = strength_mix(area)

                    def chroma(values):
                        return 10000 * values[..., (0, 2)] - (values @ WEIGHTS)[..., None]

                    wanted = chroma(expected-area)
                    keys = score["warming"]
                    pairs = {key: tuple(crop(images[f"{key}-{state}"], target, zone, bounds) for state in ("off", "on")) for key in keys}
                    common = np.logical_and.reduce([np.all((image >= 16) & (image <= 239), axis=-1) for values in pairs.values() for image in values])
                    np.testing.assert_allclose(common.mean(), score["common"], atol=1e-12)
                    worst = max(np.abs(chroma(a[0]-b[0])).mean() / 10000 for a,b in combinations(pairs.values(), 2))
                    np.testing.assert_allclose(worst, score["capture_drift"], atol=1e-9)
                    end = max(np.abs((a-area, b-expected)).reshape(2,-1).mean(axis=1).max() for a,b in pairs.values())
                    np.testing.assert_allclose(end, score["absolute_mae"], atol=1e-9)
                    for key, (a, b) in pairs.items():
                        actual = chroma(b-a)
                        got = score["warming"][key]
                        np.testing.assert_allclose(np.abs(actual-wanted).mean()/10000, got["mae"], atol=1e-9)
                        if got["fraction"] is not None:
                            wanted_float = wanted.astype(float)
                            np.testing.assert_allclose(np.vdot(actual, wanted_float)/np.vdot(wanted_float,wanted_float), got["fraction"], atol=1e-9)
    assert checked == 48 and len(identity) == 49
    print(f"{len(identity)} identical artifacts; {checked} native PNGs replayed via an independent LUT.")
    print(identity["results.json"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second)
