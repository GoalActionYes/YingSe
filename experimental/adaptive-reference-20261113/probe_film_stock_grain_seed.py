"""Align the author and replay grain without fitting against either finished image."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from shutil import copyfile

from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_film_stock_working_state import (
    ARCHIVE, ARCHIVE_SHA, AUTHORED, RAW, STRENGTH, digest, guard, native, read_pfm, workspace,
)
from probe_leniwiec_paired_replay import BOUNDS, VIEWS
from probe_leniwiec_single_mapper import score
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from spatial_render import finish_spatial


def seed(filename, width):
    value = 5381
    for byte in reversed(filename.encode("ascii")):
        value = ((value * 33) ^ byte) & 0xffffffff
    return value % max(int(.3 * width), 1)


def file_with_seed(filename, width):
    expected = seed(filename, width)
    for index in range(10000):
        label = f"matched-grain-{index:05d}.tif"
        if seed(label, width) == expected:
            return label, expected
    raise ValueError("No matching grain input name")


def render(cli, old, out, filename):
    workspace(out)
    for name in ("darktablerc", "darktablerc-common", "data.db"):
        copyfile(old / "config" / name, out / "config" / name)
    before = old / "working-linear.tif"
    source = out / filename
    copyfile(before, source)
    identity = digest(before)
    if digest(source) != identity:
        raise ValueError("Film grain check changed the working pixels")
    path, counts = native(cli, source, out, "same-grain")
    if counts != Counter(colorin=1, colorout=1, finalscale=1, filmicrgb=1, grain=1):
        raise ValueError(f"Unexpected grain check modules: {counts}")
    return pixels(path), identity


def run(base, cli, source, out, reverse):
    if digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Unexpected darktable renderer")
    archive = checked_json(base / ARCHIVE / "results.json", ARCHIVE_SHA)
    metadata = json.loads((source / "results.json").read_bytes())
    if metadata["archive_sha256"] != ARCHIVE_SHA or metadata["strength"] != STRENGTH:
        raise ValueError("Wrong frozen experiment")
    out.mkdir()
    report, board = {}, {}
    for target in sorted(BOUNDS, reverse=reverse):
        proof = metadata["native"][target]
        raw, = (base / RAW).glob(f"{target}.*[2g]")
        stage, = (source / target / "raw-on/dump/export").glob("*filmicrgb*in*.pfm")
        if digest(stage) != proof["on"]["stage_sha256"]:
            raise ValueError("Wrong native stage identity")
        width = read_pfm(stage).shape[1]
        label, fixed_seed = file_with_seed(raw.name, width)
        base_record = archive["native"][target]
        original = checked_rgb(base / ARCHIVE / "native" / target / "filmic-base-app.png",
                               base_record["base_sha256"])
        candidate, input_sha = render(cli, source / target / "candidate", out / target / "candidate", label)
        predicted = finish_spatial(original, candidate, STRENGTH)
        png = save(out / target / "on.png", predicted)
        # Direct author replay is scored afterwards, never fed into the candidate.
        author_control, author_input_sha = render(cli, source / target / "author-control",
                                                   out / target / "author-control", label)
        expected = checked_rgb(base / AUTHORED / target / "on-app.png", base_record["styled_sha256"])
        on_guard = guard(author_control, expected)
        truth = finish_spatial(original, expected, STRENGTH)
        areas = areas_for(original, BOUNDS[target])
        old = checked_rgb(source / target / "on.png", proof["outputs"]["on"])
        values = score(original, truth, {"off": original, "on": predicted},
                       {zone: areas[zone] for zone in VIEWS}, on_guard["passed"])
        report[target] = dict(input_name=label, seed=fixed_seed, raw_filename=raw.name, render_sha256=png,
                              candidate_linear_sha256=input_sha, author_linear_sha256=author_input_sha,
                              old_roundtrip=proof["on_replay"], aligned_roundtrip=on_guard,
                              old_score=metadata["results"][target], aligned_score=values)
        board[target] = {"original": original, "old grain seed": old, "matched grain": predicted,
                         "author roundtrip": finish_spatial(original, author_control, STRENGTH),
                         "expected": truth}
    evidence = dict(source_sha256=digest(source / "results.json"), strength=STRENGTH,
                    results=dict(sorted(report.items())),
                    panel_sha256=panel(out / "compare.png", dict(sorted(board.items()))))
    json_to(out / "results.json", json.loads(json.dumps(evidence, sort_keys=True, allow_nan=False)))
    print({name: (row["aligned_roundtrip"]["passed"], row["aligned_score"]["passed"])
           for name, row in sorted(report.items())})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
