"""Measure fixed and scene-centered contrast transfer against native RAW edits."""
from argparse import ArgumentParser
from hashlib import sha1
import json
import os
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_commons_authored_portrait_replay import admit, replay
from probe_contentauth_tone_constrained_replay import LUMA, checker, encode, fit, linear, linearize, render
from probe_known_base_removal import reveal
from probe_lutbench_shared_look_coverage import measure
from probe_playraw_shadows_highlights_pair import FILES, RESIZE
from probe_rawmakase_warm_portraits import areas_for
from probe_rawtherapee_portrait_cross import managed, section
from probe_rawtherapee_portrait_toning import CLI_HASH
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import CHECKPOINT, checked_rgb, digest, panel, save
from render_rawtherapee_sky_pair import check, render as render_native
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("native-contrast-pivot-protocol.md")
REGIONS = Path(__file__).with_name("playraw-shadows-highlights-pair-regions.json")
REGIONS_SHA = "5bfa7e484b4be409e7a85eadb331c388541bf4c359d614cb8f0a88d6f9cf94ac"
STRENGTH = .8
EXPOSURE = b"""[Exposure]
Auto=false
Compensation=0
Brightness=0
Contrast=0
Saturation=0
Black=0
HighlightCompr=0
ShadowCompr=0
HistogramMatching=false
CurveFromHistogramMatching=false
Curve=0;
Curve2=0;
"""


def profile(source):
    native = b"\n".join((section((source / "sunhillow.pp3").read_bytes(), b"Version"), EXPOSURE, RESIZE))
    edited = native.replace(b"\nContrast=0\n", b"\nContrast=30\n")
    if native == edited or native.count(b"\nContrast=0\n") != 1:
        raise ValueError("Expected a single contrast setting")
    return {"off": native, "on": edited}


def develop(source, cli, out, order):
    check(cli, CLI_HASH)
    sidecars = profile(source)
    env = dict(os.environ, RT_SETTINGS=str((out / "settings").resolve()), RT_CACHE=str((out / "cache").resolve()),
               OMP_NUM_THREADS="1")
    actual, heads = {}, {}
    for phase, settings in sidecars.items():
        (out / f"{phase}.pp3").write_bytes(settings)
    for label in order:
        filename, size, identity = FILES[label]
        raw = source / filename
        body = raw.read_bytes()
        if len(body) != size or sha1(body).hexdigest() != identity:
            raise ValueError(f"Unexpected RAW source: {label}")
        actual[label] = {}
        for phase in ("off", "on"):
            native = out / f"{label}-{phase}-native.png"
            render_native(cli, raw, out / f"{phase}.pp3", native, env)
            frame = managed(native)
            if max(frame.shape[:2]) != 1024:
                raise ValueError("Expected native long edge of 1024 pixels")
            path = out / f"{label}-{phase}.png"
            actual[label][phase] = checked_rgb(path, save(path, frame))
        alignment, accepted = admit(actual[label]["off"], actual[label]["on"])
        if not accepted:
            raise ValueError(f"Native geometry is unsuitable for {label}")
        heads[label] = {"alignment": alignment, "input_sha256": digest(raw)}
    heads["profiles"] = {phase: digest(out / f"{phase}.pp3") for phase in sidecars}
    return actual, heads


def small(rgb):
    with Image.fromarray(rgb) as image:
        image.thumbnail((256, 256), Image.Resampling.LANCZOS)
        return np.array(image)


def center(rgb):
    return float(encode(linear(rgb) @ LUMA).mean())


def warp(encoded, from_center, to_center):
    return np.interp(encoded, [0, from_center, 1], [0, to_center, 1])


def move(curve, from_center, to_center):
    if from_center == to_center:
        return curve
    if not (0 < from_center < 1 and 0 < to_center < 1):
        raise ValueError("The measured contrast center must be interior")
    return tuple(linearize(warp(encode(nodes), from_center, to_center)) for nodes in curve)


