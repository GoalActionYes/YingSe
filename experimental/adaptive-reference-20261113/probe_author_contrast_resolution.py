"""Isolate input pixel scale in known contrast-equalizer replay."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from time import monotonic

import numpy as np

from probe_author_contrast_equalizer import contrast_only, native_pair, read_source, source_files
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_darktable_info_balance import output_metrics
from probe_equalizer_hue_replay import regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-resolution-protocol.md")
CASES = ("copyroom-0", "living-0", "home")
PHASES = ("off", "on")


def render_full_original(cli, raw, settings, folder):
    folder.mkdir()
    for name in ("config", "cache"):
        (folder / name).mkdir()
    sidecar = folder / "settings.xmp"
    sidecar.write_bytes(settings)
    dest = folder / "native.png"
    flags = ["--width", "0", "--height", "0", "--hq", "true", "--apply-custom-presets", "false",
             "--icc-type", "srgb", "--core", "--configdir", str(folder / "config"),
             "--cachedir", str(folder / "cache"), "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe",
             "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/png/bpp=8"]
    log = folder / "cli.log"
    with log.open("wb") as stdout:
        process = subprocess.run([*(path.as_posix() for path in (cli, raw, sidecar, dest)), *flags],
                                 stdout=stdout, stderr=subprocess.STDOUT, cwd=cli.parent, timeout=240, check=False)
    active = bool(re.search(r"process\s+CPU \[export\]\s+atrous\b",
                            log.read_text(encoding="utf-8", errors="replace")))
    if process.returncode or not dest.is_file() or active:
        raise RuntimeError(f"Unexpected state in full-size original: {process.returncode}, active={active}")
    return pixels(dest)


def render_pair(cli, source, settings, parent, scores, target, out, reverse):
    out.mkdir()
    full = render_full_original(cli, source, settings["off"], out / "raw-full")
    source_file = out / "input-full.png"
    full_sha = save(source_file, full)
    (out / "png").mkdir()
    frames, proof = native_pair(cli, source_file, settings, out / "png", reverse)
    baseline = checked_rgb(parent / target / "raw" / "off.png", scores["native"]["raw"]["render"]["off"]["pixels_sha256"])
    if np.prod(full.shape[:2]) <= np.prod(baseline.shape[:2]):
        raise RuntimeError(f"The source is not larger than the original comparison for {target}")
    for frame in frames.values():
        if frame.shape != baseline.shape:
            raise RuntimeError(f"Full-size PNG round trip changed output dimensions of {target}")
    return frames, {"source_sha256": full_sha, "input_shape": list(full.shape), "render": proof}


def run(base, cli, parent, parent_sha, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, parent, out)):
        raise ValueError("Native darktable CLI needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    previous = checked_json(parent / "results.json", parent_sha)["targets"]
    out.mkdir()
    _, _, record = read_source(base, out)
    settings = {phase: contrast_only(*record, phase == "on") for phase in PHASES}
    sources = source_files(base)
    order = tuple(reversed(CASES)) if reverse else CASES
    data = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {name: pool.submit(render_pair, cli, sources[name], settings, parent, previous[name],
                                   name, out / name, reverse)
                 for name in order}
        data = {name: task.result() for name, task in tasks.items()}
    cases, tiles = {}, {}
    for name in order:
        full, receipt = data[name]
        prior = previous[name]
        original, native = [checked_rgb(parent / name / "raw" / f"{p}.png",
                                        prior["native"]["raw"]["render"][p]["pixels_sha256"])
                            for p in PHASES]
        expected = finish_spatial(original, native, STRENGTH)
        before = {phase: checked_rgb(parent / f"{name}-known-{phase}.png", prior["known_hashes"][phase])
                  for phase in PHASES}
        after = {phase: finish_spatial(original, full[phase], STRENGTH) for phase in PHASES}
        areas = regions_for(name, original, expected)
        arms = {"1024": before, "native-size": after}
        metrics = {method: output_metrics(original, expected, frames, areas) for method, frames in arms.items()}
        if metrics["1024"] != prior["scores"]["known-png"]:
            raise RuntimeError(f"Frozen comparison did not reproduce for {name}")
        cases[name] = {"sizes": {"analysis": list(original.shape), "full": receipt["input_shape"]},
                       "native": receipt, "eligible_style": int(areas["edited"].sum()) >= 64,
                       "scores": metrics, "hashes": {phase: save(out / f"{name}-full-{phase}.png", image)
                                                       for phase, image in after.items()}}
        tiles[name] = {"input": original, "small PNG": before["on"], "full PNG": after["on"], "RAW answer": expected}
        print(name, {method: result["joint"] for method, result in metrics.items()}, flush=True)
    answer = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "source": parent_sha,
              "cli": CLI_SHAS["5.6.2"], "cases": cases,
              "board": panel(out / "compare.png", dict(sorted(tiles.items())))}
    (out / "results.json").write_text(json.dumps(answer, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print(f"Completed in {duration:.2f}s", flush=True)
    if duration > 360:
        raise TimeoutError("Exceeded fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "parent"):
        parser.add_argument(name, type=Path)
    parser.add_argument("parent_sha")
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
