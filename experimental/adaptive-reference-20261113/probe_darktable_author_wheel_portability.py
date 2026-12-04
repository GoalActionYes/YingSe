"""Isolate an authored color balance change and check its ordinary-image portability."""

from argparse import ArgumentParser
import json
from pathlib import Path
import re
from xml.etree import ElementTree

import numpy as np

from audit_variable_lighting_author_warmth import payload, standard_xmp
from probe_darktable_embedded_history_replay import CLI_SHAS, RAW_SHA, REGIONS, pixels, render
from probe_darktable_lens_geometry import use_saved_lens
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import get_areas, measure
from probe_playraw_neighborhood_tone_replay import read_record
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmer_author_choice import access
from probe_warmth_development_workbench import Case, Picture, STRENGTH, export_cases, read_export, research13
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


HOME_SHA = "dd5c2d43dda3aca84db1420e9ad403904d737e498e45da6f7904487d45839044"
SAVED_SHA = "5c8781a9b2695f90a464d8f6712bec9dd4d05fc9912f80b700115a72678d7cfe"
REGION_FILE = Path(__file__).with_name("pixls-creator-gold200-regions.json")
DT = "{http://darktable.sf.net/}"


def color_row(packet):
    rows = [row for row in re.findall(rb"<rdf:li\b[^>]*>", packet, re.DOTALL)
            if b'darktable:operation="colorbalancergb"' in row and b'darktable:enabled="1"' in row]
    entries = [item.attrib for item in ElementTree.fromstring(packet).iter()
               if item.get(DT + "operation") == "colorbalancergb"]
    if len(rows) != 1 or len(entries) != 1:
        raise ValueError("Expected one recorded color balance instance")
    entry, = entries
    params, blend = (payload(entry[DT + key]) for key in ("params", "blendop_params"))
    if (entry[DT + "modversion"], entry[DT + "blendop_version"], len(params), len(blend), blend[:4]) != (
            "5", "14", 132, 420, bytes(4)):
        raise ValueError("Unexpected color balance format or a user mask")
    return rows[0], params, blend


def replace_params(xml, params):
    return re.sub(rb'\bdarktable:params="[^"]+"', b'darktable:params="' + params.hex().encode("ascii") + b'"', xml, count=1)


