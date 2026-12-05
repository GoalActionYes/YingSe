"""Verify two additional independent controls without producing any graded images."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from audit_commons_original_reserve import observed
from audit_sealed_pair_metadata import COMMONS, FLICKR, ORIGINALS, author
from audit_sealed_roster_coverage import add_authored, read
from freeze_sealed_global_controls import METADATA, RECIPES, checked, media_index
from prepare_commons_sealed_pairs import save_json
from probe_white_wall_reserve import compare, fingerprint, qualify_region, reference_groups
from verify_kockska_apartment_freeze import crosscheck


POOL = Path("sealed-roster-supplement-20261206")
PREVIOUS = "26a9574777ebe45594a84112495cd24bce7b8a9eec508b24aefdf5875bf6abfc"
COMMONS_PAGE = "https://commons.wikimedia.org/w/index.php?title=File:"
BY_SA = "https://creativecommons.org/licenses/by-sa/"
PUBLICATIONS = {
    "apartment": dict(author="aismallard", license=BY_SA + "3.0", bytes=640075,
                      sha1="aacbfa64d7f98ac1a1585070edb4a2bf36336116", width=3264, height=2448,
                      page=COMMONS_PAGE + "Empty_apartment_room_with_corner_windows.jpg&oldid=1228966888"),
    "garden": dict(author="Abbas Anwar", license=BY_SA + "4.0", bytes=1481894,
                   sha1="f682dbd9f8b2fff9bfec5293ce4592a6b8178998", width=2784, height=1856,
                   page=COMMONS_PAGE + "GardenFlowers.jpg&oldid=1267381464"),
    "portrait": dict(author="Shari Garland", license=BY_SA + "4.0", bytes=1623206,
                     sha1="b460942a8b6388e40847d4e98b0391b98ec3acac", width=4032, height=3024,
                     page=COMMONS_PAGE + "Wikipedian,_Self_portrait_photography.jpg&oldid=965782047"),
    "market": dict(author="Alextmaki", license=BY_SA + "4.0", bytes=1204043,
                   sha1="796382e262b724502f1a549a6cff27928d2e7e91", width=3648, height=5472,
                   page=COMMONS_PAGE + "Se_Pottery_Market.jpg&oldid=1278722128"),
}
PAIRS = {
    "wall-saturation-control": ("apartment", "garden", "decrease_saturation", "empty_interior"),
    "portrait-balance-control": ("portrait", "market", "cool_balance", "portrait"),
}
REGIONS = {
    "apartment": {"left_wall": (60, 190, 220, 365), "right_wall": (600, 160, 735, 325)},
    "portrait": {"left_cheek": (199, 267, 234, 300), "right_cheek": (307, 268, 334, 307)},
}


def enrolled_authors(base, catalogue, roster):
    old = read(base / ORIGINALS)["sources"]
    new = read(base / COMMONS / "candidates.json")["source_selection"]
    sources = {**old, **{str(row["pageid"]): row for row in new}}
    flickr = read(base / FLICKR / "primary-review.json")
    authors = {key: author(sources[key[1]]["author"] if key[0] == "commons"
                           else flickr[key[1]]["primary_creator"]) for key in catalogue}
    receipts = {key: (path, stamp["bytes_sha256"]) for key, (path, stamp, _, _) in catalogue.items()}
    metadata = checked(base / "sealed-pair-metadata-release-a/records.json", METADATA)
    add_authored(base, {}, receipts, authors, metadata)
    used = {row["sha256"] for case in roster["cases"].values() for row in case}
    return {authors[key] for key, (_, digest) in receipts.items() if digest in used}


def run(base, output, reverse):
    roster = checked(base / "sealed-roster-coverage-20261205-a/roster.json", PREVIOUS)
    catalogue = media_index(base)
    all_authors = {author(row["author"]) for row in PUBLICATIONS.values()}
    if len(all_authors) != len(PUBLICATIONS) or all_authors & enrolled_authors(base, catalogue, roster):
        raise ValueError("A new role shares an already registered photographer")

    files = {name: POOL / f"{name}.jpg" for name in PUBLICATIONS}
    stamps = {name: observed(base / files[name], PUBLICATIONS[name]) for name in sorted(files, reverse=reverse)}
    if any(row["frame_count"] != 1 or row["gain_map_marker"] for row in stamps.values()):
        raise ValueError("Unexpected HDR or multiframe media")

    used = {item["sha256"] for pair in roster["cases"].values() for item in pair}
    if {row["bytes_sha256"] for row in stamps.values()} & used:
        raise ValueError("One of the added roles is already in the combined roster")
    prior = reference_groups()
    prior["original_catalogue"] = {"/".join(key): row[1] for key, row in catalogue.items() }
    prior["documented_reference_roles"] = {
        f"{name}/{i}": fingerprint_receipt(base, row)
        for name, pair in roster["cases"].items() if len(pair) == 3
        for i, row in enumerate(pair)
    }
    exclusion = {name: {group: crosscheck(stamps[name], pool, reverse) for group, pool in prior.items()}
                 for name in sorted(stamps)}
    for first, second in combinations(sorted(stamps), 2):
        if compare(stamps[first], stamps[second])[1]:
            raise ValueError(f"The two new source roles overlap: {first}, {second}")

    regions = {name: {key: qualify_region(base / files[name], box) for key, box in boxes.items()}
               for name, boxes in REGIONS.items()}
    if not all(region["qualified"] for rows in regions.values() for region in rows.values()):
        raise ValueError("A preregistered patch has too few measurable pixels")

    new_pairs = {}
    for name, (target, reference, control, target_kind) in sorted(PAIRS.items()):
        if control not in RECIPES:
            raise ValueError(f"Unregistered grading control: {control}")
        roles = [{"file": files[key].as_posix(), "sha256": stamps[key]["bytes_sha256"],
                  "page": PUBLICATIONS[key]["page"], "license": PUBLICATIONS[key]["license"]}
                 for key in (target, reference)]
        new_pairs[name] = {"roles": roles, "control": control, "target_kind": target_kind,
                           "regions": regions[target]}
    groups = sorted(roster["groups"] + [[name] for name in new_pairs])
    cases = {**roster["cases"], **{name: row["roles"] for name, row in new_pairs.items()}}
    if len(groups) != 30 or len(cases) != 37:
        raise ValueError("Unexpected previous or supplemental group count")

    output.mkdir()
    roster_path = output / "roster.json"
    save_json(roster_path, {"cases": cases, "groups": groups, "supplement": new_pairs})
    save_json(output / "summary.json", {
        "previous_roster_sha256": PREVIOUS, "roster_sha256": sha256(roster_path.read_bytes()).hexdigest(),
        "cases": len(cases), "source_groups": len(groups), "formal_evaluations": 0, "models_run": 0,
        "publication_receipts": {key: {**PUBLICATIONS[key], "sha256": stamps[key]["bytes_sha256"],
                                       "pixels_sha256": stamps[key]["pixels_sha256"]}
                                 for key in sorted(PUBLICATIONS)},
        "supplement": new_pairs, "exclusion": exclusion,
    })


def fingerprint_receipt(base, row):
    stamp = fingerprint(base / row["file"])
    if stamp["bytes_sha256"] != row["sha256"]:
        raise ValueError("A previous authored role changed")
    return stamp


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
