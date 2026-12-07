"""Isolate brightness and chromaticity error using fixed native contrast renders."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_contentauth_tone_constrained_replay import LUMA, encode, linear
from probe_known_base_removal import reveal
from probe_native_contrast_pivot import REGIONS, REGIONS_SHA, areas_for, score
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, digest, panel, save


PROTOCOL = Path(__file__).with_name("native-contrast-residual-protocol.md")
PRIOR_SHA = "d29c68c194fac3d06901557a9ec9b59531e55823bab3b2353f801efbd92358a9"


def mix(brightness_source, color_source):
    color = linear(color_source)
    original_brightness = color @ LUMA
    desired_brightness = linear(brightness_source) @ LUMA
    ratio = np.divide(color, original_brightness[..., None], out=np.ones_like(color),
                      where=original_brightness[..., None] > 0)
    maximum_brightness = 1 / ratio.max(axis=-1)
    feasible_brightness = np.minimum(desired_brightness, maximum_brightness)
    output = np.rint(encode(np.clip(ratio * feasible_brightness[..., None], 0, 1)) * 255).astype(np.uint8)
    limits = {
        "gamut_limited": float((desired_brightness - feasible_brightness > 1e-12).mean()),
        "color_unknown_at_black": float(((original_brightness == 0) & (desired_brightness > 0)).mean()),
    }
    return output, limits


def compare(source, hashes, out, name, bounds, baseline):
    files = (f"{name}-off.png", f"{name}-target-center.png", f"{name}-expected.png")
    original, predicted, expected = (checked_rgb(source / filename, hashes[filename]) for filename in files)
    for frame in (original, predicted, expected):
        np.testing.assert_array_equal(mix(frame, frame)[0], frame)
    masks = areas_for(original, bounds)
    fixed = score(predicted, original, expected, masks)
    if fixed != baseline["zones"]:
        raise ValueError(f"Frozen baseline disagrees with saved frames: {name}")
    views = {"original": original, "prior result": predicted, "native expected": expected}
    outcomes = {}
    for label, brightness, color in (("native brightness", expected, predicted),
                                     ("native color", predicted, expected)):
        mixed, limits = mix(brightness, color)
        path = out / f"{name}-{label.replace(' ', '-')}.png"
        saved = checked_rgb(path, save(path, mixed))
        readings = score(saved, original, expected, masks)
        endpoints = reveal(original, saved)
        regressions = [zone for zone, current in readings.items()
                       if current["available"] and fixed[zone]["available"]
                       and current["mae"] > fixed[zone]["mae"] + 1]
        outcomes[label] = {"zones": readings, "limits": limits, "new_endpoints": endpoints,
                           "regressions": regressions,
                           "passes": passed_image(readings) and endpoints <= .01 and not regressions}
        views[label] = saved
    return {"prior": fixed, **outcomes}, views


def run(source, out, reverse):
    started = monotonic()
    path = source / "results.json"
    if digest(path) != PRIOR_SHA or digest(REGIONS) != REGIONS_SHA:
        raise ValueError("The prior contrast receipt or frozen regions changed")
    prior = json.loads(path.read_bytes())
    if prior["eligible"]:
        raise ValueError("Expected the prior comparison to fail its complete gate")
    bounds = json.loads(REGIONS.read_bytes())
    out.mkdir()
    results, boards = {}, {}
    for name in sorted(bounds, reverse=reverse):
        baseline = prior["targets"][name]["results"]["target center"]
        results[name], boards[name] = compare(source, prior["png_sha256"], out, name, bounds[name], baseline)
    panel(out / "comparison.png", dict(sorted(boards.items())))
    overall = {arm: all(row[arm]["passes"] for row in results.values())
               for arm in ("native brightness", "native color")}
    report = {"protocol_sha256": digest(PROTOCOL), "prior_sha256": PRIOR_SHA, "bounds_sha256": REGIONS_SHA,
              "full_diagnostic_pass": overall, "targets": results,
              "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 30:
        raise TimeoutError("Contrast residual check exceeded its fixed budget")
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(overall, f"{elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
