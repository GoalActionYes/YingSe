"""Qualify the registered empty apartment and bind it to the documented Kockska revisions."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from audit_commons_original_reserve import observed
from freeze_sealed_global_controls import media_index
from prepare_commons_sealed_pairs import save_json
from probe_white_wall_reserve import compare, fingerprint, qualify_region, reference_groups
from verify_documented_edit_axes import previous_originals
from verify_vauxhall_brightness_pair import checked_json


HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[1] / "docs" / "research"
REFERENCE_EVIDENCE = "778d3dbea7fdb9243402e16e466f35972b6695ad28b556637cee55b44ab3f455"
BASE_SHA = "9fe92936e03818e07db0dbbab13f43c61da301e45cb9f2e23f2996a2e32555e8"
REFERENCE = "kockska-huset"
APARTMENT = {
    "page": "https://commons.wikimedia.org/w/index.php?title=File:Empty_Apartment_Room_Window.jpg&oldid=1228962170",
    "original": "https://upload.wikimedia.org/wikipedia/commons/7/78/Empty_Apartment_Room_Window.jpg",
    "author": "Punker1999",
    "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
    "sha1": "8c079203ddb043128db0d0a9820496191e6e5b79",
    "bytes": 2168822,
    "width": 3264,
    "height": 2448,
}
BOX = (510, 100, 690, 330)


def crosscheck(stamp, entries, reverse):
    distances = []
    for key, known in sorted(entries.items(), reverse=reverse):
        distance, flagged = compare(stamp, known)
        if flagged:
            raise ValueError(f"The apartment matched a registered image: {key}")
        distances.append(distance)
    if not distances:
        raise ValueError("Lost an expected exclusion index")
    return {"files": len(distances), "minimum_distance": min(distances)}


def run(base, original, output, reverse):
    old = checked_json(DOCS / "2026-12-05-point-wolfe-neutral-pair-evidence.json", REFERENCE_EVIDENCE, tracked=True)
    if old["additional_qualified_reference"] != REFERENCE:
        raise ValueError("The documented reference is no longer available for assignment")
    sources = old["audited_sources"]
    reference = sources[REFERENCE]
    if not reference["measured_axes"]["passes"] or reference["author"].casefold() == APARTMENT["author"].casefold():
        raise ValueError("The reference is unqualified or shares the target's author")

    target = observed(original, APARTMENT)
    if target["bytes_sha256"] != BASE_SHA or target["frame_count"] != 1 or target["gain_map_marker"]:
        raise ValueError("The registered target is not the expected single SDR JPEG")
    region = qualify_region(original, BOX)
    if not region["qualified"]:
        raise ValueError("The predeclared wall does not have enough measurable pixels")

    prior = previous_originals()
    intake = base / "documented-edit-axes-retry-20261205" / "originals"
    distances = {}
    for name, entry in sorted(sources.items(), reverse=reverse):
        for role, evidence in sorted(entry["revisions"].items(), reverse=reverse):
            label = f"{name}-{role}"
            observed_ref = observed(intake / f"{label}.jpg", evidence["publication"])
            if any(observed_ref[field] != evidence[key] for field, key in (
                ("bytes_sha256", "sha256"), ("pixels_sha256", "pixels_sha256")
            )):
                raise ValueError(f"Documented reference changed: {label}")
            if name == REFERENCE:
                distance, flagged = compare(target, observed_ref)
                if flagged:
                    raise ValueError(f"Target overlaps the selected reference: {label}")
                distances[role] = distance
            else:
                prior[label] = observed_ref

    for name in ("living-room.jpg", "office.jpg"):
        prior[name] = fingerprint(base / "white-wall-reserve-input-v1" / name)
    sealed = media_index(base)
    groups = {
        **reference_groups(),
        "earlier_documented_cases": prior,
        "sealed_inventory": {"/".join(key): item[1] for key, item in sealed.items()},
    }
    exclusion = {name: crosscheck(target, records, reverse) for name, records in groups.items()}
    if output.exists():
        raise FileExistsError(output)
    save_json(output, {
        "protocol_sha256": sha256(HERE.joinpath("kockska-apartment-freeze-protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "previous_reference_evidence_sha256": REFERENCE_EVIDENCE,
        "reference_key": REFERENCE,
        "reference": reference,
        "reference_target_distances": distances,
        "target": {**APARTMENT, "sha256": target["bytes_sha256"], "pixels_sha256": target["pixels_sha256"], "wall": region},
        "exclusion_indices": exclusion,
        "status": "frozen_technical_pair",
        "formal_evaluation_pairs": 0,
        "models_run": 0,
    })
    print(f"Empty apartment and {REFERENCE} frozen; {region['usable_pixels']} measurable wall pixels")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "original", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
