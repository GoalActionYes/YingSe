"""Check whether symmetric pure-black padding alters normal reference-color exports."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import torch

from probe_fuji_classic_chrome import areas as fuji_areas
from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import STRENGTH, CHECKPOINT, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, STABLE_SHA, export_cases, read_export, research13, stable
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("reference-black-bars-protocol.md")
FILES = {
    "fuji-target": ("fuji-classic-chrome-v1/inputs/portrait-off.png", "40eb31bb6e0a231352c264a98e3d9c78e73c3e97de088f109484ef598bdf5021"),
    "fuji-truth": ("fuji-classic-chrome-v1/inputs/portrait-on.png", "fc7ab8b9cc39e9afaaaa514736c41e64f1238a24ffa4944c5e7a5a04d1cdce08"),
    "fuji-off": ("fuji-classic-chrome-v1/inputs/cherry-off.png", "ccbaab761b8977d718c458631bd56b525dba043d7be6d5854a621eb67770a7ae"),
    "fuji-on": ("fuji-classic-chrome-v1/inputs/cherry-on.png", "5d794bed4f34cf811bf44ba8089e0610bdec8e44924743618883a02cbc3f7602"),
    "screen-target": ("uw-screen-light-control-v1/target.png", "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2"),
    "screen-off": ("uw-screen-light-control-v1/zoom_video2/base-off.png", "fff56e54a9e83b07d8ececc1b6d27095dcca1aeb80fc2c721a13578f6b298c3e"),
    "screen-on": ("uw-screen-light-control-v1/zoom_video2/base-on.png", "5c5d8ea32d75f983dcd15122d70766fc7f20c4f1a1b4cd3c0954da9e0217a41f"),
}
FAMILIES = ("fuji", "screen")
STATES = ("off", "on")
VARIANTS = ("original", "padded", "trimmed")


def trim_bars(frame):
    height = frame.shape[0]
    rows = np.flatnonzero(np.any(frame != 0, axis=(1, 2)))
    if not rows.size:
        return frame
    start, stop = int(rows[0]), int(rows[-1]) + 1
    if start != height - stop or start < max(8, height * .02) or start * 2 > height * .40:
        return frame
    edge_content = np.any(frame[[start, stop - 1]] != 0, axis=-1).mean(axis=1)
    if np.min(edge_content) < .25:
        return frame
    return frame[start:stop]


def pad(frame, top, bottom):
    return np.pad(frame, ((top, bottom), (0, 0), (0, 0)), mode="constant")


def load(base, key):
    relative, expected = FILES[key]
    return checked_rgb(base / relative, expected)


def setup(base, out, families):
    output = out / "inputs"
    output.mkdir()
    cases, original_refs, targets = {}, {}, {}
    for family in families:
        target = load(base, f"{family}-target")
        targets[family] = target
        path = output / f"{family}-target.png"
        picture = Picture(path, save(path, target))
        for state in STATES:
            frame = load(base, f"{family}-{state}")
            np.testing.assert_array_equal(trim_bars(frame), frame)
            height = frame.shape[0] // 8
            np.testing.assert_array_equal(trim_bars(pad(frame, height, 0)), pad(frame, height, 0))
            np.testing.assert_array_equal(trim_bars(pad(frame, height, height + 1)), pad(frame, height, height + 1))
            blank = np.zeros_like(frame)
            np.testing.assert_array_equal(trim_bars(blank), blank)
            padded = pad(frame, height, height)
            trimmed = trim_bars(padded)
            np.testing.assert_array_equal(trimmed, frame)
            prefix = f"{family}-{state}"
            references = {}
            for name, rgb in zip(VARIANTS, (frame, padded, trimmed), strict=True):
                path = output / f"{prefix}-{name}.png"
                references[name] = Picture(path, save(path, rgb))
            cases[prefix] = Case(picture, references, {})
            original_refs[prefix] = frame, padded
    return cases, original_refs, targets


def scores(base, output, receipt, original_refs, targets, version):
    _, _, _, screen_areas, _ = cohorts(base)["gros"]
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    target_results = {}
    for family in FAMILIES:
        target = targets[family]
        areas = fuji_areas(target, "portrait") if family == "fuji" else screen_areas
        authored = load(base, "fuji-truth") if family == "fuji" else apply_table(target, tables["golden-hour"])
        desired = finish_spatial(target, authored, STRENGTH)
        root = output / version
        frames, rows = {}, {}
        for state in STATES:
            case = f"{family}-{state}"
            target_hash = receipt["targets"][case]
            identity = read_export(root / f"identity-{target_hash}.png", receipt["identities"][target_hash], target.shape)
            np.testing.assert_array_equal(identity, target)
            frames[state] = {name: read_export(root / "cases" / case / f"{name}.png",
                                                receipt["outputs"][case][name]["output"], target.shape)
                             for name in VARIANTS}
            pngs = frames[state]
            np.testing.assert_array_equal(pngs["original"], pngs["trimmed"])
            reference, padded = original_refs[case]
            expected = desired if state == "on" else target
            rows[state] = {
                "padding_error_vs_original": {zone: measure(pngs["padded"], pngs["original"], pngs["original"], mask)
                                             for zone, mask in areas.items()},
                "absolute": {name: {zone: measure(rgb, target, expected, mask) for zone, mask in areas.items()}
                             for name, rgb in pngs.items()},
                "board": panel(output / f"{version}-{case}.png", {
                    "reference": {"original": reference, "with bars": padded},
                    "exports": {"without bars": pngs["original"], "with bars": pngs["padded"],
                                "trimmed": pngs["trimmed"], "expected": expected},
                }),
            }
        rows["increment"] = {
            name: {zone: measure(frames["on"][name], target, desired, mask, before=frames["off"][name])
                   for zone, mask in areas.items()} for name in VARIANTS
        }
        target_results[family] = rows
    return target_results


def run(base, out, reverse):
    torch.set_num_threads(2)
    out.mkdir(exist_ok=False)
    families = tuple(reversed(FAMILIES)) if reverse else FAMILIES
    cases, refs, targets = setup(base, out, families)
    report = {"protocol_sha256": digest(PROTOCOL), "inputs": FILES, "strength": STRENGTH,
              "models": {"1.3": STABLE_SHA, "13": CHECKPOINT}, "scores": {}}
    receipts = {}
    for version, factory in (("1.3", stable), ("13", research13)):
        root = out / version
        root.mkdir()
        with serving(factory(root)) as server:
            receipts[version] = export_cases(server, root, cases)
        report["scores"][version] = scores(base, out, receipts[version], refs, targets, version)
    json_to(out / "exports.json", receipts)
    json_to(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
