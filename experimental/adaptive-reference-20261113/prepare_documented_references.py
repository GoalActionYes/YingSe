"""Freeze and verify published reference edits without rendering or model selection."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
from itertools import combinations
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from audit_commons_original_reserve import fingerprint_alert, observed
from audit_commons_portrait_reserve import development_matches, exclusions, stable, summary
from audit_sealed_pair_metadata import COMMONS, FLICKR, ORIGINALS, author as author_key
from prepare_commons_sealed_pairs import opener, request, save_json
from probe_pst50_reserve_fingerprints import cached_consumed, load_entries, local_consumed


BASE = Path("outputs/adaptive-reference-20261113")
REVISION = "cbe7a01c327b56156d1446ae6aae6d1326c704d9"
BUDGET = 36 * 2**20
DOBSON = "File:Dobson Stream by Wharfedale hut with the moon, Mt Oxford area, Canterbury, New Zealand.jpg"
VAUXHALL = "File:Vauxhall tube station subway, July 2024.jpg"
FAMILIES = {
    "tajik": (
        "Ibrahimjon", "increased contrast and saturation",
        ("File:Tajik mountains.jpg", ""), ("File:Tajik mountains edit.jpg", ""),
    ),
    "don-mills": (
        "Jerome C. Skeene", "increased saturation, adjusted contrast and brightness, enhanced sky detail",
        ("File:Don Mills Centre 04.JPG", ""), ("File:Don Mills Centre 04a.jpg", ""),
    ),
    "vauxhall": (
        "PEPSI697", "increased brightness",
        (VAUXHALL, "2024-07-07T20:12"), (VAUXHALL, "2024-07-08T16:29"),
    ),
    "dobson": (
        "Podzemnik", "warmer appearance by author's documented temperature adjustment",
        (DOBSON, "2019-07-23T10:14"), (DOBSON, "2019-07-25T01:06"),
    ),
}


def read(path):
    return json.loads(path.read_bytes())


def freeze(pool):
    pool.mkdir(parents=True)
    titles = {title for _, _, before, after in FAMILIES.values() for title, _ in (before, after)}
    query = {
        "action": "query", "format": "json", "formatversion": 2, "titles": "|".join(sorted(titles)),
        "prop": "imageinfo", "iilimit": 5, "iiprop": "url|sha1|size|mime|timestamp|user|comment|extmetadata",
        "iiextmetadatafilter": "Artist|Credit|LicenseShortName|LicenseUrl|ImageDescription|DateTimeOriginal",
        "iiextmetadatalanguage": "en",
    }
    raw = request(opener(), "https://commons.wikimedia.org/w/api.php?" + urlencode(query), 500_000)
    (pool / "snapshot.json").write_bytes(raw)
    save_json(pool / "selection.json", select(raw))


def select(raw):
    decoded = json.loads(raw)
    if "continue" in decoded or "error" in decoded:
        raise ValueError("The file metadata response is incomplete")
    pages = {row["title"]: row for row in decoded["query"]["pages"]}

    entries = {}
    failures = {}
    for family, (author, change, before, after) in FAMILIES.items():
        selected = {}
        for role, (title, minute) in (("before", before), ("edited", after)):
            page = pages.get(title, {})
            versions = page.get("imageinfo", [])
            matches = [v for v in versions if v["timestamp"].startswith(minute)] if minute else versions[:1]
            if len(matches) != 1:
                failures[family] = f"missing or ambiguous {role} revision"
                break
            current, chosen = versions[0], matches[0]
            chosen = {**chosen, "extmetadata": current["extmetadata"]}
            row = summary({**page, "imageinfo": [chosen]})
            row["sha1"] = chosen["sha1"]
            if len(row["sha1"]) != 40:
                row["sha1"] = f'{int(row["sha1"], 36):040x}'
            row["upload_comment"] = chosen.get("comment", "")
            row["uploader"] = chosen.get("user", "")
            rejected = set(exclusions(row)) - {"capture_date", "declared_derivative_or_monochrome"}
            if chosen["timestamp"] != current["timestamp"] and stable(row["uploader"]) != stable(author):
                rejected.add("archive_uploader")
            if rejected:
                failures[family] = f'{role}: {", ".join(sorted(rejected))}'
                break
            selected[role] = row
        if len(selected) == 2:
            if selected["before"]["sha1"] == selected["edited"]["sha1"]:
                failures[family] = "both revisions identify the same file"
            else:
                entries[family] = {"author": author, "change": change, "files": selected}

    total = sum(row["bytes"] for group in entries.values() for row in group["files"].values())
    if total > BUDGET:
        raise ValueError(f"Selected source bytes {total} exceed the declared budget")
    return {
        "revision": REVISION, "snapshot_sha256": sha256(raw).hexdigest(),
        "declared_bytes": total, "families": entries, "metadata_exclusions": failures,
    }


def fetch(pool, selection):
    output = pool / "originals"
    output.mkdir(exist_ok=True)
    client = opener()
    results = {}
    rate_limited = False
    for family, group in selection["families"].items():
        for role, row in group["files"].items():
            key = f"{family}-{role}"
            path = output / f"{key}.jpg"
            if not path.exists() and rate_limited:
                results[key] = "deferred after HTTP 429"
                continue
            try:
                if not path.exists():
                    blob = request(client, row["original"], row["bytes"])
                    if len(blob) != row["bytes"] or sha1(blob).hexdigest() != row["sha1"]:
                        raise ValueError("published size or SHA-1 does not match")
                    path.write_bytes(blob)
                results[key] = "received"
            except (OSError, ValueError) as err:
                results[key] = str(err)
                if isinstance(err, HTTPError) and err.code == 429:
                    rate_limited = True
            print(key, results[key], flush=True)
    save_json(pool / "downloads.json", {
        "selection_sha256": sha256((pool / "selection.json").read_bytes()).hexdigest(), "files": results,
    })


def audit(pool, selection, report, reverse):
    old = read(BASE / ORIGINALS)
    commons = read(BASE / COMMONS / "audit-a/pair-candidates.json")
    flickr = read(BASE / FLICKR / "audit-a/records.json")
    sealed = {
        **{f"commons/{key}": row for key, row in old["portraits_and_interiors"].items()},
        **{f"commons/{key}": row for key, row in commons["new_original_index"].items()},
        **{f"flickr/{key}": row for key, row in flickr["photos"].items()},
    }
    commons_selection = read(BASE / COMMONS / "candidates.json")
    flickr_reviews = read(BASE / FLICKR / "primary-review.json")
    common_rows = {**old["sources"], **{str(row["pageid"]): row for row in commons_selection["source_selection"]}}
    old_authors = {author_key(common_rows[key.split("/")[1]]["author"])
                   for key in sealed if key.startswith("commons/")}
    old_authors.update(author_key(flickr_reviews[key]["primary_creator"]) for key in flickr["photos"])
    new_authors = [author_key(group["author"]) for group in selection["families"].values()]
    development = local_consumed(load_entries())
    development.update({item[0]: {"fingerprints": [item[1]], "pixels_sha256": item[2]}
                        for item in cached_consumed().values()})
    receipt = read(pool / "downloads.json")
    if receipt["selection_sha256"] != sha256((pool / "selection.json").read_bytes()).hexdigest():
        raise ValueError("The download receipt is for a different selection")
    outcomes = receipt["files"]
    rows, fingerprints, pending = {}, {}, {}
    for family, group in sorted(selection["families"].items(), reverse=reverse):
        issues = pending.setdefault(family, [])
        name = author_key(group["author"])
        if name in old_authors or new_authors.count(name) > 1:
            issues.append("registered-author-match")
        for role, row in sorted(group["files"].items(), reverse=reverse):
            key = f"{family}-{role}"
            rows[key] = row
            file = pool / "originals" / f"{key}.jpg"
            try:
                fingerprints[key] = observed(file, row)
            except (OSError, ValueError):
                issues.append(f'{role}: {outcomes[key] if not file.exists() else "failed byte or decode verification"}')
                continue
            for name, index in (("development", development), ("sealed", sealed)):
                matches = sorted(identity for identity, data in index.items()
                                 if fingerprint_alert(fingerprints[key], data))
                issues.extend(f"{role}: {name}/{identity}" for identity in matches)

    for key, hits in development_matches(rows, selection["revision"]).items():
        family, role = key.rsplit("-", 1)
        pending[family].extend(f"{role}: tracked source/{path}" for path in hits)
    for left, right in combinations(sorted(fingerprints), 2):
        family_a, family_b = left.rsplit("-", 1)[0], right.rsplit("-", 1)[0]
        if family_a != family_b and fingerprint_alert(fingerprints[left], fingerprints[right]):
            pending[family_a].append(f"cross-family fingerprint: {right}")
            pending[family_b].append(f"cross-family fingerprint: {left}")

    frozen = sorted(family for family, issues in pending.items() if not issues)
    files = {}
    for key, row in rows.items():
        files[key] = {field: row[field] for field in
                      ("pageid", "posted", "width", "height", "bytes", "page", "sha1", "license_url")}
        if key in fingerprints:
            files[key]["verified_sha256"] = fingerprints[key]["bytes_sha256"]
    save_json(report, {
        "selection_sha256": sha256((pool / "selection.json").read_bytes()).hexdigest(),
        "snapshot_sha256": selection["snapshot_sha256"], "revision": selection["revision"],
        "development_fingerprints": len(development), "prior_sealed_fingerprints": len(sealed),
        "declared_bytes": selection["declared_bytes"], "source_families_sealed": frozen,
        "formal_evaluation_pairs": 0, "metadata_exclusions": selection["metadata_exclusions"],
        "pending": {key: sorted(issues) for key, issues in pending.items() if issues},
        "files": files,
        "verified_files": len(fingerprints),
    })


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "fetch", "audit"))
    parser.add_argument("pool", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze(args.pool)
        return
    selection = read(args.pool / "selection.json")
    if select((args.pool / "snapshot.json").read_bytes()) != selection:
        raise ValueError("The frozen source metadata or selection has changed")
    if args.mode == "fetch":
        fetch(args.pool, selection)
        return
    if args.report is None:
        parser.error("audit requires --report")
    audit(args.pool, selection, args.report, args.reverse)


if __name__ == "__main__":
    main()
