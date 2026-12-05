"""Compare original-size 8- and 16-bit PNG replay of an authored contrast edit."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
from time import monotonic

import numpy as np
from PIL import Image

from probe_author_contrast_equalizer import contrast_only, native_pair, read_source, source_files
from probe_author_contrast_resolution import CASES, PHASES
from probe_darktable_embedded_history_replay import CLI_SHAS
from probe_darktable_info_balance import output_metrics, passed_image
from probe_equalizer_hue_replay import regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-precision-protocol.md")
PARENT_SHA = "14ac52acaaf4823f40375bb977cf0c7da451b8c54783deb271a9159b478f3007"
RESOLUTION_SHA = "aa7b448b2e333a124eefa7baf22c6813e082e1fb01315247667427375db3ed66"


def export_original(cli, raw, xmp, work, depth):
    work.mkdir(parents=True)
    config, cache = work / "config", work / "cache"
    config.mkdir()
    cache.mkdir()
    sidecar, target, log = (work / name for name in ("settings.xmp", "input.png", "cli.log"))
    sidecar.write_bytes(xmp)
    flags = ["--width", "0", "--height", "0", "--hq", "true", "--apply-custom-presets", "false",
             "--icc-type", "srgb", "--core", "--configdir", str(config), "--cachedir", str(cache),
             "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe",
             "--conf", "write_sidecar_files=never", "--conf", f"plugins/imageio/format/png/bpp={depth}"]
    command = [*(path.as_posix() for path in (cli, raw, sidecar, target)), *flags]
    with log.open("wb") as stdout:
        subprocess.run(command, stdout=stdout, stderr=subprocess.STDOUT, cwd=cli.parent, timeout=150, check=True)
    if re.search(r"process\s+CPU \[export\]\s+atrous\b", log.read_text(encoding="utf-8", errors="replace")):
        raise RuntimeError(f"Original source unexpectedly applied the edit: {work}")
    with target.open("rb") as source:
        header = source.read(29)
    if header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR":
        raise ValueError(f"Unexpected PNG header: {target}")
    width, height, actual, mode = struct.unpack(">IIBB", header[16:26])
    if (actual, mode) != (depth, 2):
        raise ValueError(f"Unexpected RGB PNG depth and color type: {actual}, {mode}")
    with Image.open(target) as png:
        profile = png.info.get("icc_profile")
    if not profile or profile[36:40] != b"acsp":
        raise ValueError(f"No embedded sRGB output profile: {target}")
    # ICC.1 table 17 dedicates bytes 24–35 to the profile creation timestamp.
    color_identity = profile[:24] + bytes(12) + profile[36:]
    return target, {"size": [width, height], "depth": actual, "icc_sha256": sha256(color_identity).hexdigest()}


def run_case(cli, raw, settings, original, work, reverse):
    depths = (16, 8) if reverse else (8, 16)
    phases, proofs = {}, {}
    for depth in depths:
        key = str(depth)
        source, proof = export_original(cli, raw, settings["off"], work / key / "source", depth)
        proof["sha256"] = digest(source)
        replay = work / key / "replay"
        replay.mkdir()
        frames, rendered = native_pair(cli, source, settings, replay, reverse)
        if any(image.shape != original.shape for image in frames.values()):
            raise RuntimeError(f"Compared renders changed output dimensions: {replay}")
        sequences = {}
        for phase in PHASES:
            log = (replay / phase / "cli.log").read_text(encoding="utf-8", errors="replace")
            sequences[phase] = re.findall(r"process\s+CPU \[export\]\s+(\S+)", log)
        proofs[key] = {"input": proof, "output": rendered, "processing_modules": sequences}
        phases[key] = {phase: finish_spatial(original, image, STRENGTH) for phase, image in frames.items()}
    low, high = (proofs[key]["input"] for key in ("8", "16"))
    if low["size"] != high["size"] or low["icc_sha256"] != high["icc_sha256"]:
        raise RuntimeError(f"The two encodings have unequal sizes or profiles: {work}")
    width, height = low["size"]
    if width * height <= original.shape[0] * original.shape[1]:
        raise RuntimeError(f"Input PNG was not rendered at the original size: {work}")
    if proofs["8"]["processing_modules"] != proofs["16"]["processing_modules"]:
        raise RuntimeError(f"The PNG decoder selected a different processing pipeline: {work}")
    return phases, proofs


def summarize(original, expected, arms, prior, target, folder):
    areas = regions_for(target, original, expected)
    scores = {depth: output_metrics(original, expected, phases, areas) for depth, phases in arms.items()}
    delta = {}
    losses = []
    for phase, rows in scores["8"]["results"].items():
        for region in scores["8"]["passing_regions"]:
            low, high = rows[region], scores["16"]["results"][phase][region]
            if passed_image({region: low}) and not passed_image({region: high}):
                losses.append([phase, region])
        difference = arms["16"]["off" if phase == "off" else "on"].astype(np.int16)
        difference -= arms["8"]["off" if phase == "off" else "on"]
        if phase == "response":
            difference -= arms["16"]["off"].astype(np.int16) - arms["8"]["off"].astype(np.int16)
        delta[phase] = {key: float(np.abs(difference[mask]).mean()) for key, mask in areas.items() if mask.any()}
    hashes = {depth: {phase: save(folder / f"{depth}-{phase}.png", frames[phase]) for phase in PHASES}
              for depth, frames in arms.items()}
    return {"scores": scores, "new_failed_regions": losses, "delta_16_vs_8": delta,
            "prior_8bit_scores_equal": scores["8"] == prior["scores"]["native-size"], "hashes": hashes}


def run(base, cli, parent, previous, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, parent, previous, out)):
        raise ValueError("Native renderer needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    raw_receipts = checked_json(parent / "results.json", PARENT_SHA)["targets"]
    old_receipts = checked_json(previous / "results.json", RESOLUTION_SHA)["cases"]
    out.mkdir()
    _, _, edit = read_source(base, out)
    settings = {phase: contrast_only(*edit, phase == "on") for phase in PHASES}
    raw_paths = source_files(base)
    order = tuple(reversed(CASES)) if reverse else CASES
    answer, boards = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        inputs = {}
        for target in order:
            proof = raw_receipts[target]["native"]["raw"]["render"]
            original, edited = [checked_rgb(parent / target / "raw" / f"{phase}.png", proof[phase]["pixels_sha256"])
                                for phase in PHASES]
            expected = finish_spatial(original, edited, STRENGTH)
            task = pool.submit(run_case, cli, raw_paths[target], settings, original, out / target, reverse)
            inputs[target] = original, expected, task
        for target in order:
            original, expected, task = inputs[target]
            arms, proof = task.result()
            result = summarize(original, expected, arms, old_receipts[target], target, out / target)
            answer[target] = {**result, "native": proof}
            boards[target] = {"input": original, "8-bit PNG": arms["8"]["on"], "16-bit PNG": arms["16"]["on"],
                              "RAW answer": expected}
            print(target, {depth: scores["joint"] for depth, scores in result["scores"].items()}, flush=True)
    packet = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "source": PARENT_SHA,
              "previous": RESOLUTION_SHA, "cli": CLI_SHAS["5.6.2"], "cases": answer,
              "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(packet, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print(f"Completed in {duration:.2f}s", flush=True)
    if duration > 360:
        raise TimeoutError("Exceeded fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "parent", "previous", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
