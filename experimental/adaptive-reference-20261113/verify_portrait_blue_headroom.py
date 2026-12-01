"""Independently check blue shoulder output and the registered regional decisions."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from math import exp
from pathlib import Path

import numpy as np

from probe_paired_style_axis_control import CONTROL, EXPORTS, REGIONS
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, fingerprint, linear_rgb, rgb
from verify_paired_style_axis_control import color_codes, verify_scores
from verify_paired_style_response import independent_grade


def scalar_response(code, warmth, lightness):
    pixel = code / 255
    base = pixel / 12.92 if pixel <= .04045 else ((pixel + .055) / 1.055)**2.4
    exposed = base * exp(lightness)
    wanted = base * exp(lightness-warmth)
    half = (1-exposed)/2
    increase = wanted-exposed
    value = float(min(wanted, 1.))
    if warmth < 0. and exposed < 1. and increase > half:
        value = 1. - half * exp(1-increase/half)
    display = 12.92*value if value <= .0031308 else 1.055 * value**(1/2.4) - .055
    staged = round(display*255)
    return int(np.rint((np.float32(pixel)*np.float32(.2)+np.float32(staged/255)*np.float32(.8))*255))


def verify_frames(target, registry, base, output):
    frames = {"legacy": {}, "shoulder": {}, "uniform": {}}
    counts = np.bincount(target[..., 2].ravel(), minlength=256)
    identity = np.arange(256, dtype=np.uint8)[None, :, None].repeat(3, axis=2)
    for slug, item in registry.items():
        warmth, exposure = item["weights"]
        tables = {
            "legacy": independent_grade(identity, (warmth, exposure))[0],
            "uniform": independent_grade(identity, (warmth * item["effects"]["scale"], exposure))[0],
        }
        softened = tables["legacy"].copy()
        softened[:, 2] = [scalar_response(code, warmth, exposure) for code in range(256)]
        tables["shoulder"] = softened
        exposure_blue = independent_grade(identity, (0., exposure))[0, :, 2]
        blue_codes = target[..., 2]
        for variant, receipt in item["files"].items():
            path = (base if receipt["archived"] else output)/receipt["path"]
            image = rgb(path, receipt["sha"])
            for channel in range(3):
                np.testing.assert_array_equal(image[..., channel], tables[variant][target[..., channel], channel])
            if variant != "legacy":
                shift = (tables[variant][:, 2] - exposure_blue)
                value = float(np.dot(np.abs(shift), counts) / counts.sum())
                np.testing.assert_allclose(value, item["effects"][f"{variant}_mean_blue"], atol=1e-9)
            delta_clip = np.mean((image[..., 2] == 255) & (exposure_blue[blue_codes] < 255))
            np.testing.assert_allclose(delta_clip, item["effects"]["new_mixed_clip"][variant], atol=1e-12)
            frames[variant][slug] = image.astype(np.int32)
        measured = abs(item["effects"]["uniform_mean_blue"] - item["effects"]["shoulder_mean_blue"])
        assert item["effects"]["matched"] == (measured <= .05)
    return frames


def passes(zones):
    active = set()
    for zone, readings in zones.items():
        if readings["common"] >= .5:
            active.add((zone, "common"))
        if readings["off_span"] <= 3.:
            active.add((zone, "off_span"))
        for case, metrics in readings["cases"].items():
            for role, response in (("warm", metrics["warm"]), ("dark", metrics["dark"])):
                if response is not None and response["passed"]:
                    active.add((zone, case, role))
            active.update((zone, case, role, "endpoint") for role, row in metrics["ends"].items()
                          if row["rgb"] <= 3.)
    return active


def verify_decision(report):
    cases = report["data"]
    known = cases["linus/gros"]
    names = ("gros2-cold", "gros4-cold")
    qualifying = [name for name in names if all(known["exports"]["exposure_known"]
                        [name+"-"+role]["effects"]["matched"] for role in ("off", "on"))]
    tested = {variant: [name for name in names if item["zones"]["whole"]["cases"][name]["warm"]["passed"]]
              for variant, item in known["scores"]["exposure_known"].items()}
    new, lost, missing = [], set(), set()
    for key, data in cases.items():
        hard, soft = (data["scores"]["frozen"][variant] for variant in ("legacy", "shoulder"))
        if soft["passed"] and not hard["passed"]:
            new.append(key)
        lost.update((key, *failure) for failure in passes(hard["zones"]) - passes(soft["zones"]))
        missing.update((key, mode, slug) for mode, frame_list in data["exports"].items()
                       for slug, job in frame_list.items() if not job["effects"]["matched"])
    result = report["result"]
    assert result["auto_new"] == new
    assert {tuple(row) for row in result["auto_losses"]} == lost
    assert {tuple(row) for row in result["unmatched"]} == missing
    assert result["known_exposure_checks"] == tested and result["known_exposure_matched"] == qualifying
    advantage = (tested["shoulder"] == qualifying == list(names) and tested["uniform"] != qualifying)
    assert result["known_exposure_benefit"] == advantage
    assert result["continue_route"] == bool(new and not lost and advantage)


def verify_clip(target, expected, registered, frames, summaries):
    base = linear_rgb(target[..., 2])
    signal = color_codes(expected["on"] - target).astype(float)
    for slug, summary in summaries.items():
        keys = [slug+"-off", slug+"-on"]
        scalars = [np.exp(registered[key]["weights"][1] - registered[key]["weights"][0]) for key in keys]
        mask = (base * max(scalars)) > 1.
        np.testing.assert_allclose(mask.mean(), summary["clipped"], atol=1e-12)
        for arm, results in frames.items():
            actual = color_codes(results[keys[1]] - results[keys[0]]).astype(float)
            for region, zone in (("legacy_clipped", mask), ("remaining", ~mask)):
                norm = np.square(signal[zone]).sum()
                value = (signal[zone]*actual[zone]).sum()/norm
                np.testing.assert_allclose(value, summary["shares"][arm][region], atol=1e-10)


def analyze_white_frame(target, expected, frames, registered):
    # This is post-score diagnosis. It never changes the full-image gates.
    white = np.all(target == 255, axis=-1)
    rows = np.flatnonzero(~white.all(axis=1))
    cols = np.flatnonzero(~white.all(axis=0))
    bounds = [int(value) for value in (cols[0], rows[0], cols[-1]+1, rows[-1]+1)]
    x0, y0, x1, y1 = bounds
    frame = np.ones(white.shape, dtype=bool)
    frame[y0:y1, x0:x1] = False
    assert white[frame].all()
    wanted = color_codes(expected["on"] - target).astype(float)
    boxed = dict(bounds=bounds, frame_fraction=float(frame.mean()),
                 frame_intended_energy=float(np.square(wanted[frame]).sum()/np.square(wanted).sum()),
                 target_blue_255=float((target[..., 2] == 255).mean()),
                 content_blue_255=float((target[..., 2][~frame] == 255).mean()), cases={})
    target_blue = linear_rgb(target[..., 2])
    for key in ("gros2-cold", "gros4-cold"):
        off, on = (key+suffix for suffix in ("-off", "-on"))
        gains = [np.exp(row["weights"][1] - row["weights"][0])
                 for row in (registered[off], registered[on])]
        clipped = target_blue*max(gains) > 1.
        shares = {}
        for variant, pictures in frames.items():
            response = color_codes(pictures[on] - pictures[off]).astype(float)
            shares[variant] = {label: float(np.sum(response[region]*wanted[region])
                                            / np.square(wanted[region]).sum())
                               for label, region in (("frame", frame), ("content", ~frame))}
        boxed["cases"][key] = dict(clipped_in_frame=float(frame[clipped].mean()),
                                    clipped_already_blue_255=float((target[..., 2][clipped] == 255).mean()),
                                    projection=shares)
    return boxed


def verify(base, first, second):
    same = fingerprint(first)
    assert same == fingerprint(second)
    report = json.loads((first/"results.json").read_bytes())
    log = (first/"exports.json").read_bytes()
    assert sha256(log).hexdigest() == report["exports_sha"]
    receipts = json.loads(log)
    old = json_from(base/"paired-style-axis-control-full-a/results.json", report["source"])["data"]
    assert report["source"] == "8f82b2a9adb75e22441535fd6dca2fc7cc917a183e6e8a9f3aec584f0968589b"
    assert set(receipts) == {f"{name}/{group}" for name, groups in old.items() for group in groups}
    images = 0
    bounds = json_from(BOUNDS, REGIONS)
    targets = json_from(base/"clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    for route, cohort in report["data"].items():
        name, group = route.split("/")
        target = rgb(base/"portrait-white-balance-choice-a/inputs"/f"{name}.png", targets[name])
        assert cohort["exports"] == receipts[route]
        schedule = CONTROL["gros" if group == "gros" else "clemons"]
        expected = {key: independent_grade(target, pair).astype(np.int32) for key, pair in schedule.items()}
        original = target.astype(np.int32)
        assert set(receipts[route]) == {"frozen", "exposure_known"}
        for mode, registry in receipts[route].items():
            prior = old[name][group]["exports"][mode]
            assert registry.keys() == prior.keys()
            for slug, item in registry.items():
                earlier = prior[slug]
                assert item["weights"] == earlier["weights"]
                assert item["files"]["legacy"]["sha"] == (earlier.get("archive") or earlier["output"])
            decoded = verify_frames(target, registry, base, first)
            images += len(registry)*3
            if route == "linus/gros" and mode == "exposure_known":
                verify_clip(original, expected, registry, decoded, report["clip"])
                frame_analysis = analyze_white_frame(original, expected, decoded, registry)
            for arm, rows in cohort["scores"][mode].items():
                for zone, scores in rows["zones"].items():
                    verify_scores(decoded[arm], scores, expected, original, name, zone, bounds)
                assert rows["passed"] == all(score["passed"] for score in rows["zones"].values())
    verify_decision(report)
    assert images == 348
    print(f"{len(same)} byte-identical new artifacts; independently checked {images} view references.")
    print(same["results.json"])
    print(json.dumps(frame_analysis), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    verify(**vars(parser.parse_args()))
