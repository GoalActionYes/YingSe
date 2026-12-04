"""Render published white-balance-conditioned looks on frozen real capture pairs."""

from argparse import ArgumentParser
from hashlib import sha1
from pathlib import Path
from time import monotonic

from colour import RGB_to_RGB, cctf_decoding, cctf_encoding
from colour.algebra import table_interpolation_tetrahedral
import numpy as np
import torch

from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import imported_exports
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_lamp_crossed_look import FAMILIES, TARGET_LAMPS, load_targets
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture, read_export
from spatial_render import finish_spatial


REVISION = "02cec23dd48efeb5f9c7a951fd8aca90331dd423"
TABLES = {
    "ST.cube": "7c7a3c60f0ada010f198896dee685e48225d0b4d",
    "ST Warm.cube": "e8841e14d4a4696046cf8f692d791b0764803f7a",
    "FL2.cube": "7ee5b7bcb1f1c13e1cdb5b69b680a2798636789a",
    "FL2 Warm.cube": "a2e9c6e21a06c812a7a9912e9f773efdf73fe5eb",
}
PROTOCOL = Path(__file__).with_name("sony-profile-capture-cross-protocol.md")
PROFILE = ("day", "warm")
STATES = ("off", "on")
ROLES = tuple(f"{lamp}-{state}" for lamp in LIGHTS for state in STATES)


def load_tables(folder):
    tables, receipts = {}, {}
    for name, expected in TABLES.items():
        path = folder / name
        raw = path.read_bytes()
        blob = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if blob != expected:
            raise ValueError(f"Published Git blob differs for {name}")
        lines = raw.decode("ascii").splitlines()
        if lines[1:4] != ["LUT_3D_SIZE 64", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]:
            raise ValueError(f"Unexpected LUT header for {name}")
        values = np.loadtxt(lines[4:]).reshape(64, 64, 64, 3).transpose(2, 1, 0, 3)
        if not (np.isfinite(values).all() and values.min() >= 0 and values.max() <= 1):
            raise ValueError(f"Unexpected LUT values for {name}")
        tables[name] = values
        receipts[name] = {"git_blob": blob, "sha256": digest(path), "bytes": len(raw)}
    return tables, receipts


def grade(rgb, table):
    output = np.empty_like(rgb)
    for start in range(0, len(rgb), 64):
        rows = slice(start, start + 64)
        srgb = cctf_decoding(rgb[rows].astype(np.float64) / 255, function="sRGB")
        linear = RGB_to_RGB(srgb, "sRGB", "ProPhoto RGB", "Bradford")
        encoded = np.clip(linear, 0, 1) ** (1 / 1.8)
        styled = table_interpolation_tetrahedral(encoded, table)
        output_srgb = RGB_to_RGB(styled ** 1.8, "ProPhoto RGB", "sRGB", "Bradford")
        output[rows] = np.rint(cctf_encoding(np.clip(output_srgb, 0, 1), function="sRGB") * 255)
    return output


def capture(folder, name, rgb, tables, source_hash):
    variants = {}
    for profile, suffix in zip(PROFILE, ("", " Warm"), strict=True):
        variants[profile] = {}
        for state, style in zip(STATES, ("ST", "FL2"), strict=True):
            path = folder / f"{name}-{profile}-{state}.png"
            variants[profile][state] = Picture(path, save(path, grade(rgb, tables[f"{style}{suffix}.cube"])))
    return variants, {"source": source_hash, "variants": {
        profile: {state: item.sha256 for state, item in pictures.items()} for profile, pictures in variants.items()
    }}


def prepare(base, output, tables, reverse):
    cohorts_by_family = cohorts(base)
    targets = load_targets(base)
    cases, masks, frames, identities = {}, {}, {}, {}
    for family in sorted(FAMILIES, reverse=reverse):
        refs, _, original, masks[family], source_hashes = cohorts_by_family[family]
        folder = output / "input" / family
        folder.mkdir(parents=True)
        identities[family] = {"regions": {
            area: save(folder / f"region-{area}.png", mask.astype(np.uint8) * 255)
            for area, mask in masks[family].items()
        }, "captures": {}}
        reference = {}
        for lamp, profile in zip(LIGHTS, PROFILE, strict=True):
            name = f"ref-{lamp}"
            options, identity = capture(folder, name, refs[lamp], tables, source_hashes[lamp])
            identities[family]["captures"][name] = identity
            for state, picture in options[profile].items():
                reference[f"{lamp}-{state}"] = picture
        if reverse:
            reference = dict(reversed(tuple(reference.items())))
        for lamp, profile in sorted(zip(TARGET_LAMPS, PROFILE, strict=True), reverse=reverse):
            rgb, raw_hash = targets[family][lamp]
            if rgb.shape != original.shape:
                raise ValueError(f"Changed target geometry in {family}/{lamp}")
            variants, identity = capture(folder, lamp, rgb, tables, raw_hash)
            identities[family]["captures"][lamp] = identity
            key = f"{family}/{lamp}"
            cases[key] = Case(variants[profile]["off"], reference, {})
            frames[key] = (profile, variants)
    return cases, masks, frames, identities


