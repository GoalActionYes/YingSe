"""Screen a known-edit repeat response using reference pixels only."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from prepare_equalizer_matched_lighting import HOLDOUT, LIGHTS, TRAIN
from probe_darktable_author_color_equalizer import preset
from probe_darktable_embedded_history_replay import CLI_SHAS
from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import COHORT, regions
from probe_equalizer_embedded_delta import SOURCES, checked_native, read_sources
from probe_equalizer_single_reference_recognition import CLASSES, sample
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equalizer-repeat-response-protocol.md")
SYNCLIGHT_ROOT = "equalizer-matched-light-native-20261205-a"
SYNCLIGHT_SHA = "547bdb2ca0cc6c70a82ed5032dfc207574a349db0115dc875a0f3226095520e0"
REPLAY_ROOT = "equalizer-embedded-delta-20261205-e"
REPLAY_SHA = "73f52feb06410f8eefd68c46720d92c0fd9aac28e8902e63c6f1d714cf863a95"
WORKBENCH = {
    "grass": ("equalizer-grass-crossed-workbench-20261205",
              "495ec457075d85c754e9563df71df0d719b699b60f5c44d094105cf7d20b9c47"),
    "snow": ("equalizer-crossed-capture-workbench-20261205",
             "204c8fa6496966bd0df33302127f7cd367f290df9002a232d8fc0c41863b113c"),
}


def repeat_response(cli, settings, frame, folder):
    folder.mkdir()
    thumbnail = np.asarray(ImageOps.contain(Image.fromarray(frame), (512, 512), Image.Resampling.LANCZOS))
    path = folder / "input.png"
    once = folder / "once.png"
    twice = folder / "twice.png"
    sources = {"input": save(path, thumbnail)}
    first, first_run = checked_native(cli, path, settings, folder / "first", True)
    sources["once"] = save(once, first)
    second, second_run = checked_native(cli, once, settings, folder / "second", True)
    sources["twice"] = save(twice, second)
    if thumbnail.shape != first.shape or first.shape != second.shape:
        raise RuntimeError("Native repeat changed the spatial coordinates of the probe")
    first_change = np.abs(first.astype(np.int16) - thumbnail).sum(axis=2)
    second_change = np.abs(second.astype(np.int16) - first).sum(axis=2)
    support = first_change >= 6
    size = int(support.sum())
    before = int(first_change[support].sum())
    after = int(second_change[support].sum())
    return {
        "score": after / before if size >= 64 else None, "pixels": size,
        "first_abs_sum": before, "second_abs_sum": after, "images": sources,
        "native": {"first": first_run, "second": second_run},
    }


def define_threshold(observations):
    values = {name: obs["score"] for name, obs in observations.items() if name.split("-")[0] in TRAIN}
    negatives = [value for name, value in values.items() if not name.endswith("-grass") and value is not None]
    limit = min(negatives) - .01 if negatives else None
    accepted = sum(limit is not None and value is not None and value < limit
                   for name, value in values.items() if name.endswith("-grass"))
    return {"threshold": limit if accepted >= 4 else None, "negative_minimum": min(negatives, default=None),
            "train_positive_below": accepted, "train_negative_supported": len(negatives)}


def output_baselines(base):
    return {key: (base / root, checked_json(base / root / "exports.json", sha)["outputs"])
            for key, (root, sha) in WORKBENCH.items()}


def evaluate(base, out, observations, cohort, reverse):
    prior = checked_json(base / REPLAY_ROOT / "results.json", REPLAY_SHA)["cases"]
    baseline = output_baselines(base)
    board, cases = {}, {}
    order = tuple(reversed(COHORT)) if reverse else COHORT
    for target in order:
        original = sample(cohort, target, "off")
        known = checked_rgb(base / REPLAY_ROOT / f"{target}-grass-direct-on.png",
                            prior[f"{target}-grass"]["output"]["direct"]["on"])
        for reference in order:
            if reference.split("-")[0] == target.split("-")[0]:
                continue
            pair_id = f"{target}-from-{reference}"
            outputs = {"13": {}, "repeat": {}}
            frames = {"13": {}, "repeat": {}}
            for state in CLASSES:
                root, receipt = baseline["snow" if state == "snow" else "grass"]
                ref_key = f"{reference}-{'off' if state == 'off' else 'on'}"
                normal = checked_rgb(root / "13" / "cases" / target / f"{ref_key}.png",
                                     receipt[target][ref_key]["output"])
                automatic = known if observations[f"{reference}-{state}"]["selected"] else normal
                for arm, frame in (("13", normal), ("repeat", automatic)):
                    file = out / f"{pair_id}-{arm}-{state}.png"
                    outputs[arm][state] = save(file, frame)
                    frames[arm][state] = checked_rgb(file, outputs[arm][state])
            measurements = {}
            for family in ("grass", "snow"):
                expected = finish_spatial(original, sample(cohort, target, family), STRENGTH)
                areas = regions(original, expected, {})
                scores = {arm: output_metrics(original, expected, {"off": pair["off"], "on": pair[family]}, areas)
                          for arm, pair in frames.items()}
                if family == "grass":
                    scores["known"] = output_metrics(original, expected, {"off": original, "on": known}, areas)
                    board[pair_id] = {"13": frames["13"]["grass"], "repeat": frames["repeat"]["grass"],
                                      "known operation": known, "native answer": expected}
                measurements[family] = {"edit_pixels": int(areas["edited"].sum()), "scores": scores}
            cases[pair_id] = {"outputs": outputs, "measures": measurements}
    return cases, panel(out / "compare.png", dict(sorted(board.items())))


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Use absolute ASCII paths for native rendering")
    check(cli, CLI_SHAS["5.6.2"])
    out.mkdir()
    sources = {family: (base / name, checked_json(base / name / "native-results.json", sha))
               for family, (name, sha) in SOURCES.items()}
    templates, _ = read_sources(base, out, {family: entry[1] for family, entry in sources.items()})
    native = preset(*templates["grass", "copyroom"], True)
    synclight = base / SYNCLIGHT_ROOT
    manifest = checked_json(synclight / "manifest.json", SYNCLIGHT_SHA)
    photos = {}
    for scene in (*TRAIN, *HOLDOUT):
        for light in LIGHTS:
            for label in CLASSES:
                name = f"{scene}-{light}-{label}"
                photos[name] = checked_rgb(synclight / f"{name}.png", manifest["outputs"][name]["sha256"])
    for capture in COHORT:
        for label in CLASSES:
            photos[f"{capture}-{label}"] = sample(sources, capture, label)
    order = sorted(photos, reverse=reverse)
    observations = {}
    with ThreadPoolExecutor(max_workers=4) as executor:
        tasks = {name: executor.submit(repeat_response, cli, native, photos[name], out / name) for name in order}
        for number, name in enumerate(order, start=1):
            observations[name] = tasks[name].result()
            if number % 7 == 0:
                print(f"Rendered {number} of {len(order)} references", flush=True)
    fit = define_threshold(observations)
    threshold = fit["threshold"]
    for entry in observations.values():
        value = entry["score"]
        entry["selected"] = threshold is not None and value is not None and value < threshold
    cases, board = evaluate(base, out, observations, sources, reverse)
    receipt = {"observations": observations, "calibration": fit, "cases": cases, "board": board,
               "protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "renderer": CLI_SHAS["5.6.2"],
               "library": REPLAY_SHA, "native_inputs": SYNCLIGHT_SHA,
               "control_digests": {key: value[1] for key, value in WORKBENCH.items()}, "preset_sha256":
                   observations[order[0]]["native"]["first"]["settings_sha256"], "strength": STRENGTH}
    (out / "results.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print(f"Completed in {duration:.2f}s. Calibration {fit}", flush=True)
    if duration > 360:
        raise TimeoutError("Screen exceeded the development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
