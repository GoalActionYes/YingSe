"""Isolate the effect of the lens correction embedded in two author JPEGs."""

from argparse import ArgumentParser
from pathlib import Path
import re
from struct import unpack_from

import cv2
import numpy as np

from audit_variable_lighting_author_warmth import payload, standard_xmp
from probe_darktable_embedded_history_replay import CLI_SHAS, RAW_SHA, measure, pixels, render, switch_off
from probe_portrait_published_edits import diagnose_alignment
from probe_target_mirror_chroma import checked_rgb, json_to, panel, save
from probe_playraw_neighborhood_tone_replay import read_record
from probe_warmer_author_choice import access
from render_rawtherapee_sky_pair import check


PREVIOUS = "darktable-562-embedded-replay-20261204-a"
PREVIOUS_SHA = "80465ac6419a84a20f313b2f13c5b1d0bd15e9d8e0bb783b56a6551db9590323"


def use_saved_lens(packet):
    lens_rows = [row for row in re.findall(rb"<rdf:li\b[^>]*>", packet, re.DOTALL)
                 if b'darktable:operation="lens"' in row and b'darktable:enabled="1"' in row]
    if len(lens_rows) != 1 or b'darktable:modversion="10"' not in lens_rows[0]:
        raise ValueError("Expected one enabled version 10 lens record")
    original, = lens_rows
    match = re.search(rb'\bdarktable:params="([^"]+)"', original)
    if match is None:
        raise ValueError("Missing lens parameter block")
    data = payload(match[1].decode("ascii"))
    initialized = 332
    if len(data) != 356 or unpack_from("<i", data)[0] != 1 or data[initialized:initialized+4] != bytes(4):
        raise ValueError("Expected the saved automatic Lensfun settings")
    changed = data[:initialized] + b"\x01" + data[initialized+1:]
    updated = original[:match.start(1)] + changed.hex().encode("ascii") + original[match.end(1):]
    return packet.replace(original, updated, 1)


def compare_geometry(frame, published):
    aligned = diagnose_alignment(frame, published)
    tile_shifts = []
    window = cv2.createHanningWindow((176, 176), cv2.CV_32F)
    gray = [cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).astype(np.float32) for image in (frame, published)]
    for y in (256, 512, 768):
        for x in (170, 341, 512):
            sampled = [np.ascontiguousarray(image[y-88:y+88, x-88:x+88]) for image in gray]
            if any(tile.shape != window.shape for tile in sampled):
                raise ValueError("Tile outside the fixed comparison geometry")
            shift, response = cv2.phaseCorrelate(*sampled, window)
            tile_shifts.append({"center": [x, y], "shift": list(shift), "response": response})
    return {"aligned": aligned, "tile_shifts": tile_shifts, "coordinate_pass": aligned["gradient_cosine"] >= .97,
            "regions": measure(frame, published)}


def run(base, cli, output, reverse, arm):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, output)):
        raise ValueError("Use absolute ASCII CLI paths")
    source = base / "warmer-author-choice-source"
    raw = base / "pixls-creator-gold200-source-a/statue.NEF"
    previous = base / PREVIOUS
    prior = read_record(previous / "evidence.json", PREVIOUS_SHA)
    access(source)
    check(raw, RAW_SHA)
    check(cli, CLI_SHAS["5.6.2"])
    output.mkdir()
    cases, boards = {}, {}
    for name in (["simple", "complex"] if reverse else ["complex", "simple"]):
        jpeg = source / f"portrait-{name}.jpg"
        baseline = prior["cases"][name]["renders"]["embedded"]
        on = checked_rgb(previous / f"{name}-embedded.png", baseline["png_sha256"])
        published = pixels(jpeg, on.shape[1::-1])
        packet, _, _ = standard_xmp(jpeg.read_bytes())
        settings = use_saved_lens(packet) if arm == "saved" else switch_off(packet, "lens")
        result, receipt = render(cli, raw, settings, output / f"{name}-lens-{arm}")
        case = {"on_png_sha256": baseline["png_sha256"], "on": compare_geometry(on, published), f"{arm}_render": receipt}
        cases[name] = case
        if result is None:
            break
        receipt["png_sha256"] = save(output / f"{name}-lens-{arm}.png", result)
        case["same_size"] = result.shape == on.shape
        if case["same_size"]:
            scores = compare_geometry(result, published)
            case[arm] = scores
            case[f"{arm}_faithful"] = bool(scores["coordinate_pass"]
                                           and all(row["mae"] <= 3 for row in scores["regions"].values()))
        boards[name] = {"published": published, "lens on": on, f"lens {arm}": result}
    board_sha = panel(output / "compare.png", dict(sorted(boards.items()))) if boards else None
    json_to(output / "evidence.json", {"previous_sha256": PREVIOUS_SHA, "raw_sha256": RAW_SHA,
                                     "cli_sha256": CLI_SHAS["5.6.2"], "board_sha256": board_sha,
                                     "cases": dict(sorted(cases.items()))})
    print({name: (case[f"{arm}_render"]["exit_code"], case.get(arm, {}).get("coordinate_pass"),
                  case.get(f"{arm}_faithful")) for name, case in cases.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--arm", choices=("off", "saved"), default="off")
    args = parser.parse_args()
    run(args.base.absolute(), args.cli.absolute(), args.output.absolute(), args.reverse, args.arm)