def standalone(params, blend, enabled):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:darktable="http://darktable.sf.net/"
    darktable:xmp_version="5" darktable:history_end="1" darktable:iop_order_version="2">
   <darktable:history><rdf:Seq><rdf:li darktable:num="0" darktable:operation="colorbalancergb"
     darktable:modversion="5" darktable:enabled="{int(enabled)}" darktable:params="{params.hex()}"
     darktable:blendop_version="14" darktable:blendop_params="{blend.hex()}"
     darktable:multi_priority="0" darktable:multi_name="" /></rdf:Seq></darktable:history>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>""".encode("ascii")


def checked_render(cli, source, profile, root, label, proofs):
    image, receipt = render(cli, source, profile, root / label)
    proofs[label] = receipt
    if image is None:
        json_to(root / "partial-evidence.json", proofs)
        raise RuntimeError(f"Darktable did not produce {label}: {receipt['exit_code']}")
    log = (root / label / "cli.log").read_text(encoding="utf-8", errors="replace")
    receipt["color_balance_ran"] = bool(re.search(r"process\s+CPU \[export\]\s+colorbalancergb\b", log))
    if receipt["color_balance_ran"] != (not label.endswith("-off")):
        raise ValueError(f"Unexpected color balance pipeline for {label}")
    receipt["png_sha256"] = save(root / f"{label}.png", image)
    return image


def score_target(original, expected, frames, areas):
    scores = {role: {zone: measure(frame, original, expected[role], mask) for zone, mask in areas.items()}
              for role, frame in frames.items()}
    scores["revision_delta"] = {zone: measure(frames["simple"], expected["complex"], expected["simple"], mask,
                                               before=frames["complex"]) for zone, mask in areas.items()}
    interior = ((original >= 16) & (original <= 239)).all(axis=-1)
    endpoint = {}
    for role, frame in frames.items():
        new = ((frame == 0) | (frame == 255)).any(axis=-1)
        endpoint[role] = {zone: float(new[mask & interior].mean()) for zone, mask in areas.items() if (mask & interior).any()}
    return {"scores": scores, "new_endpoints": endpoint,
            "passed": all(passed_image(rows) for rows in scores.values())
                      and all(rate <= .02 for rows in endpoint.values() for rate in rows.values())}


def run(base, cli, output, reverse):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, output)):
        raise ValueError("Use absolute ASCII CLI paths")
    source = base / "warmer-author-choice-source"
    raw_dir = base / "pixls-creator-gold200-source-a"
    saved_dir = base / "darktable-lens-saved-20261204-a"
    saved = read_record(saved_dir / "evidence.json", SAVED_SHA)
    access(source)
    check(cli, CLI_SHAS["5.6.2"])
    check(raw_dir / "statue.NEF", RAW_SHA)
    check(raw_dir / "home.ARW", HOME_SHA)
    jpeg = {role: source / f"portrait-{role}.jpg" for role in ("complex", "simple")}
    packets = {role: standard_xmp(path.read_bytes())[0] for role, path in jpeg.items()}
    early, late = (color_row(packets[role]) for role in jpeg)
    if early[2] != late[2] or early[1] == late[1]:
        raise ValueError("The author's programs must differ only in the copied color balance parameters")
    output.mkdir()
    proofs = {}
    swap = use_saved_lens(packets["simple"].replace(late[0], replace_params(late[0], early[1]), 1))
    swapped = checked_render(cli, raw_dir / "statue.NEF", swap, output, "reference-complex", proofs)
    ref_hash = saved["cases"]["simple"]["saved_render"]["png_sha256"]
    reference_path = saved_dir / "simple-lens-saved.png"
    simple = checked_rgb(reference_path, ref_hash)
    author = {role: pixels(path, simple.shape[1::-1]) for role, path in jpeg.items()}
    masks = get_areas("other", author["complex"])
    h, w = simple.shape[:2]
    for name, (x0, y0, x1, y1) in REGIONS.items():
        mask = np.zeros((h, w), dtype=bool)
        mask[round(y0*h):round(y1*h), round(x0*w):round(x1*w)] = True
        masks[name] = mask
    source_delta = {name: measure(simple, author["complex"], author["simple"], mask, before=swapped)
                    for name, mask in masks.items()}
    source_board = panel(output / "source-compare.png", {"published": author, "only wheel changed": {
        "complex wheel": swapped, "simple wheel": simple}})

    profiles = {"off": standalone(early[1], early[2], False), "complex": standalone(early[1], early[2], True),
                "simple": standalone(late[1], late[2], True)}
    ordered_roles = list(profiles)[::(-1 if reverse else 1)]
    raw = {role: checked_render(cli, raw_dir / "home.ARW", profiles[role], output, f"raw-{role}", proofs)
           for role in ordered_roles}
    original = raw["off"]
    if original.shape != (1024, 683, 3):
        raise ValueError(f"Unexpected registered target geometry: {original.shape}")
    areas = areas_for(original, json.loads(REGION_FILE.read_bytes())["home"])
    sdr = {role: checked_render(cli, output / "raw-off/native.png", profiles[role], output, f"sdr-{role}", proofs)
           for role in ordered_roles}
    off_scores = {name: measure(sdr["off"], original, original, mask) for name, mask in areas.items()}
    off_pass = all(row["available"] and row["mae"] <= 1 for row in off_scores.values())
    expected = {role: finish_spatial(original, raw[role], STRENGTH) for role in jpeg}
    sdr_frames = {role: finish_spatial(original, sdr[role], STRENGTH) for role in jpeg}

    target = Picture(output / "raw-off.png", proofs["raw-off"]["png_sha256"])
    references = {"simple": Picture(reference_path, ref_hash),
                  "complex": Picture(output / "reference-complex.png", proofs["reference-complex"]["png_sha256"])}
    workbench = output / "13"
    workbench.mkdir()
    with serving(research13(workbench / "session")) as server:
        exports = export_cases(server, workbench, {"home": Case(target, references, {})})
    anchor = read_export(workbench / f"identity-{target.sha256}.png", exports["identities"][target.sha256], original.shape)
    np.testing.assert_array_equal(original, anchor)
    normal = {role: read_export(workbench / "cases/home" / f"{role}.png", exports["outputs"]["home"][role]["output"], original.shape)
              for role in jpeg}
    half = {role: finish_spatial(original, frame, .5) for role, frame in normal.items()}

    comparison = {"RAW expected": expected, "sRGB replay": sdr_frames, "workbench 13": normal, "workbench half": half}
    scores = {name: score_target(original, expected, frames, areas) for name, frames in list(comparison.items())[1:]}
    scores["sRGB replay"]["passed"] &= off_pass
    board_sha = panel(output / "target-compare.png", {name: {"original": original, **frames}
                                                    for name, frames in comparison.items()})
    json_to(output / "evidence.json", {"source_delta": source_delta, "native": proofs, "sdr_off": off_scores,
                                     "sdr_off_pass": off_pass, "scores": scores, "workbench": exports,
                                     "source_board_sha256": source_board, "target_board_sha256": board_sha,
                                     "target_hash": HOME_SHA, "source_receipt": SAVED_SHA, "regions_sha256": digest(REGION_FILE),
                                     "strength": STRENGTH})
    print({name: row["passed"] for name, row in scores.items()}, "off", off_pass, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.cli.absolute(), args.output.absolute(), args.reverse)
