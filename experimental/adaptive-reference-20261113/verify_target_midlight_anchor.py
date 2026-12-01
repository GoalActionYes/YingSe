"""Independently check stored luma offsets, saturation bounds and portrait endpoints."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, rgb, strength_mix, verify_zone
from verify_xy_grid_chroma import verify_author


LINUS_TONE_BOXES = {"shirt": (.31, .73, .43, .78), "graffiti": (.12, .39, .19, .45)}


def verify_pixels(target, before, output, arm, trace):
    original_y = target @ WEIGHTS
    old_y = before @ WEIGHTS
    use = (original_y >= 320000) & (original_y <= 2230000) & (old_y >= 160000) & (old_y <= 2390000)
    count = int(np.count_nonzero(use))
    assert trace["supported"] == count
    offset = np.median(old_y[use] - original_y[use]) / 10000 if count >= max(512, .05 * use.size) else None
    if offset is None:
        assert trace["offset"] is None
    else:
        np.testing.assert_allclose(trace["offset"], offset, atol=1e-10, rtol=0.)
    if arm == "anchor" and (offset is None or offset == 0.):
        np.testing.assert_array_equal(output, before)
        return
    expected_y = original_y / 10000 if arm == "lock" else old_y / 10000 - offset
    np.testing.assert_allclose(trace["clipped"], ((expected_y < -1e-12) | (expected_y > 255. + 1e-12)).mean(), atol=1e-12, rtol=0.)
    y = np.clip(expected_y, 0., 255.)
    chroma = before - old_y[..., None] / 10000
    multiplier = np.ones(y.shape)
    for plane in np.moveaxis(chroma, -1, 0):
        with np.errstate(divide="ignore", invalid="ignore"):
            limit = np.where(plane > 0, (255. - y) / plane, np.where(plane < 0, -y / plane, 1.))
        multiplier = np.minimum(multiplier, limit)
    proposed = y[..., None] + chroma
    # Floating-point zero in a neutral channel can be counted as compression at a gamut endpoint.
    ambiguous = (np.abs(chroma) < 1e-9) & ((np.abs(proposed) < 1e-9) | (np.abs(proposed - 255.) < 1e-9))
    tolerance = ambiguous.any(axis=-1).mean() + 1e-12
    np.testing.assert_allclose(trace["compressed"], (multiplier < 1. - 1e-10).mean(), atol=tolerance, rtol=0.)
    assert float(np.abs(output - (y[..., None] + multiplier[..., None] * chroma)).max()) <= .500001
    difference = float(np.abs(output @ WEIGHTS / 10000 - y).max())
    np.testing.assert_allclose(trace["max_error"], difference, atol=1e-9, rtol=0.)
    assert difference <= .500001


def verify_portrait(target, name, bounds, rows, outputs):
    for group, arms in rows.items():
        for arm, evidence in arms.items():
            for zone, values in evidence["scores"].items():
                frames = {alias: {role: outputs[arm][f"{alias}-{role}"] for role in ("off", "on")}
                          for alias in values["styles"]}
                verify_zone(frames, target, name, zone, values, bounds)
                no_edit = crop(target, name, zone, bounds)
                desired = {"off": no_edit, "on": strength_mix(no_edit)}
                for alias, states in frames.items():
                    for role, image in states.items():
                        delta = crop(image, name, zone, bounds) - desired[role]
                        expected = evidence["endpoints"][zone][alias][role]
                        np.testing.assert_allclose(expected["luma"], np.abs(delta @ WEIGHTS).mean() / 10000, atol=1e-9)
                        np.testing.assert_allclose(expected["rgb"], np.abs(delta).mean(), atol=1e-9)


def verify_darkening(name, bounds, rows, outputs):
    for zone, recorded in rows.items():
        for arm, images in outputs.items():
            change = images["second"] - images["first"]
            if name == "linus" and zone in LINUS_TONE_BOXES:
                h, w = change.shape[:2]
                x0, y0, x1, y1 = (round(f * d) for f, d in zip(LINUS_TONE_BOXES[zone], (w, h, w, h)))
                change = change[y0:y1, x0:x1]
            elif zone != "whole":
                change = crop(change, name, zone, bounds)
            np.testing.assert_allclose(np.median(change @ WEIGHTS) / 10000, recorded[arm], atol=1e-9, rtol=0.)


def verify(base, first, second):
    identity = fingerprint(first)
    assert identity == fingerprint(second)
    report = json.loads((first / "results.json").read_bytes())
    bounds = json.loads(BOUNDS.read_bytes())
    count = {}
    for suite, cases in report["receipts"].items():
        count[suite] = 0
        for name, row in cases.items():
            target = rgb(base / row["path"], row["target"])
            keep = suite in ("clemons", "author_warmth", "author_tone")
            arms = ("13", "anchor", "lock") if suite == "clemons" else ("13", "anchor")
            outputs = {arm: {} for arm in arms} if keep else None
            for role, source in row["roles"].items():
                baseline = rgb(base / source["baseline_path"], source["baseline"])
                if keep:
                    outputs["13"][role] = baseline
                for arm, trace in source["arms"].items():
                    output = rgb(first / suite / name / arm / f"{role}.png", trace["sha"])
                    assert baseline.shape == output.shape == target.shape
                    verify_pixels(target, baseline, output, arm, trace)
                    if keep:
                        outputs[arm][role] = output
                    count[suite] += 1
            if suite == "clemons":
                verify_portrait(target, name, bounds, report["measurements"][suite][name], outputs)
            if suite == "author_tone":
                verify_darkening(name, bounds, report["measurements"][suite][name], outputs)
            if suite == "author_warmth":
                rows = {zone: dict(common_coverage=value["coverage"], baseline=value["13"], flat_chroma=value["anchor"])
                        for zone, value in report["measurements"][suite][name].items()}
                samples = {role: [outputs[arm][role] for arm in ("13", "anchor")] for role in ("window", "wall")}
                verify_author(samples, bounds, name, rows)
    assert count == {"clemons": 80, "workbench": 80, "author_warmth": 4, "author_tone": 4,
                     "lift_shadows": 12, "exact_film": 3}
    print(f"{len(identity)} identical artifacts; {sum(count.values())} full-size renders replayed.")
    print(identity["results.json"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    cli = parser.parse_args()
    verify(cli.base, cli.first, cli.second)