def color_delta(images):
    return np.subtract(images["on"], images["off"], dtype=np.int16)


def metrics(output, original, expected, areas, before=None):
    return {name: measure(output, original, expected, mask, before) for name, mask in areas.items()}


def score_case(root, key, case, areas, profile, variants, receipts):
    folder = root / "scored" / key
    folder.mkdir(parents=True)
    pictures = {name: {state: checked_rgb(item.path, item.sha256) for state, item in values.items()}
                for name, values in variants.items()}
    original = pictures[profile]["off"]
    expected = finish_spatial(original, pictures[profile]["on"], STRENGTH)
    other, = (name for name in PROFILE if name != profile)
    wrong = np.rint(original + STRENGTH * color_delta(pictures[other])).clip(0, 255).astype(np.uint8)
    offline = {"expected": save(folder / "expected.png", expected), "crossed": save(folder / "crossed.png", wrong)}
    result = {"profile": profile, "assets": offline, "crossed": metrics(wrong, original, expected, areas),
              "arms": {}, "pass": {}, "half": {}}
    rows = {}
    for name, receipt in receipts.items():
        same = receipt["identities"][case.target.sha256]
        unchanged = read_export(root / name / f"identity-{case.target.sha256}.png", same, original.shape)
        np.testing.assert_array_equal(unchanged, original)
    frames = {name: {r: read_export(root / name / "cases" / key / f"{r}.png", receipt["outputs"][key][r]["output"],
                                   original.shape) for r in ROLES} for name, receipt in receipts.items()}
    frames["half"] = {r: finish_spatial(original, frames["13"][r], .5) for r in ROLES}
    result["half"] = {r: save(folder / f"half-{r}.png", image) for r, image in frames["half"].items()}
    for name, exports in frames.items():
        result["arms"][name], result["pass"][name] = {}, {}
        for light in LIGHTS:
            off = exports[f"{light}-off"]
            on = exports[f"{light}-on"]
            scores = {"off": metrics(off, original, original, areas), "on": metrics(on, original, expected, areas),
                      "response": metrics(on, original, expected, areas, off)}
            result["arms"][name][light] = scores
            result["pass"][name][light] = all(passed_image(view) for view in scores.values())
    rows[f"{key} / profile"] = {"standard": original, "correct": expected, "crossed": wrong}
    for light in LIGHTS:
        on = f"{light}-on"
        reference = checked_rgb(case.references[on].path, case.references[on].sha256)
        rows[f"{key} / {light}"] = {"reference": reference, "1.3": frames["stable"][on], "13": frames["13"][on],
                                   "half": frames["half"][on], "expected": expected}
    return result, rows


def run(base, table_dir, output, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    output.mkdir()
    tables, table_receipts = load_tables(table_dir)
    cases, masks, variants, inputs = prepare(base, output, tables, reverse)
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)
    scores, panels = {}, {family: {} for family in masks}
    for key, case in cases.items():
        family, _ = key.split("/")
        profile, group = variants[key]
        scores[key], rows = score_case(output, key, case, masks[family], profile, group, receipts)
        panels[family].update(rows)
    json_to(output / "results.json", {
        "protocol_sha256": digest(PROTOCOL), "source_revision": REVISION, "tables": table_receipts,
        "stable_sha": STABLE_SHA, "spatial_checkpoint_sha": CHECKPOINT, "strength": STRENGTH, "inputs": inputs,
        "cases": scores, "panels": {family: panel(output / f"{family}.png", dict(sorted(rows.items())))
                                   for family, rows in panels.items()},
    })
    for key, row in sorted(scores.items()):
        print(key, {name: round(view["mae"], 3) for name, view in row["crossed"].items()}, row["pass"], flush=True)
    elapsed = monotonic() - start
    print(f"wall seconds: {elapsed:.2f}", flush=True)
    if elapsed > 480:
        raise TimeoutError("Exceeded preset run budget; preserve outputs and stop")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for name in ("base", "table_dir", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.table_dir, args.output, args.reverse)
