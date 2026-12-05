"""Isolate the order of sigmoid and contrast equalizer in the native RAW pipeline."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from time import monotonic

import numpy as np

from probe_author_contrast_equalizer import contrast_only, native_pair, read_source, source_files
from probe_author_contrast_precision import PARENT_SHA
from probe_author_contrast_resolution import CASES, PHASES
from probe_darktable_embedded_history_replay import CLI_SHAS
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-tone-order-protocol.md")
TABLE_SHA = "786e99c941050a5b9c9d0a301c9f97ac1e43472466fae210fe4ca72d7beeef3b"
PNG_SHA = "6d78511d8b8b8976414f160e02d8d752df03e60d9db9f359123f455516238dae"
ARMS = ("native", "after-sigmoid")
KEY_AREAS = {"copyroom-0": "pale", "home": "cheek_left"}


def module_orders(source):
    check(source, TABLE_SHA)
    section, = re.findall(r"const dt_iop_order_entry_t v50_order\[\] = \{(.*?)^\};",
                          source.read_text(encoding="utf-8"), re.S | re.M)
    modules = re.findall(r'^\s*\{\s*\{[^}]+\},\s*"([a-zA-Z0-9_]+)",\s*0\s*\}', section, re.M)
    if not modules or len(set(modules)) != len(modules) or (modules[0], modules[-1]) != ("rawprepare", "gamma"):
        raise ValueError("Invalid v5.0 RAW module table")
    after_sigmoid = [name for name in modules if name != "atrous"]
    after_sigmoid.insert(after_sigmoid.index("sigmoid") + 1, "atrous")
    return {"native": modules, "after-sigmoid": after_sigmoid}


def with_order(packet, modules):
    marker = b'darktable:iop_order_version="2"'
    if packet.count(marker) != 1:
        raise ValueError("Unexpected source order")
    encoded = ",".join(f"{name},0" for name in modules).encode("ascii")
    return packet.replace(marker, b'darktable:iop_order_version="0" darktable:iop_order_list="' + encoded + b'"')


def process_log(path):
    pattern = r"process\s+CPU \[export\]\s+(\S+)\s+\d+\s+\(.*?\)\s+(\d+)x(\d+) sc=([0-9.]+)"
    entries = re.findall(pattern, path.read_text(encoding="utf-8", errors="replace"))
    return {name: (int(width), int(height), float(scale)) for name, width, height, scale in entries}


def replay(cli, source, settings, folder, reverse):
    folder.mkdir()
    arms = ("after-sigmoid", "native") if reverse else ARMS
    images, receipts, logs = {}, {}, {}
    for arm in arms:
        work = folder / arm
        work.mkdir()
        images[arm], receipts[arm] = native_pair(cli, source, settings[arm], work, reverse)
        logs[arm] = {phase: process_log(work / phase / "cli.log") for phase in PHASES}
    for phase in PHASES:
        baseline = list(logs["native"][phase])
        expected = [name for name in baseline if name != "atrous"]
        sigmoid = expected.index("sigmoid")
        if phase == "on":
            if baseline.index("sigmoid") - baseline.index("atrous") != 1:
                raise ValueError(f"Default active modules are unexpected: {logs}")
            expected.insert(sigmoid + 1, "atrous")
        if expected != list(logs["after-sigmoid"][phase]) or logs["native"][phase] != logs["after-sigmoid"][phase]:
            raise ValueError(f"Reordered execution changed other modules or working dimensions: {logs}")
    for arm in arms:
        for name in ("atrous", "sigmoid"):
            size = logs[arm]["on"][name]
            if max(size[:2]) <= 1024 or size[2] != 1:
                raise ValueError(f"Unexpected pixel scale for {name}: {size}")
        receipts[arm]["executed"] = {phase: [[name, *size] for name, size in records.items()]
                                      for phase, records in logs[arm].items()}
    np.testing.assert_array_equal(images["native"]["off"], images["after-sigmoid"]["off"])
    return images, receipts


def explained(normal, moved, png, masks):
    answers = {}
    changes = {name: frames["on"].astype(np.int32) - frames["off"] for name, frames in
               (("native", normal), ("after", moved), ("png", png))}
    for name, region in masks.items():
        if region.sum() < 64:
            continue
        actual = (changes["png"] - changes["native"])[region]
        predicted = (changes["after"] - changes["native"])[region]
        original_mae = float(np.abs(actual).mean())
        residual = float(np.abs(actual - predicted).mean())
        magnitude = np.sum(actual * actual)
        answers[name] = {"pixels": int(region.sum()), "png_to_native": original_mae, "png_to_reordered": residual,
                         "fraction_explained": 1 - residual / original_mae if original_mae else None,
                         "projection": float(np.sum(actual * predicted) / magnitude) if magnitude else None}
    return answers


def run(base, cli, parent, png, table, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, parent, png, table, out)):
        raise ValueError("Native renderer needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    raw_records = checked_json(parent / "results.json", PARENT_SHA)["targets"]
    png_records = checked_json(png / "results.json", PNG_SHA)["cases"]
    out.mkdir()
    _, _, record = read_source(base, out)
    settings = {arm: {phase: with_order(contrast_only(*record, phase == "on"), order) for phase in PHASES}
                for arm, order in module_orders(table).items()}
    sources = source_files(base)
    order = tuple(reversed(CASES)) if reverse else CASES
    results, board = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {name: pool.submit(replay, cli, sources[name], settings, out / name, reverse) for name in order}
        for name in order:
            frames, proof = tasks[name].result()
            raw = raw_records[name]["native"]["raw"]["render"]
            for phase in PHASES:
                if raw[phase]["pixels_sha256"] != proof["native"]["render"][phase]["pixels_sha256"]:
                    raise ValueError(f"Custom native order did not reproduce the frozen pixels: {name} {phase}")
            original = frames["native"]["off"]
            images = {arm: {phase: finish_spatial(original, image, STRENGTH) for phase, image in phases.items()}
                      for arm, phases in frames.items()}
            images["png16"] = {phase: checked_rgb(png / name / f"16-{phase}.png", png_records[name]["hashes"]["16"][phase])
                               for phase in PHASES}
            target = images["native"]["on"]
            masks = regions_for(name, original, target)
            scores = {arm: output_metrics(original, target, phases, masks) for arm, phases in images.items()}
            decomposition = explained(images["native"], images["after-sigmoid"], images["png16"], masks)
            key = decomposition.get(KEY_AREAS.get(name))
            attributed = key is not None and key["fraction_explained"] is not None and key["fraction_explained"] >= .75
            attributed = attributed and key["projection"] > 0
            moved = images["after-sigmoid"]["on"]
            results[name] = {"native": proof, "scores": scores, "decomposition": decomposition,
                             "primary_explained": attributed, "reordered_at_80_sha256": save(out / name / "moved.png", moved)}
            board[name] = {"input": original, "contrast before tone": target,
                           "contrast after tone": moved, "ordinary PNG": images["png16"]["on"]}
            print(name, "scope at primary area", key, "joint", {arm: s["joint"] for arm, s in scores.items()}, flush=True)
    duration = monotonic() - start
    if duration > 360:
        raise TimeoutError("Exceeded the fixed development budget")
    packet = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "cli": CLI_SHAS["5.6.2"],
              "raw_source": PARENT_SHA, "png_source": PNG_SHA, "table": TABLE_SHA,
              "board": panel(out / "compare.png", dict(sorted(board.items()))), "cases": results}
    (out / "results.json").write_text(json.dumps(packet, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Completed in {duration:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "parent", "png", "table", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
