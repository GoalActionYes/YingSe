"""Join the sealed evaluation rosters using source receipts without decoding images."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from audit_sealed_pair_metadata import COMMONS, FLICKR, ORIGINALS, author
from freeze_sealed_global_controls import DOCS, METADATA, checked, connect_groups, media_index
from prepare_commons_sealed_pairs import save_json


def read(path):
    return json.loads(path.read_bytes())


def add_authored(base, cases, files, creators, metadata):
    original = base / "documented-reference-intake-20261205"
    edits = base / "documented-edit-axes-retry-20261205/originals"
    walls = Path("white-wall-reserve-input-v1")
    dobson = read(DOCS / "2026-12-04-documented-reference-warmth-pair.json")
    don = read(DOCS / "2026-12-04-documented-reference-don-mills-evidence.json")
    vauxhall = read(DOCS / "2026-12-05-vauxhall-brightness-pair-evidence.json")["pairing"]
    point = read(DOCS / "2026-12-05-point-wolfe-neutral-pair-evidence.json")
    kockska = read(DOCS / "2026-12-05-kockska-apartment-freeze-evidence.json")
    families = read(original / "selection.json")["families"]

    def register(identity, path, expected, creator):
        files[identity] = (path, expected)
        creators[identity] = author(creator)
        return identity

    for name, proof, revisions in (
        ("dobson", dobson, dobson["reference"]),
        ("don-mills", don["prearrangement"], don["files"]),
    ):
        target = tuple(metadata["cases"][proof["target_previous_prearrangement"]]["target"]["source"])
        if files[target][1] != proof["target"]["verified_sha256"]:
            raise ValueError(f"Author target and prior source diverged: {name}")
        references = [
            register(("documented", f"{name}-{state}"), original.relative_to(base) / "originals" /
                     f"{name}-{state}.jpg", revisions[f"{name}-{state}"]["verified_sha256"], families[name]["author"])
            for state in ("before", "edited")
        ]
        cases[name] = (target, *references)

    for name, revisions, creator, target, directory, hash_key in (
        ("vauxhall", vauxhall["references"], vauxhall["reference_author"],
         (walls / vauxhall["primary"], vauxhall["targets"][vauxhall["primary"]]["sha256"],
          vauxhall["targets"][vauxhall["primary"]]["author"]), original.relative_to(base) / "originals", "verified_sha256"),
        ("point-wolfe", point["audited_sources"]["point-wolfe"]["revisions"],
         point["audited_sources"]["point-wolfe"]["author"],
         (walls / point["pairing"]["target"], point["pairing"]["stamp"]["bytes_sha256"], point["pairing"]["author"]),
         edits.relative_to(base), "sha256"),
        ("kockska-huset", kockska["reference"]["revisions"], kockska["reference"]["author"],
         (Path("kockska-apartment-freeze-20261205/apartment.jpg"), kockska["target"]["sha256"], kockska["target"]["author"]),
         edits.relative_to(base), "sha256"),
    ):
        references = [
            register(("documented", f"{name}-{state}"), directory / f"{name}-{state}.jpg",
                     revisions[state][hash_key], creator)
            for state in ("before", "edited")
        ]
        cases[name] = (register(("documented", f"{name}-target"), *target), *references)


def run(base, output, reverse):
    source = base / "sealed-global-control-final-20261205"
    summary = read(source / "summary-a.json")
    manifest = checked(source / "manifest-a.json", summary["manifest_sha256"])
    metadata = checked(base / "sealed-pair-metadata-release-a/records.json", METADATA)
    index = media_index(base)
    controls = {name: metadata["cases"][name] for name in manifest["cases"]}
    existing = connect_groups(controls, metadata["source_links"], index)
    if existing != manifest["groups"]:
        raise ValueError("The existing controlled groups changed")

    files = {key: (path, stamp["bytes_sha256"]) for key, (path, stamp, _, _) in index.items()}
    old_commons = read(base / ORIGINALS)["sources"]
    new_commons = read(base / COMMONS / "candidates.json")["source_selection"]
    creators = {("commons", key): author(value["author"]) for key, value in old_commons.items()}
    creators.update({("commons", str(row["pageid"])): author(row["author"]) for row in new_commons})
    flickr = read(base / FLICKR / "primary-review.json")
    creators.update({("flickr", key): author(flickr[key]["primary_creator"]) for site, key in index if site == "flickr"})
    cases = {name: (tuple(row["target"]["source"]), tuple(row["reference"]["source"]))
             for name, row in controls.items()}
    add_authored(base, cases, files, creators, metadata)
    used = {identity for roles in cases.values() for identity in roles}

    for identity in sorted(used, reverse=reverse):
        path, expected = files[identity]
        if sha256((base / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected bytes in sealed source: {identity}")

    # Represent relationships between original sources, and then include the edited
    # revision as an edge in the same case instead of counting it as another case.
    links = list(metadata["source_links"])
    for roles in cases.values():
        for extra in roles[2:]:
            links.append({"left": roles[1], "right": extra})
    by_creator, by_hash = {}, {}
    for identity in sorted(files, reverse=reverse):
        for fields, value in ((by_creator, creators.get(identity)), (by_hash, files[identity][1])):
            if value:
                first = fields.setdefault(value, identity)
                links.append({"left": first, "right": identity})
    two_roles = {
        name: {"target": {"source": roles[0]}, "reference": {"source": roles[1]}}
        for name, roles in cases.items()
    }
    groups = connect_groups(two_roles, links, files)
    if sorted(name for group in groups for name in group) != sorted(cases):
        raise ValueError("Cases lost during grouping")

    local = {
        "groups": groups,
        "cases": {case: [{"file": str(files[key][0]), "sha256": files[key][1]}
                         for key in roles] for case, roles in cases.items()},
    }
    output.mkdir(parents=True, exist_ok=False)
    save_json(output / "roster.json", local)
    result = {
        "controlled_cases": len(controls),
        "controlled_source_groups": len(existing),
        "controlled_target_kinds": dict(Counter(row["target_kind"] for row in controls.values())),
        "authored_cases": len(cases) - len(controls),
        "mixed_source_groups": sum(any(x in controls for x in group) and any(x not in controls for x in group)
                                   for group in groups),
        "source_groups": len(groups),
        "source_group_sizes": sorted(map(len, groups), reverse=True),
        "unique_verified_original_hashes": len({files[key][1] for key in used}),
        "verified_image_roles": sum(map(len, cases.values())),
        "format": "sealed-input-readiness",
        "image_decodes": 0,
        "model_runs": 0,
        "formal_evaluations": 0,
        "controlled_manifest_sha256": summary["manifest_sha256"],
        "local_roster_sha256": sha256((output / "roster.json").read_bytes()).hexdigest(),
    }
    save_json(output / "summary.json", result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    options = parser.parse_args()
    run(options.base, options.output, options.reverse)\n