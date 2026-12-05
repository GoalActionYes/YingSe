"""Audit published two-image examples and deterministic color-only capacity."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, measure, regions, replay
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_lumiere_grain_color_bound import lower_bound, pack
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, research13, stable
from reference_color_app.media import decode_image
from segment import Segmenter
from spatial_render import finish_spatial


CASES = ("834", "401", "298", "461", "867", "954", "956", "253")
ROLES = ("content", "reference", "result")
PROTOCOL = Path(__file__).with_name("sage-gallery-colour-replay-protocol.md")
MANIFEST_SHA = "bcfce16dbb65fa7b78803fa14a3ad93426c05a51184937c0435ceb0fced83892"


def checked_sources(root):
    manifest = root / "manifest.json"
    if digest(manifest) != MANIFEST_SHA:
        raise ValueError("The downloaded gallery manifest has changed")
    rows = {row["file"]: row for row in json.loads(manifest.read_text(encoding="utf-8-sig"))}
    expected = {f"{case}_{role}.jpg" for case in CASES for role in ROLES}
    if set(rows) != expected:
        raise ValueError("The gallery does not contain the full fixed set")
    for name, row in rows.items():
        path = root / name
        if path.stat().st_size != row["size"] or digest(path) != row["sha256"]:
            raise ValueError(f"Unexpected JPEG bytes: {name}")
    return rows


def export(server, root, out, order, version, start):
    checks = {}
    for case in order:
        if monotonic() - start > 480:
            raise TimeoutError("The fixed comparison exceeded its budget")
        target, reference = (root / f"{case}_{role}.jpg" for role in ROLES[:2])
        target_id, reference_id = (
            request(server, "/api/media", photo.read_bytes(), photo.name)["id"] for photo in (target, reference))
        frames = {}
        for label, source_id in (("identity", target_id), ("export", reference_id)):
            image, checksum = actual_png(server, target_id, source_id, out / case / f"{version}-{label}.png")
            frames[label] = checksum
            if label == "identity":
                np.testing.assert_array_equal(image, decode_image(target))
        checks[case] = frames
        print(version, case, flush=True)
    return checks


def scored(frame, original, author, masks):
    values = {name: measure(frame, original, author, mask) for name, mask in masks.items()}
    available = {name: value for name, value in values.items() if value["available"]}
    return dict(regions=values, joint=bool(available) and passed_image(available))


def compare(root, out, ledger, order):
    rows = {}
    segmenter = Segmenter()
    try:
        for case in order:
            own = out / case
            original, reference, published = (decode_image(root / f"{case}_{role}.jpg") for role in ROLES)
            stable_rgb, spatial = (decode_image(own / f"{arm}-export.png") for arm in ("stable", "13"))
            np.testing.assert_equal(stable_rgb.shape, original.shape)
            np.testing.assert_equal(spatial.shape, original.shape)
            half = finish_spatial(original, spatial, .5)
            geometry, eligible = admit(original, published)
            board = {"content": original, "reference": reference, "1.3": stable_rgb,
                     "13": spatial, "published": published}
            row = dict(geometry=geometry, aligned=eligible,
                       baseline={name: ledger[name][case] for name in ("stable", "13")})
            if eligible:
                desired = finish_spatial(original, published, STRENGTH)
                masks = {key: value for key, value in regions(segmenter, original).items()
                         if key in ("whole", "face", "pale")}
                frames = {"original": original, "stable": stable_rgb, "13": spatial, "13-half": half}
                fitted, fit = replay(original, published, original)
                row["fit"] = fit
                row["same_rgb_lower_bound"], _ = lower_bound(pack(original).ravel(), desired.reshape(-1, 3))
                if fitted is not None:
                    frames["color_only"] = fitted
                    row["color_only_sha256"] = save(own / "color-only.png", fitted)
                row["metrics"] = {key: scored(frame, original, desired, masks) for key, frame in frames.items()}
                row["author_change"] = scored(desired, original, original, masks)
                row["half_sha256"] = save(own / "13-half.png", half)
                if fitted is not None:
                    row["color_only_board_sha256"] = panel(own / "color-only-compare.png", {
                        case: {"content": original, "13": spatial, "color only": fitted, "published 80 pct": desired}})
            row["board_sha256"] = panel(own / "compare.png", {case: board})
            rows[case] = row
            print(case, "aligned", eligible, "fit", row.get("fit"), flush=True)
    finally:
        segmenter.close()
    return rows


def run(root, out, reverse):
    start = monotonic()
    sources = checked_sources(root)
    if STRENGTH != .8:
        raise ValueError("The baseline reference strength changed")
    order = sorted(CASES, reverse=reverse)
    out.mkdir()
    for case in order:
        (out / case).mkdir()
    torch.set_num_threads(4)
    ledger = {}
    for label, factory in (("stable", stable), ("13", research13)):
        with serving(factory(out / f"{label}-data")) as server:
            ledger[label] = export(server, root, out, order, label, start)
    json_to(out / "baseline.json", ledger)
    rows = compare(root, out, ledger, order)
    counts = {arm: sum(row.get("metrics", {}).get(arm, {}).get("joint", False) for row in rows.values())
              for arm in ("original", "stable", "13", "13-half", "color_only")}
    counts["aligned"] = sum(row["aligned"] for row in rows.values())
    counts["fit_accepted"] = sum(row.get("fit", {}).get("accepted", False) for row in rows.values())
    json_to(out / "results.json", dict(source_manifest_sha256=MANIFEST_SHA, sources=sources,
            source_sha256=digest(Path(__file__)), protocol_sha256=digest(PROTOCOL), strength=STRENGTH,
            algorithms={"stable": STABLE_SHA, "13": CHECKPOINT}, cases=rows, counts=counts))
    print(counts, "seconds", monotonic()-start, flush=True)
    if monotonic()-start > 480:
        raise TimeoutError("The fixed comparison exceeded its budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.output, args.reverse)
