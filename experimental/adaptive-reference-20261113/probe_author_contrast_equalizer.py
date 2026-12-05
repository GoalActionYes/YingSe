"""Verify one published multiscale contrast edit on RAW and on rendered RGB input."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from time import monotonic
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import torch

from audit_playraw_sky_xmp import DT, payload
from probe_commons_authored_portrait_replay import admit
from probe_darktable_author_color_equalizer import preset
from probe_darktable_author_wheel_portability import HOME_SHA
from probe_darktable_embedded_history_replay import CLI_SHAS, render
from probe_darktable_info_balance import attribute, output_metrics
from probe_equalizer_crossed_capture import COHORT, INPUTS
from probe_equalizer_hue_replay import regions_for
from probe_gros_local_editor_channel import serving
from probe_luma_chroma_decouple import LUMA
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import (
    CHECKPOINT, STRENGTH, Case, Picture, export_cases, read_export, research13, stable,
)
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-equalizer-protocol.md")
ARCHIVE = "darktable-contrast-author-source-20261205/darktable.info-04.ORF.zip"
ARCHIVE_SHA = "26e0617a18d9a95f63940ff9bfe3f1130a52498a7e6da19e85a9d686e677e8db"
ORIGINAL = "darktable.info-04.ORF"
PHASES = ("off", "on")


def read_source(base, out):
    path = base / ARCHIVE
    check(path, ARCHIVE_SHA)
    raw = out / ORIGINAL
    with ZipFile(path) as archive:
        if {row.filename: row.file_size for row in archive.infolist()} != {ORIGINAL: 14050204, ORIGINAL + ".xmp": 10662}:
            raise ValueError("Unexpected public ZIP contents")
        raw.write_bytes(archive.read(ORIGINAL))
        packet = archive.read(ORIGINAL + ".xmp")
    xml = ElementTree.fromstring(packet)
    end, = [int(node.attrib[DT + "history_end"]) for node in xml.iter() if DT + "history_end" in node.attrib]
    rows = [node.attrib for node in xml.iter() if node.get(DT + "operation") == "atrous"
            and int(node.attrib[DT + "num"]) < end]
    if not rows or {item[DT + "multi_priority"] for item in rows} != {"0"}:
        raise ValueError("The published operation is missing or ambiguous")
    latest = max(rows, key=lambda item: int(item[DT + "num"]))
    params, blend = [payload(latest[DT + field]) for field in ("params", "blendop_params")]
    if (latest[DT + "enabled"], latest[DT + "modversion"], latest[DT + "blendop_version"],
            len(params), len(blend), blend[:4]) != ("1", "2", "14", 248, 420, bytes(4)):
        raise ValueError("Unexpected contrast settings or a source-bound brush")
    token = f'darktable:num="{latest[DT + "num"]}"'.encode()
    tags = re.findall(rb"<rdf:li\b[^>]*>", packet, re.DOTALL)
    tag, = [item for item in tags if token in item and b'darktable:operation="atrous"' in item]
    return raw, {"off": packet.replace(tag, attribute(tag, "enabled", b"0"), 1), "on": packet}, (params, blend)


def contrast_only(params, blend, active):
    return (preset(params, blend, active).replace(b'operation="colorequal"', b'operation="atrous"')
                                         .replace(b'modversion="4"', b'modversion="2"'))


def native(cli, source, settings, work, enabled):
    artifact, receipt = render(cli, source, settings, work)
    log = (work / "cli.log").read_text(encoding="utf-8", errors="replace")
    active = bool(re.search(r"process\s+CPU \[export\]\s+atrous\b", log))
    if artifact is None or active != enabled:
        raise RuntimeError(f"Unexpected native operation state in {work}: {receipt['exit_code']}, active={active}")
    return artifact, {**receipt, "module_active": active}


def native_pair(cli, source, settings, out, reverse):
    order = tuple(reversed(PHASES)) if reverse else PHASES
    frames, receipts = {}, {}
    for phase in order:
        frame, proof = native(cli, source, settings[phase], out / phase, phase == "on")
        frames[phase] = frame
        receipts[phase] = {**proof, "pixels_sha256": save(out / f"{phase}.png", frame)}
    fit, aligned = admit(frames["off"], frames["on"])
    if not aligned:
        raise ValueError(f"Native before and after did not align in {out}")
    return frames, {"render": receipts, "geometry": fit}


def apply_in_both_spaces(cli, raw, settings, out, reverse):
    out.mkdir()
    (out / "raw").mkdir()
    (out / "png").mkdir()
    raw_frames, raw_proof = native_pair(cli, raw, settings, out / "raw", reverse)
    source = out / "raw" / "off.png"
    from_png, png_proof = native_pair(cli, source, settings, out / "png", reverse)
    for frame in from_png.values():
        if frame.shape != raw_frames["off"].shape:
            raise RuntimeError("The PNG round trip changed dimension")
    return raw_frames, from_png, {"raw": raw_proof, "png": png_proof}


def source_files(base):
    folder = base / "mit-raw-crossed-opposed-source-a"
    records = checked_json(folder / "sources.json", INPUTS)
    paths = {entry["key"]: folder / entry["file"] for entry in records}
    if set(paths) != set(COHORT):
        raise ValueError("Incorrect captured group")
    for entry in records:
        check(paths[entry["key"]], entry["sha256"])
    paths["home"] = base / "pixls-creator-gold200-source-a/home.ARW"
    check(paths["home"], HOME_SHA)
    return paths


def luma_change(original, changed):
    delta = (changed.astype(np.int16) - original) @ LUMA
    return {"whole_signed_mean": float(delta.mean()),
            "whole_abs_mean": float(np.abs(delta).mean()),
            "neighbor_change": float((np.abs(np.diff(delta, axis=0)).mean() +
                                       np.abs(np.diff(delta, axis=1)).mean()) / 2)}


def scored_board(out, source, targets, reverse):
    selected = sorted(targets, reverse=reverse)
    cases, runs, scores, boards = {}, {}, {}, {}

    def picture(root, state, provenance):
        return Picture(root / f"{state}.png", provenance["render"][state]["pixels_sha256"])

    master, master_proof = source
    for name in selected:
        _, _, proof = targets[name]
        cases[name] = Case(picture(out / name / "raw", "off", proof["raw"]),
                           {state: picture(out / "author", state, master_proof) for state in PHASES}, {})
    for version, factory in (("stable", stable), ("13", research13)):
        with serving(factory(out / version / "session")) as server:
            runs[version] = export_cases(server, out / version, cases)
    for name in selected:
        raw, ready, proof = targets[name]
        original = raw["off"]
        expected = finish_spatial(original, raw["on"], STRENGTH)
        np_flash = finish_spatial(original, ready["on"], STRENGTH)
        neutral = finish_spatial(original, ready["off"], STRENGTH)
        areas = regions_for(name, original, expected)
        reads = {"known-png": {"off": neutral, "on": np_flash}}
        for version, run in runs.items():
            key = cases[name].target.sha256
            identity_path = out / version / f"identity-{key}.png"
            np.testing.assert_array_equal(read_export(identity_path, run["identities"][key], original.shape), original)
            reads[version] = {
                state: read_export(out / version / "cases" / name / f"{state}.png", result["output"], original.shape)
                for state, result in run["outputs"][name].items()
            }
        hashes = {state: save(out / f"{name}-known-{state}.png", image) for state, image in reads["known-png"].items()}
        metrics = {method: output_metrics(original, expected, arm, areas) for method, arm in reads.items()}
        count = int(areas["edited"].sum())
        scores[name] = {"eligible_style": count >= 64, "edited_pixels": count, "expected": save(out / f"{name}-expected.png", expected),
                        "known_hashes": hashes, "native": proof, "luma": luma_change(original, expected),
                        "scores": metrics, "ordinary_outputs": {v: run["outputs"][name] for v, run in runs.items()}}
        boards[name] = {"original": original, "stable": reads["stable"]["on"], "13": reads["13"]["on"],
                        "known operation": np_flash, "raw answer": expected}
        print(name, count, {name: v["joint"] for name, v in metrics.items()}, flush=True)
    boards["author"] = {"source before": master["off"], "source after": master["on"]}
    return scores, panel(out / "compare.png", dict(sorted(boards.items())))


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Native darktable CLI needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    torch.set_num_threads(4)
    out.mkdir()
    raw, original_settings, record = read_source(base, out)
    (out / "author").mkdir()
    author = native_pair(cli, raw, original_settings, out / "author", reverse)
    reference = finish_spatial(author[0]["off"], author[0]["on"], STRENGTH)
    source_signal = int((np.abs(np.subtract(reference, author[0]["off"], dtype=np.int16)).mean(axis=2) >= 3).sum())
    print("Source qualifying pixels", source_signal, flush=True)
    grade = {state: contrast_only(*record, state == "on") for state in PHASES}
    summary, board = {}, None
    if source_signal >= 64:
        captures = source_files(base)
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = {name: pool.submit(apply_in_both_spaces, cli, captures[name], grade, out / name, reverse)
                     for name in sorted(captures, reverse=reverse)}
            outcomes = {name: task.result() for name, task in tasks.items()}
        summary, board = scored_board(out, author, outcomes, reverse)
    receipt = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "archive": ARCHIVE_SHA,
               "cli": CLI_SHAS["5.6.2"], "source": author[1], "source_edit_pixels": source_signal,
               "checkpoint": CHECKPOINT, "strength": STRENGTH, "targets": summary, "board": board}
    (out / "results.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    elapsed = monotonic() - start
    print(f"Completed in {elapsed:.2f}s", flush=True)
    if elapsed > 480:
        raise TimeoutError("Exceeded fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
