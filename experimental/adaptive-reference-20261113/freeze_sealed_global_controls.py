"""Verify sealed source identities and freeze controlled cross-content image tasks."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from audit_sealed_pair_metadata import COMMONS, FLICKR, ORIGINALS
from prepare_commons_sealed_pairs import save_json


HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs/research"
PROTOCOL = HERE / "sealed-global-control-plan-protocol.md"
METADATA = "ec16e56b523af54dd916511d9414fe17681ccc3edce950909354dd633d29a8ae"
LIBRARY = "b67a9d5f09b49856d7f382e537acee7fe5fa826140d0d484dc9419e14770ecd8"
DOBSON = "016a2e5275a916df806b630af465a12916efddfbc6a2c52463984fb8fc3624a2"
DON_MILLS = "924d15e0d8711693c5732bae5191b9922ed8e4fa627de37bc72c78e46c5ced64"
RECIPES = {
    "raise_lightness": ("lightness", .20),
    "lower_lightness": ("lightness", -.20),
    "increase_saturation": ("saturation", 1.25),
    "decrease_saturation": ("saturation", .75),
    "warm_balance": ("balance", .18),
    "cool_balance": ("balance", -.18),
}
LUMA = np.array((.2126, .7152, .0722))
ROLES = ("reference", "target")


def checked(path, expected, *, published=False):
    raw = path.read_bytes()
    if published:
        raw = raw.replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Frozen evidence changed: {path}")
    return json.loads(raw)


def transform(rgb, name):
    if rgb.dtype != np.uint8 or rgb.shape[-1] != 3:
        raise ValueError("The control recipes require RGB8 samples")
    if name == "identity":
        return rgb.copy()
    kind, level = RECIPES[name]
    pixels = rgb.astype(np.float64) / 255
    if kind == "lightness":
        edited = pixels + level * pixels * (1 - pixels)
    elif kind == "balance":
        edited = pixels + level * pixels * (1 - pixels) * np.array((1, 0, -1))
    else:
        gray = (pixels @ LUMA)[..., None]
        direction = pixels - gray
        limits = np.divide(np.where(direction > 0, 1 - gray, -gray), direction,
                           out=np.full_like(direction, np.inf), where=direction != 0)
        edited = gray + np.minimum(level, limits.min(axis=-1, keepdims=True)) * direction
    if np.any(edited < -1e-12) or np.any(edited > 1 + 1e-12):
        raise ValueError("Control recipe produced an out-of-gamut value")
    return np.rint(255 * np.clip(edited, 0, 1)).astype(np.uint8)


def recipe_controls():
    gray = np.arange(256, dtype=np.uint8).reshape(-1, 1).repeat(3, axis=1)
    color = np.array(((40, 90, 110), (130, 90, 80), (75, 120, 80), (128, 128, 128),
                      (255, 0, 0), (0, 0, 255), (0, 0, 0), (255, 255, 255)), dtype=np.uint8)
    original_chroma = np.ptp(color.astype(int), axis=1)
    frames = {name: transform(color, name) for name in (*RECIPES, "identity")}
    for name, sign in (("raise_lightness", 1), ("lower_lightness", -1)):
        curve = transform(gray, name)[:, 0].astype(int)
        if np.any(np.diff(curve) < 0) or np.any(sign * (curve - gray[:, 0]) < 0):
            raise ValueError("The lightness control reversed its direction or tone order")
    for name, sign in (("increase_saturation", 1), ("decrease_saturation", -1)):
        frame = frames[name].astype(int)
        if np.any(sign * (np.ptp(frame, axis=1) - original_chroma) < 0) or abs((frame - color) @ LUMA).max() > .5:
            raise ValueError("The saturation control reversed direction or changed encoded luma")
        np.testing.assert_array_equal(transform(gray, name), gray)
    for name, sign in (("warm_balance", 1), ("cool_balance", -1)):
        frame = frames[name].astype(int)
        if np.any(sign * (frame[:, 0] - color[:, 0]) < 0) or np.any(sign * (color[:, 2] - frame[:, 2]) < 0):
            raise ValueError("The balance control reversed its predeclared direction")
        np.testing.assert_array_equal(frame[:, 1], color[:, 1])
    np.testing.assert_array_equal(frames["identity"], color)
    return {"synthetic_inputs": color.tolist(), "synthetic_outputs": {key: frame.tolist() for key, frame in frames.items()}}


def media_index(base):
    summary = checked(DOCS / "2026-12-04-flickr-sealed-source-evidence.json", LIBRARY, published=True)
    commons = checked(base / COMMONS / "audit-a/pair-candidates.json", summary["commons"]["pair_manifest"])
    current = checked(base / COMMONS / "candidates.json", commons["second_candidate_sha256"])
    previous = checked(base / ORIGINALS, commons["former_receipt"])
    flickr = checked(base / FLICKR / "audit-a/records.json", summary["flickr"]["local_records_sha256"])
    entries = checked(base / FLICKR / "selection.json", summary["flickr"]["catalogue_sha256"])
    licences = checked(base / FLICKR / "primary-review.json", summary["flickr"]["licences_sha256"])
    index = {}
    groups = ((previous["portraits_and_interiors"], previous["sources"], ORIGINALS.parents[1]),
              (commons["new_original_index"], {str(row["pageid"]): row for row in current["source_selection"]}, COMMONS))
    for photos, metadata, directory in groups:
        for identity, fingerprint in photos.items():
            row = metadata[identity]
            index["commons", identity] = (directory / "originals" / f"{identity}.jpg", fingerprint,
                                          row["page"], row["license_url"])
    for row in entries["rows"]:
        identity = row["photo_id"]
        if identity not in flickr["photos"]:
            continue
        licence = licences[identity]
        if licence["kind"] != "verified":
            raise ValueError("Selected Flickr file has no verified source licence")
        index["flickr", identity] = (FLICKR / "photos" / f"{identity}.jpg", flickr["photos"][identity],
                                      row["page"], licence["licence"])
    return index


def connect_groups(cases, links, index):
    neighbours = defaultdict(set)
    edges = [(tuple(link["left"]), tuple(link["right"])) for link in links]
    edges.extend(tuple(tuple(row[role]["source"]) for role in ROLES) for row in cases.values())
    for left, right in edges:
        if left not in index or right not in index:
            raise ValueError("An association points outside the sealed photo index")
        neighbours[left].add(right)
        neighbours[right].add(left)
    partitions = {}
    for photo in sorted(index):
        if photo in partitions:
            continue
        queue = [photo]
        while queue:
            member = queue.pop()
            if member not in partitions:
                partitions[member] = photo
                queue.extend(neighbours[member])
    by_group = defaultdict(list)
    for case, row in cases.items():
        left, right = (tuple(row[role]["source"]) for role in ROLES)
        group = partitions[left]
        if group != partitions[right]:
            raise ValueError("Case roles were separated")
        by_group[group].append(case)
    return sorted(sorted(members) for members in by_group.values())


def run(base, inventory_path, local, public, reverse):
    metadata = checked(inventory_path, METADATA)
    dobson = checked(DOCS / "2026-12-04-documented-reference-warmth-pair.json", DOBSON, published=True)
    don_mills = checked(DOCS / "2026-12-04-documented-reference-don-mills-evidence.json", DON_MILLS, published=True)
    exclusions = {row["target_previous_prearrangement"]: row["candidate"]
                  for row in (dobson, don_mills["prearrangement"])}
    cases = {key: value for key, value in metadata["cases"].items() if key not in exclusions}
    if len(cases) != 30:
        raise ValueError("The planned set no longer has exactly 30 reference–target roles")
    index = media_index(base)
    groups = connect_groups(cases, metadata["source_links"], index)
    group_keys = {case: group[0] for group in groups for case in group}
    recipes = {}
    for kind in sorted({row["target_kind"] for row in cases.values()}):
        ordered = sorted(case for case, row in cases.items() if row["target_kind"] == kind)
        shift = 0 if kind == "portrait" else 2
        for i, case in enumerate(ordered):
            recipes[case] = tuple(RECIPES)[(i + shift) % len(RECIPES)]

    roster, received_hashes = {}, set()
    for case in sorted(cases, reverse=reverse):
        row = cases[case]
        roles = {}
        for role in sorted(ROLES, reverse=reverse):
            identity = tuple(row[role]["source"])
            relative, proof, page, licence = index[identity]
            file = base / relative
            with file.open("rb") as stream:
                content = sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    content.update(block)
            fingerprint = content.hexdigest()
            if fingerprint != proof["bytes_sha256"] or fingerprint in received_hashes:
                raise ValueError(f"Unexpected or repeated source bytes: {relative}")
            if urlsplit(licence).hostname != "creativecommons.org":
                raise ValueError(f"Unsupported licence for a derived technical input: {identity}")
            received_hashes.add(fingerprint)
            roles[role] = {"source": identity, "local_path": relative.as_posix(), "sha256": fingerprint,
                           "license": licence, "page": page}
        roster[case] = {"sources": roles, "content_group": group_keys[case], "target_kind": row["target_kind"],
                        "control": recipes[case], "natural_qualification": "pending"}
    local_record = {"cases": roster, "groups": groups, "reserved_for_author_pairs": exclusions, "recipes": RECIPES,
                    "fixed_controls": ("same_image", "different_scene_unedited", "different_scene_uniform_edit"),
                    "models_run": 0, "formal_evaluations_completed": 0}
    save_json(local, local_record)
    allocation = defaultdict(Counter)
    for case, row in roster.items():
        allocation[recipes[case]][row["target_kind"]] += 1
    control_groups = {name: len({group_keys[case] for case, recipe in recipes.items() if recipe == name})
                      for name in RECIPES}
    save_json(public, {"source_index_sha256": METADATA, "source_evidence_sha256": LIBRARY,
                       "protocol_sha256": sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                       "script_sha256": sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                       "manifest_sha256": sha256(local.read_bytes()).hexdigest(), "verified_files": len(received_hashes),
                       "case_count": len(roster), "conservative_group_count": len(groups),
                       "group_sizes": sorted(map(len, groups), reverse=True), "allocation": dict(allocation),
                       "conservative_groups_per_control": control_groups,
                       "removed_roles": exclusions, "recipes": RECIPES, "math_controls": recipe_controls(),
                       "models_run": 0, "formal_evaluations_completed": 0})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "metadata", "local_manifest", "public_summary"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.metadata, args.local_manifest, args.public_summary, args.reverse)
