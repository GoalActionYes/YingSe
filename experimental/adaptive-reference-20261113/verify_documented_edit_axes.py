"""Check documented reference axes without running the grading model."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode

import numpy as np

from audit_commons_original_reserve import fingerprint_alert, observed
from audit_commons_portrait_reserve import exclusions, stable, summary
from prepare_commons_sealed_pairs import opener, request
from prepare_documented_references import BASE, BUDGET, audit, fetch, read, save_json
from verify_vauxhall_brightness_pair import LUMA, measure, shrink


REVISION = "09174271191d62aff72c69382552bcedcb0ffbd0"
SOURCE_ROWS = {
    "point-wolfe": ("Point Wolfe Bridge.jpg", "The Cosmonaut",
                    "2025-02-09T21:26:04Z", "2025-02-10T08:59:14Z"),
    "kockska-huset": ("Joergenkock3.jpg", "Lars A",
                      "2024-04-17T07:46:48Z", "2024-04-17T07:54:57Z"),
    "chuo-train": ("ChuoTrainTokyo.jpg", "Fg2",
                   "2004-11-13T23:37:18Z", "2005-09-18T06:03:56Z"),
    "schwarzkopf": ("NormanSchwarzkopf.jpg", "Russell Roederer",
                     "2010-12-22T09:26:14Z", "2013-03-20T18:29:31Z"),
}
AXES = {
    "point-wolfe": {"warmth": 1, "chroma": -1},
    "kockska-huset": {"chroma": 1, "contrast": 1},
}
ROLES = ("before", "edited")
PREVIOUS_POOL = BASE / "documented-reference-intake-20261205"


def freeze(pool):
    pool.mkdir(exist_ok=True)
    snapshot = pool / "snapshot.json"
    if snapshot.exists():
        select(snapshot.read_bytes())
        return
    query = {
        "action": "query", "format": "json", "formatversion": 2,
        "titles": "|".join(f"File:{row[0]}" for row in SOURCE_ROWS.values()),
        "prop": "imageinfo", "iilimit": 10, "iiprop": "url|sha1|size|mime|timestamp|user|comment|extmetadata",
        "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|ImageDescription|DateTimeOriginal",
        "iiextmetadatalanguage": "en",
    }
    raw = request(opener(), "https://commons.wikimedia.org/w/api.php?" + urlencode(query), 500_000)
    select(raw)
    with snapshot.open("xb") as stream:
        stream.write(raw)


def select(raw):
    snapshot = json.loads(raw)
    if "continue" in snapshot or "error" in snapshot:
        raise ValueError("Incomplete source metadata")
    pages = {page["title"]: page for page in snapshot["query"]["pages"]}
    families, rejected, sources = {}, {}, {}
    for name, (title, author, before, edited) in SOURCE_ROWS.items():
        page = pages[f"File:{title}"]
        versions = page["imageinfo"]
        revisions = {version["timestamp"]: version for version in versions}
        published = versions[0]["extmetadata"]
        rows, issues = {}, set()
        for role, timestamp in zip(ROLES, (before, edited), strict=True):
            entry = revisions[timestamp]
            row = summary({**page, "imageinfo": [{**entry, "extmetadata": published}]})
            if len(row["sha1"]) != 40:
                row["sha1"] = f'{int(row["sha1"], 36):040x}'
            row["uploader"] = entry["user"]
            row["upload_comment"] = entry["comment"]
            row_issues = set(exclusions(row)) - {"capture_date", "declared_derivative_or_monochrome"}
            if stable(row["author"]) != stable(author):
                row_issues.add("credited_author")
            if stable(row["uploader"]) != stable(author):
                row_issues.add("archive_uploader")
            issues.update(row_issues)
            rows[role] = row
        if rows["before"]["sha1"] == rows["edited"]["sha1"]:
            issues.add("same_revision_bytes")
        sources[name] = {"author": author, "axes": AXES.get(name, {}), "files": rows}
        if issues:
            rejected[name] = sorted(issues)
        else:
            families[name] = {"author": author, "files": rows}
    declared = sum(row["bytes"] for group in families.values() for row in group["files"].values())
    if declared > BUDGET or set(families) != set(AXES):
        raise ValueError("Sources differ from the declared intake scope")
    return {"revision": REVISION, "snapshot_sha256": sha256(raw).hexdigest(), "declared_bytes": declared,
            "families": families, "metadata_exclusions": rejected, "sources": sources}


def measure_axes(before, edited, expected):
    geometry = measure(before, edited)
    height, width = before.shape[:2]
    y, x = round(height * .05), round(width * .05)
    first, second = (image[y:height-y, x:width-x] for image in (before, edited))
    support = ((first >= 8) & (first <= 247) & (second >= 8) & (second <= 247)).all(axis=-1)
    first, second = first[support], second[support]
    delta = second - first
    contrast = [np.diff(np.percentile(image @ LUMA, (10, 90)))[0] for image in (first, second)]
    axes = {
        "warmth": float(np.median(delta[:, 0] - delta[:, 2])),
        "chroma": float(np.median(np.ptp(second, axis=-1) - np.ptp(first, axis=-1))),
        "contrast": float(contrast[1] - contrast[0]),
    }
    plausible_geometry = geometry["gradient_cosine"] >= .90 and geometry["common_support"] >= .50
    return {
        "geometry": {key: geometry[key] for key in ("analysis_dimensions", "gradient_cosine", "common_support",
                                                   "common_pixels")},
        "axis_changes_rgb8": axes,
        "expected_signs": expected,
        "passes": plausible_geometry and all(axes[key] * sign >= 1 for key, sign in expected.items()),
    }


def previous_originals():
    selection = read(PREVIOUS_POOL / "selection.json")
    intake = read(PREVIOUS_POOL / "audit-a.json")
    previous = {}
    for family in intake["source_families_sealed"]:
        for role, row in selection["families"][family]["files"].items():
            identity = f"{family}-{role}"
            previous[identity] = observed(PREVIOUS_POOL / "originals" / f"{identity}.jpg", row)
    return previous


def verify(pool, selection, output, reverse):
    audit_path = output.with_name(output.stem + "-audit.json")
    audit(pool, selection, audit_path, reverse)
    result = read(audit_path)
    previous = previous_originals()
    results = {}
    for name in sorted(result["source_families_sealed"], reverse=reverse):
        rows = selection["families"][name]["files"]
        paths = {role: pool / "originals" / f"{name}-{role}.jpg" for role in ROLES}
        matches = []
        for role in ROLES:
            image = observed(paths[role], rows[role])
            matches.extend(f"{role}: {key}" for key, data in previous.items() if fingerprint_alert(image, data))
        if matches:
            results[name] = {"prior_documented_matches": sorted(matches), "passes": False}
            continue
        try:
            results[name] = measure_axes(*(shrink(paths[role]) for role in ROLES), AXES[name])
        except ValueError as error:
            results[name] = {"issue": str(error), "passes": False}

    groups = {}
    for name, source in selection["sources"].items():
        groups[name] = {**source, "files": {
            role: {key: row[key] for key in ("page", "posted", "sha1", "bytes", "width", "height",
                                            "uploader", "upload_comment", "license", "license_url")}
            for role, row in source["files"].items()
        }}
    save_json(output, {**result, "sources": groups, "prior_documented_files": len(previous),
                       "axis_results": results,
                       "qualified_axis_sources": sorted(name for name, data in results.items() if data["passes"])})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "fetch", "verify"))
    parser.add_argument("pool", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze(args.pool)
        raise SystemExit(0)
    selection = select((args.pool / "snapshot.json").read_bytes())
    path = args.pool / "selection.json"
    if args.mode == "fetch":
        if path.exists() and read(path) != selection:
            raise ValueError("Frozen selection changed")
        save_json(path, selection)
        fetch(args.pool, selection)
    else:
        if args.report is None:
            parser.error("verify requires --report")
        if read(path) != selection:
            raise ValueError("Frozen selection changed")
        verify(args.pool, selection, args.report, args.reverse)
