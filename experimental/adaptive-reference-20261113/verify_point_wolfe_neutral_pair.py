"""Freeze the documented Point Wolfe revisions against the unassigned white-wall target."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from probe_white_wall_reserve import compare, fingerprint, qualify_region
from prepare_documented_references import BASE, read, save_json
from verify_vauxhall_brightness_pair import QUALIFICATION_SHA, WALL_SHA, checked_json


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PROTOCOL = HERE / "point-wolfe-neutral-pair-protocol.md"
FIRST_INTAKE = "3a98a54c493bb5ef4747b273bf6fcc0785389d8b2402ad47dd1d02b8a198c25d"
OLD_PAIR = "6c3ec6627973fbbda6c4eb7738d007d7e8af27f2bb1070a2b7a875e1dfe5cadf"
PHASES = ("before", "edited")
BRIDGE = "point-wolfe"
ARCHITECTURE = "kockska-huset"
TARGET = "office.jpg"


def run(pool, wall_folder, output, reverse):
    previous = checked_json(BASE / "documented-edit-axes-20261205/evidence-forward.json", FIRST_INTAKE)
    current = pool / "evidence-forward.json"
    if current.read_bytes() != (pool / "evidence-reverse.json").read_bytes():
        raise ValueError("Reference intake differs between orders")
    intake = read(current)
    if intake["snapshot_sha256"] != previous["snapshot_sha256"] or BRIDGE not in intake["qualified_axis_sources"]:
        raise ValueError("The original reference freeze differs or the bridge is not qualified")
    for role in PHASES:
        key = f"{BRIDGE}-{role}"
        if intake["files"][key] != previous["files"][key]:
            raise ValueError(f"Bridge revision changed: {role}")

    wall_manifest = checked_json(HERE / "white-wall-reserve-manifest.json", WALL_SHA, tracked=True)
    docs = REPO / "docs/research"
    qualified = checked_json(docs / "2026-11-20-white-wall-reserve-evidence.json", QUALIFICATION_SHA, tracked=True)
    existing_pair = checked_json(docs / "2026-12-05-vauxhall-brightness-pair-evidence.json", OLD_PAIR, tracked=True)
    paired = existing_pair["pairing"]["primary"]
    if paired != "living-room.jpg" or not all(qualified["images"][name]["qualified"] for name in (TARGET, paired)):
        raise ValueError("Wall target eligibility or previous assignment changed")

    targets = {}
    for name in sorted((TARGET, paired), reverse=reverse):
        row = wall_manifest[name]
        file = wall_folder / name
        stamp = fingerprint(file)
        found = qualified["images"][name]
        if (stamp["bytes_sha256"] != row["sha256"] or file.stat().st_size != row["bytes"]
            or stamp["pixels_sha256"] != found["pixels_sha256"]):
            raise ValueError(f"Sealed wall identity changed: {name}")
        region = qualify_region(file, row["box"])
        if not region["qualified"] or region["usable_pixels"] != found["usable_pixels"]:
            raise ValueError(f"Wall qualification changed: {name}")
        targets[name] = {"stamp": stamp, "region": region, "source": row["source"],
                         "author": row["author"], "license": row["license"]}
    old_to_new_gap, duplicate = compare(targets[TARGET]["stamp"], targets[paired]["stamp"])
    if duplicate:
        raise ValueError("Assigned wall targets cannot share a content group")

    audited_sources = {}
    for name in sorted(intake["qualified_axis_sources"], reverse=reverse):
        found = intake["sources"][name]
        references = {}
        if found["author"].casefold() in {entry["author"].casefold() for entry in targets.values()}:
            raise ValueError("Source author already belongs to a wall target group")
        for role in sorted(PHASES, reverse=reverse):
            key = f"{name}-{role}"
            original = fingerprint(pool / "originals" / f"{key}.jpg")
            verified = intake["files"][key]
            if original["bytes_sha256"] != verified["verified_sha256"]:
                raise ValueError(f"Reference copy changed: {key}")
            distances = {}
            for target, entry in targets.items():
                gap, duplicates = compare(entry["stamp"], original)
                if duplicates:
                    raise ValueError(f"Reference too similar to already sealed target: {name}/{target}")
                distances[target] = gap
            references[role] = {"publication": found["files"][role], "sha256": original["bytes_sha256"],
                                "pixels_sha256": original["pixels_sha256"], "wall_distances": distances}
        audited_sources[name] = {"author": found["author"], "revisions": references,
                                 "measured_axes": intake["axis_results"][name]}
    result = {
        "protocol_sha256": sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "intake_sha256": sha256(current.read_bytes()).hexdigest(), "previous_intake_sha256": FIRST_INTAKE,
        "white_wall_manifest_sha256": WALL_SHA, "white_wall_qualification_sha256": QUALIFICATION_SHA,
        "prior_wall_pair": {"case": "vauxhall", "target": paired, "evidence_sha256": OLD_PAIR},
        "wall_targets_fingerprint_distance": old_to_new_gap, "audited_sources": audited_sources,
        "pairing": {"reference": BRIDGE, "target": TARGET, **targets[TARGET], "status": "frozen_technical_pair",
                    "reference_variants": "same_capture", "formal_evaluation_pairs": 0},
        "additional_qualified_reference": ARCHITECTURE if ARCHITECTURE in audited_sources else None,
        "models_run": 0,
    }
    save_json(output, result)
    print(f"{BRIDGE} -> {TARGET}; {len(audited_sources)} documented reference sources; no model runs")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("pool", "wall_folder", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
