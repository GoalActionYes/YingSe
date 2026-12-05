"""Test a JPEG-only round-trip guard on a previously unseen display workflow."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from time import monotonic

import numpy as np
from PIL import Image

from probe_author_contrast_equalizer import contrast_only, native_pair, read_source, source_files
from probe_author_contrast_jpeg_curve import CALIBRATION_SHA, DEFAULT_PARAMS, jpeg_source, mapped, summarize
from probe_author_contrast_resolution import CASES, PHASES
from probe_author_contrast_tone_inverse import PARAMS, declared_curve, working_profile
from probe_author_contrast_tone_order import process_log, module_orders
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-filmic-admission-protocol.md")
POSITIVE_SHA = "35f195b2e08b940af899664a7ab7f1268789e14fde69437038413355f89f9519"
LIMIT = .5


def filmic_raw(cli, raw, settings, out, phase, full=False):
    out.mkdir()
    for name in ("config", "cache"):
        (out / name).mkdir()
    xmp, output, log = (out / name for name in ("settings.xmp", "native.png", "cli.log"))
    xmp.write_bytes(settings)
    size, depth = ("0", "16") if full else ("1024", "8")
    flags = ["--width", size, "--height", size, "--hq", "true", "--icc-type", "srgb",
             "--apply-custom-presets", "false", "--core", "--configdir", str(out / "config"),
             "--cachedir", str(out / "cache"), "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe",
             "--conf", "plugins/darkroom/workflow=scene-referred (filmic)",
             "--conf", "write_sidecar_files=never", "--conf", f"plugins/imageio/format/png/bpp={depth}"]
    with log.open("wb") as logfile:
        subprocess.run([*(p.as_posix() for p in (cli, raw, xmp, output)), *flags],
                       cwd=cli.parent, stdout=logfile, stderr=subprocess.STDOUT, check=True, timeout=160)
    stages = list(process_log(log))
    if ("filmicrgb" not in stages or "sigmoid" in stages or ("atrous" in stages) != (phase == "on")
            or (phase == "on" and stages.index("atrous") > stages.index("filmicrgb"))):
        raise ValueError(f"Filmic-only workflow did not run as expected: {stages}")
    with Image.open(output) as opened:
        if full and (max(opened.size) < 4000 or not opened.info.get("icc_profile")):
            raise ValueError("Filmic input source lost size or profile")
    return output


def operation_state(image):
    with Image.open(image) as opened:
        xmp = opened.info.get("XML:com.adobe.xmp", "")
    state = {}
    for row in re.findall(r"<rdf:li\b[^>]*>", xmp, re.S):
        fields = dict(re.findall(r'darktable:(\w+)="([^"]*)"', row))
        if "operation" in fields:
            key = fields["operation"], fields["multi_priority"]
            state[key] = tuple(fields[k] for k in ("enabled", "modversion", "params", "blendop_version", "blendop_params"))
    if not state:
        raise ValueError(f"Missing native module state: {image}")
    return {name: values for (name, instance), values in state.items() if values[0] == "1"}


def verify_state(baseline, rebuilt):
    # Both conditions use the same RAW and v5.0 working pipeline before the display transform.
    old, new = (process_log(path.parent / "cli.log") for path in (baseline, rebuilt))
    mapped = [module if module != "sigmoid" else "filmicrgb" for module in old]
    renamed = {("filmicrgb" if name == "sigmoid" else name): geometry for name, geometry in old.items()}
    if list(new) != mapped or new != renamed:
        raise ValueError(f"Changing the workflow also changed other stages or dimensions in {rebuilt}")
    old_state, new_state = (operation_state(path) for path in (baseline, rebuilt))
    old_state.pop("sigmoid")
    filmic = new_state.pop("filmicrgb")
    if old_state != new_state:
        raise ValueError(f"Workflow also changed unrelated module parameters: {set(old_state) ^ set(new_state)}")
    return {"modules": new, "filmic_settings": filmic[2], "filmic_version": filmic[1]}


def roundtrip(first, second):
    diff = np.abs(first.astype(np.int16) - second)
    return {"mae": float(diff.mean()), "p95": float(np.quantile(diff, .95)), "admitted": bool(diff.mean() <= LIMIT)}


def developments(cli, raw, basic, assumed, profile, inverse, prior, directory, reverse):
    directory.mkdir()
    phases = tuple(reversed(PHASES)) if reverse else PHASES
    references, verified = {}, {}
    for phase in phases:
        rebuilt = filmic_raw(cli, raw, basic[phase], directory / f"raw-{phase}", phase)
        references[phase] = rebuilt
        baseline = prior / "raw" / phase / "native.png"
        verified[phase] = verify_state(baseline, rebuilt)
    if verified["off"]["filmic_settings"] != verified["on"]["filmic_settings"]:
        raise ValueError("Filmic curve changed between off/on controls")
    original = filmic_raw(cli, raw, basic["off"], directory / "source", "off", full=True)
    filmic_state = operation_state(original)["filmicrgb"]
    if filmic_state[2] != verified["off"]["filmic_settings"]:
        raise ValueError("JPEG input uses a different Filmic preset")
    source = directory / "input.jpg"
    input_proof = jpeg_source(original, source)
    direct = directory / "direct"
    direct.mkdir()
    baseline_frames, baseline_proof = native_pair(cli, source, basic, direct, reverse)
    inverse_frames, inverse_proof = mapped(cli, source, assumed, profile, inverse, directory / "inverse", reverse)
    provenance = {"input": input_proof, "reference": {phase: digest(p) for phase, p in references.items()},
                  "raw_controls": verified, "direct": baseline_proof, "inverse": inverse_proof}
    return references, {"direct": baseline_frames, "inverse": inverse_frames}, provenance


def positives(path, prior):
    records = checked_json(path / "results.json", POSITIVE_SHA)["cases"]
    outcomes = {}
    for name in CASES:
        row = records[name]["default"]["arms"]
        original = pixels(prior / name / "raw/off.png")
        images = []
        for arm in ("direct", "matched"):
            rendered = pixels(path / name / "default" / arm / "off/native.png")
            frozen = checked_rgb(path / name / "default" / f"{arm}-off.png", row[arm]["hashes"]["off"])
            np.testing.assert_array_equal(finish_spatial(original, rendered, STRENGTH), frozen)
            images.append(rendered)
        outcomes[name] = {**roundtrip(*images), "matched_full_pass": row["matched"]["full_pass"]}
    return outcomes


def run(base, cli, prior, calibration, jpeg, table, out, reverse):
    start = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, prior, calibration, jpeg, table, out)):
        raise ValueError("Native renderer needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    profile = working_profile(base)
    archive = checked_json(calibration / "results.json", CALIBRATION_SHA)["calibration"]
    check(calibration / "calibration/inverse.npy", archive["inverse"])
    inverse = np.load(calibration / "calibration/inverse.npy", allow_pickle=False)
    out.mkdir()
    _, _, edit = read_source(base, out)
    v50 = module_orders(table)["native"]
    basic = {phase: contrast_only(*edit, phase == "on") for phase in PHASES}
    assumed = {phase: declared_curve(packet, v50).replace(PARAMS.encode("ascii"), DEFAULT_PARAMS.encode("ascii"))
               for phase, packet in basic.items()}
    sources = source_files(base)
    order = tuple(reversed(CASES)) if reverse else CASES
    report, pictures = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name: pool.submit(developments, cli, sources[name], basic, assumed, profile, inverse,
                                 prior / name, out / name, reverse) for name in order}
        entries = {name: jobs[name].result() for name in order}
    for name in order:
        targets, arms, proof = entries[name]
        original, edit = [pixels(targets[phase]) for phase in PHASES]
        candidate = roundtrip(arms["direct"]["off"], arms["inverse"]["off"])
        expected = finish_spatial(original, edit, STRENGTH)
        rows, images = summarize(arms, original, expected, out / name, name)
        losses = rows["inverse"]["new_failed_regions_vs_direct"]
        dropped = rows["direct"]["full_pass"] and not rows["inverse"]["full_pass"]
        report[name] = {"roundtrip": candidate, "arms": rows, "provenance": proof,
                        "false_admission": bool(candidate["admitted"] and (losses or dropped))}
        pictures[name] = {"input": original, "direct": images["direct"]["on"], "assume sigmoid": images["inverse"]["on"],
                          "Filmic RAW answer": expected}
        print(name, candidate, {arm: row["full_pass"] for arm, row in rows.items()}, losses, flush=True)
    elapsed = monotonic() - start
    if elapsed > 480:
        raise TimeoutError("Exceeded fixed eight-minute experiment budget")
    result = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "inverse": archive["inverse"],
              "qualified_control": positives(jpeg, prior), "cases": report,
              "board": panel(out / "compare.png", dict(sorted(pictures.items())))}
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "prior", "calibration", "jpeg", "table", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
