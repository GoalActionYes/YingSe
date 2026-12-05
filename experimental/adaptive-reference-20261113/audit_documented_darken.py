"""Admit documented darkening references with fresh portrait and white-wall targets."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from audit_commons_original_reserve import fingerprint_alert, observed
from audit_commons_portrait_reserve import exclusions, summary
from audit_sealed_pair_metadata import author
from prepare_documented_references import audit, fetch, read, save_json
from probe_white_wall_reserve import fingerprint, qualify_region
from verify_documented_edit_axes import previous_originals
from triplet_color import to_srgb
from verify_vauxhall_brightness_pair import measure, shrink


PROTOCOL = Path(__file__).with_name("documented-darken-intake-protocol.md")
DEVELOPMENT_HEAD = "5143ee89a8bdf34e23aa0c39f45eb9393ea6affb"
SOURCES = {
    "baeza": ("Baeza - Ayntamiento - 02.jpg", "Benjamin Smith", "Benjism89", {
        "before": "2024-07-07T12:15:58Z", "edited": "2024-07-09T18:48:35Z"}),
    "roxbury": ("Roxbury Crossing MBTA Orange Line Station, May 2026.jpg", "IliketrainsR211T", "IliketrainsR211T", {
        "before": "2026-05-08T00:08:24Z", "edited": "2026-05-08T11:02:32Z"}),
    "headshot": ("Headshot CC.jpg", "CivicMinistry", "CivicMinistry", {"target": "2024-05-12T17:11:43Z"}),
    "corridor": ("Corridor en blanc.jpg", "Bricetofly", "Bricetofly", {"target": "2026-01-02T16:48:09Z"}),
}
PAIRINGS = {"baeza": "headshot", "roxbury": "corridor"}


def selection(pool):
    snapshot = pool / "snapshot.json"
    catalog = read(snapshot)
    pages = {page["title"]: page for page in catalog["query"]["pages"]}
    families = {}
    for name, (title, maker, account, versions) in SOURCES.items():
        page = pages[f"File:{title}"]
        history = page["imageinfo"]
        history_by_time = {v["timestamp"]: v for v in history}
        files = {}
        for role, timestamp in versions.items():
            version = history_by_time[timestamp]
            row = summary({**page, "imageinfo": [{**version, "extmetadata": history[0]["extmetadata"]}]})
            if row["license_url"] == "http://creativecommons.org/publicdomain/zero/1.0/deed.en":
                row["license_url"] = "https://creativecommons.org/publicdomain/zero/1.0/"
            if len(row["sha1"]) != 40:
                row["sha1"] = f"{int(row['sha1'], 36):040x}"
            if author(row["author"]) != author(maker) or author(version["user"]) != author(account):
                raise ValueError(f"Unexpected creator or uploader in {name}/{role}")
            problems = set(exclusions(row)) - {"capture_date", "declared_derivative_or_monochrome"}
            if problems:
                raise ValueError(f"Disqualified metadata for {name}/{role}: {sorted(problems)}")
            row["upload_note"] = version["comment"]
            row["uploader"] = version["user"]
            files[role] = row
        families[name] = {"author": maker, "files": files}
    total = sum(row["bytes"] for family in families.values() for row in family["files"].values())
    if total > 36 * 2**20:
        raise ValueError("Original archive budget exceeded")
    if any(len({row["sha1"] for row in f["files"].values()}) != len(f["files"]) for f in families.values()):
        raise ValueError("Two edited revisions identify the same file")
    return {"families": families, "revision": DEVELOPMENT_HEAD, "snapshot_sha256": sha256(snapshot.read_bytes()).hexdigest(),
            "declared_bytes": total, "metadata_exclusions": {}}


def other_owned_files(base):
    prior = previous_originals()
    directory = base / "documented-edit-axes-retry-20261205/originals"
    for name in ("point-wolfe", "kockska-huset"):
        for role in ("before", "edited"):
            key = f"{name}-{role}"
            prior[key] = fingerprint(directory / f"{key}.jpg")
    for name in ("office.jpg", "living-room.jpg"):
        prior[name] = fingerprint(base / "white-wall-reserve-input-v1" / name)
    prior["empty-apartment"] = fingerprint(base / "kockska-apartment-freeze-20261205/apartment.jpg")
    return prior


def inspect_picture_frames(file):
    with Image.open(file) as image:
        profile = image.info.get("icc_profile")
        frames = getattr(image, "n_frames", 1)
        mp_entries = image.mpinfo[0xB002] if image.format == "MPO" else []
        primary = mp_entries[0]["Attribute"]["MPType"] if mp_entries else "single JPEG"
        if primary not in {"single JPEG", "Baseline MP Primary Image"}:
            raise ValueError("Unexpected primary image type")
        auxiliary = []
        for position in range(1, frames):
            image.seek(position)
            media_type = mp_entries[position]["Attribute"]["MPType"]
            is_gain_map = any(b"HDRGainMap" in data or b"hdrgm:" in data
                              for tag, data in image.applist if tag == "APP1")
            if not (media_type.startswith("Large Thumbnail") or is_gain_map):
                raise ValueError("The additional JPEG image has no recognized auxiliary role")
            auxiliary.append({"kind": "HDR gain map" if is_gain_map else "thumbnail",
                              "dimensions": list(image.size), "pixel_sha256": sha256(image.tobytes()).hexdigest()})
    return {"primary": primary, "icc_sha256": sha256(profile).hexdigest() if profile else None,
            "auxiliary": auxiliary}


def spatial_base(file):
    with Image.open(file) as image:
        prepared, _ = to_srgb(ImageOps.exif_transpose(image).convert("RGB"))
        prepared.thumbnail((768, 768), Image.Resampling.LANCZOS)
        return np.asarray(prepared, dtype=np.float64)


def darkening_axis(images):
    result = measure(*images)
    result["passes"] = (result["gradient_cosine"] >= .90 and result["common_support"] >= .50
                        and result["median_luma_delta"] <= -1.)
    return result

def verify(base, pool, chosen, output, region_path, reverse):
    audit_path = output.with_name(f"{output.stem}-provenance.json")
    audit(pool, chosen, audit_path, reverse)
    receipt = read(audit_path)
    outside = other_owned_files(base)
    measures, targets, conflicts, frames = {}, {}, {}, {}
    originals = pool / "originals"
    regions = read(region_path) if region_path is not None else {}
    passed = set(receipt["source_families_sealed"])
    for name in sorted(passed, reverse=reverse):
        files = chosen["families"][name]["files"]
        for role, asset in sorted(files.items(), reverse=reverse):
            key = f"{name}-{role}"
            path = originals / f"{key}.jpg"
            photo = observed(path, asset)
            try:
                frames[key] = inspect_picture_frames(path)
            except ValueError as error:
                conflicts[key] = str(error)
            alerts = sorted(known for known, stamp in outside.items() if fingerprint_alert(photo, stamp))
            if alerts:
                conflicts[key] = {"prior_documented_matches": alerts}
        if any(key.startswith(name + "-") for key in conflicts):
            continue
        if name in PAIRINGS:
            paths = [originals / f"{name}-{role}.jpg" for role in ("before", "edited")]
            stable_axis = darkening_axis([shrink(path) for path in paths])
            spatial_axis = darkening_axis([spatial_base(path) for path in paths])
            measures[name] = {"stable_base": stable_axis, "spatial_base": spatial_axis,
                              "passes": stable_axis["passes"] and spatial_axis["passes"]}
        elif name in regions:
            checks = {area: qualify_region(originals / f"{name}-target.jpg", tuple(box))
                      for area, box in regions[name].items()}
            targets[name] = {"areas": checks, "passes": bool(checks) and all(x["qualified"] for x in checks.values())}
    ready = sorted(name for name, target in PAIRINGS.items() if measures.get(name, {}).get("passes")
                   and targets.get(target, {}).get("passes"))
    public_files = {}
    for family, group in chosen["families"].items():
        for role, row in group["files"].items():
            key = f"{family}-{role}"
            public_files[key] = {**receipt["files"][key], "author": row["author"],
                                 "uploader": row["uploader"], "upload_note": row["upload_note"]}
    report = {**receipt, "files": public_files, "axes": measures, "targets": targets, "prior_conflicts": conflicts,
              "earlier_technical_files_checked": len(outside), "image_frames": frames, "technical_pairs": {key: PAIRINGS[key] for key in ready},
              "protocol_sha256_lf": sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "formal_evaluation_pairs": 0, "candidate_runs": 0}
    save_json(output, report)
    print(f"{receipt['verified_files']} originals, verified darker references:",
          sorted(k for k, row in measures.items() if row["passes"]), "technical pairs:", ready, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fetch", "verify"))
    parser.add_argument("base", type=Path)
    parser.add_argument("pool", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--regions", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    selected = selection(args.pool)
    freeze = args.pool / "selection.json"
    if args.mode == "fetch":
        if freeze.exists() and read(freeze) != selected:
            raise ValueError("The source selection has changed")
        save_json(freeze, selected)
        fetch(args.pool, selected)
    else:
        if args.report is None:
            parser.error("verify requires --report")
        if read(freeze) != selected:
            raise ValueError("The source selection has changed")
        verify(args.base, args.pool, selected, args.report, args.regions, args.reverse)