def controls():
    original = np.arange(20, 239, dtype=np.uint8)[None, :, None].repeat(3, axis=2)
    limits = np.array([0., 1.])
    identity = (limits, limits)
    model = (np.array([0, .24, .42, 1.]), np.array([0, .12, .54, 1.]))
    np.testing.assert_array_equal(render(original, move(identity, .4, .6))[0], original)
    np.testing.assert_array_equal(render(original, move(model, .4, .4))[0], render(original, model)[0])
    adjusted = move((np.array([0., .36, 1.]), np.array([0., .36, 1.])), .6, .4)
    np.testing.assert_allclose(adjusted[0], adjusted[1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(warp([0, .4, 1], .4, .6), [0, .6, 1], rtol=0, atol=1e-12)


def score(frame, target, desired, masks):
    rows = {}
    for zone, mask in masks.items():
        reading = measure(frame, target, desired, mask)
        if reading["available"]:
            delta = (desired[mask].astype(np.int16) - target[mask]) @ LUMA
            strength = float(np.abs(delta).mean())
            reading["expected_luma_mae"] = strength
            if strength < 3:
                reading["projection"] = None
        rows[zone] = reading
    return rows


def compare(engine, target, donor, expected, masks, output, name):
    if np.array_equal(target, donor["off"]):
        raise ValueError("The reference and target must be different photographed scenes")
    before, after = (small(donor[role]) for role in ("off", "on"))
    curve = fit(before, after, checker(before.shape))
    source_pivot, target_pivot = center(before), center(target)
    mapping = move(curve, source_pivot, target_pivot)
    known, fit_report = replay(before, after, target)
    if known is None:
        raise ValueError("The fixed RGB comparison did not fit the donor reference")
    arms = {"two images": finish_spatial(target, engine.prepare(target, donor["on"]).apply(target), STRENGTH),
            "paired RGB": known}
    fractions = {}
    for name_arm, function in (("fixed curve", curve), ("target center", mapping)):
        rendered, fraction = render(target, function)
        arms[name_arm] = finish_spatial(target, rendered, STRENGTH)
        fractions[name_arm] = fraction
    identity = render(target, move(fit(before, before, checker(before.shape)), source_pivot, target_pivot))[0]
    np.testing.assert_array_equal(identity, target)
    results, views = {}, {"target": target}
    for name_arm, frame in arms.items():
        path = output / f"{name}-{name_arm.replace(' ', '-')}.png"
        saved = checked_rgb(path, save(path, frame))
        zones = score(saved, target, expected, masks)
        endpoints = reveal(target, saved)
        results[name_arm] = {"zones": zones, "new_endpoints": endpoints,
                             "passes": passed_image(zones) and endpoints <= .01}
        views[name_arm] = saved
    path = output / f"{name}-expected.png"
    views["native expected"] = checked_rgb(path, save(path, expected))
    fixed, adapted = (results[arm]["zones"] for arm in ("fixed curve", "target center"))
    regressions = [area for area in fixed if fixed[area]["available"] and adapted[area]["available"]
                   and adapted[area]["mae"] > fixed[area]["mae"] + 1]
    effective = any(row.get("expected_luma_mae", 0) >= 3 for key, row in fixed.items()
                    if key in ("skin_face", "light_wall", "light_cloth", "light_hair"))
    report = {"curves": {"source_center": source_pivot, "target_center": target_pivot},
              "input_to_rgb_fit": fit_report, "gamut_limit_fraction": fractions,
              "results": results, "effective_frozen_region": effective, "regressions": regressions}
    return report, views


def run(base, cli, out, reverse):
    started = monotonic()
    if digest(REGIONS) != REGIONS_SHA:
        raise ValueError("Expected the previously frozen face and pale-area regions")
    bounds = json.loads(REGIONS.read_bytes())
    out = out.resolve()
    out.mkdir()
    order = tuple(sorted(FILES, reverse=reverse))
    controls()
    frames, fixtures = develop(base.resolve() / "playraw-wedding-profile-20261204-a", cli.resolve(), out, order)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Unexpected production comparator checkpoint")
    results, boards = {}, {}
    for name in order:
        donor = next(n for n in frames if n != name)
        target = frames[name]["off"]
        goal = finish_spatial(target, frames[name]["on"], STRENGTH)
        masks = areas_for(target, bounds[name])
        results[name], boards[name] = compare(engine, target, frames[donor], goal, masks, out, name)
    eligible = all(row["effective_frozen_region"] and row["results"]["target center"]["passes"] and not row["regressions"]
                   for row in results.values())
    panel(out / "comparison.png", dict(sorted(boards.items())), columns=6)
    packet = {"protocol_sha256": digest(PROTOCOL), "cli_sha256": CLI_HASH, "bounds_sha256": REGIONS_SHA,
              "checkpoint": CHECKPOINT, "native": fixtures, "eligible": eligible, "targets": results,
              "png_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png")) if not p.stem.endswith("-native")}}
    elapsed = monotonic() - started
    if elapsed > 180:
        raise TimeoutError("Fixed native contrast test exceeded the time budget")
    (out / "results.json").write_text(json.dumps(packet, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print({name: {arm: row["passes"] for arm, row in result["results"].items()} for name, result in results.items()},
          f"eligible={eligible}, {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "cli", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
