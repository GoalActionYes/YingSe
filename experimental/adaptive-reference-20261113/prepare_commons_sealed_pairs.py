"""Supplement a sealed Commons pool and plan source-disjoint candidate pairs."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha1, sha256
from itertools import combinations
import json
import os
from pathlib import Path
from shutil import copyfile
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from audit_commons_original_reserve import fingerprint_alert, observed
from audit_commons_portrait_reserve import development_matches, exclusions, source_groups, summary
from probe_pst50_reserve_fingerprints import cached_consumed, load_entries, local_consumed


PROTOCOL = Path(__file__).with_name("commons-sealed-pairs-protocol.md")
OLD_RECEIPT = "6cc8189d356a0b9a7f531d6c6af1a9dfcef23127864e5fbd3efd31dae46ac86a"
ARCHIVE_CAP = 200_000_000
IMAGE_COUNT_CAP = 45
CATEGORIES = {
    "2026 portrait photographs": "portrait",
    "Men in 2026": "portrait",
    "Women in 2026": "portrait",
    "Actors in 2026": "portrait",
    "Fashion in 2026": "portrait",
    "Official Scottish Parliamentary photographs 2026": "portrait",
    "Official United Kingdom Parliamentary photographs 2026": "portrait",
    "Educational institutions photographed in 2026": "general",
    "White interiors of buildings": "interior",
    "Shop interiors in 2026": "interior",
    "Restaurants photographed in 2026": "general",
    "Building interiors in 2026": "interior",
    "Church interiors in 2026": "interior",
    "Library interiors in 2026": "interior",
    "Gardens photographed in 2026": "general",
}
METADATA = "DateTimeOriginal|Artist|Credit|LicenseShortName|LicenseUrl|Restrictions|Categories"
SEARCH_KINDS = {"interior": "interior", "library": "interior", "atrium": "interior",
                "headshot": "portrait", "portrait": "portrait"}


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode())


def opener():
    address = os.environ.get("YINGSE_COMMONS_PROXY", "")
    return build_opener(ProxyHandler({"http": address, "https": address}) if address else ProxyHandler())


def request(client, url, cap):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname not in ("commons.wikimedia.org", "upload.wikimedia.org"):
        raise ValueError("Unexpected source host")
    for attempt in range(2):
        try:
            req = Request(url, headers={"User-Agent": "YingSe course research / Commons source audit"})
            with client.open(req, timeout=15) as response:
                actual = urlsplit(response.geturl())
                if actual.scheme != "https" or actual.hostname not in ("commons.wikimedia.org", "upload.wikimedia.org"):
                    raise ValueError("Unexpected redirect host")
                data = response.read(cap + 1)
                if len(data) > cap:
                    raise ValueError("Declared transfer budget exceeded")
                return data
        except (URLError, TimeoutError) as err:
            if attempt == 1 or isinstance(err, HTTPError) and err.code not in (500, 502, 503, 504):
                raise
            sleep(2)
    raise AssertionError("Unreachable")


def collect(root):
    root.mkdir()
    client = opener()
    files = []
    for i, category in enumerate(CATEGORIES):
        state = {}
        for page in range(2):
            query = {"action": "query", "format": "json", "formatversion": 2, "generator": "categorymembers",
                     "gcmtitle": "Category:" + category, "gcmtype": "file", "gcmlimit": 50,
                     "prop": "imageinfo", "iiprop": "sha1|timestamp|size|mime|url|extmetadata",
                     "iiextmetadatafilter": METADATA, "iiextmetadatalanguage": "en", **state}
            try:
                data = request(client, "https://commons.wikimedia.org/w/api.php?" + urlencode(query), 500_000)
                decoded = json.loads(data)
                if "error" in decoded:
                    raise ValueError(decoded["error"]["code"])
            except (URLError, TimeoutError, ValueError) as err:
                files.append({"category": category, "page": page, "failure": str(err)})
                break
            path = root / f"page-{i:02d}-{page}.json"
            path.write_bytes(data)
            files.append({"category": category, "page": page, "file": path.name, "sha256": checksum(path),
                          "records": len(decoded.get("query", {}).get("pages", []))})
            state = decoded.get("continue", {})
            if "gcmcontinue" not in state:
                break
            sleep(.3)
        print(category, sum(row.get("records", 0) for row in files if row["category"] == category), flush=True)
    save_json(root / "snapshot.json", files)


def supplement(existing, root):
    root.mkdir()
    client = opener()
    files = json.loads((existing / "snapshot.json").read_bytes())
    for row in files:
        if "file" in row:
            source = existing / row["file"]
            if checksum(source) != row["sha256"]:
                raise ValueError("Changed original directory snapshot")
            copyfile(source, root / row["file"])
    for word, kind in SEARCH_KINDS.items():
        term = f"intitle:2026 intitle:{word}"
        query = {"action": "query", "format": "json", "formatversion": 2, "generator": "search",
                 "gsrnamespace": 6, "gsrsearch": term, "gsrlimit": 50, "prop": "imageinfo",
                 "iiprop": "sha1|timestamp|size|mime|url|extmetadata",
                 "iiextmetadatafilter": METADATA, "iiextmetadatalanguage": "en"}
        category = f"file search: {term}"
        try:
            data = request(client, "https://commons.wikimedia.org/w/api.php?" + urlencode(query), 500_000)
            decoded = json.loads(data)
            if "error" in decoded:
                raise ValueError(decoded["error"]["code"])
        except (URLError, TimeoutError, ValueError) as err:
            files.append({"category": category, "failure": str(err), "kind": kind})
            print(category, str(err), flush=True)
            continue
        path = root / f"search-{word}.json"
        path.write_bytes(data)
        count = len(decoded.get("query", {}).get("pages", []))
        files.append({"category": category, "file": path.name, "sha256": checksum(path), "records": count, "kind": kind})
        print(category, count, flush=True)
        sleep(.8)
    save_json(root / "snapshot.json", files)


def old_reference(base):
    old = base / "commons-original-reserve-20261203" / "verified-a" / "receipt.json"
    if checksum(old) != OLD_RECEIPT:
        raise ValueError("The first sealed manifest changed")
    return json.loads(old.read_bytes())


def selection(base, snapshot, revision, output):
    metadata = json.loads((snapshot / "snapshot.json").read_bytes())
    previous = old_reference(base)
    old = {int(key): row for key, row in previous["sources"].items()}
    rows = {}
    categories = {}
    kinds = dict(CATEGORIES)
    rejected = Counter()
    for record in metadata:
        if "file" not in record:
            continue
        path = snapshot / record["file"]
        if checksum(path) != record["sha256"]:
            raise ValueError("Changed category snapshot")
        category = record["category"]
        if "kind" in record:
            kinds[category] = record["kind"]
        for file in json.loads(path.read_bytes()).get("query", {}).get("pages", []):
            if not file.get("imageinfo"):
                continue
            row = summary(file)
            pageid = row["pageid"]
            issues = exclusions(row)
            if issues:
                rejected.update(issues)
                continue
            if pageid in rows and rows[pageid] != row:
                raise ValueError(f"Duplicate metadata file changed during the snapshot: {pageid}")
            rows[pageid] = row
            categories.setdefault(pageid, set()).add(category)
    verified_old = {page: info for page, info in old.items() if str(page) in previous["portraits_and_interiors"]}
    combined = {**rows, **verified_old}
    known = development_matches({key: row for key, row in rows.items() if key not in verified_old}, revision)
    elected, blocked = [], 0
    for group in source_groups(combined):
        if set(group) & verified_old.keys() or set(group) & known.keys():
            blocked += 1
            continue
        prefer = min(group, key=lambda page: (combined[page]["bytes"], page))
        row = combined[prefer]
        if row["bytes"] < 1 or row["bytes"] >= ARCHIVE_CAP:
            continue
        tags = sorted(categories[prefer])
        role = next((kind for kind in ("portrait", "interior") if any(kinds[tag] == kind for tag in tags)), "general")
        elected.append({**row, "kind": role, "categories_in_snapshot": tags, "group_members": group})
    selected = []
    byte_count = 0
    remaining = list(elected)
    category_counts = Counter()
    while len(selected) < IMAGE_COUNT_CAP and remaining:
        candidate = min(remaining, key=lambda x: (min(category_counts[tag] for tag in x["categories_in_snapshot"]),
                                                  x["bytes"], x["pageid"]))
        remaining.remove(candidate)
        if byte_count + candidate["bytes"] > ARCHIVE_CAP:
            continue
        selected.append(candidate)
        byte_count += candidate["bytes"]
        category_counts.update(candidate["categories_in_snapshot"])
    output.mkdir()
    save_json(output / "candidates.json", {"protocol": checksum(PROTOCOL), "revision": revision, "eligible_groups": len(elected),
                                          "initial_metadata_matches": len(rows), "blocked_groups": blocked, "filter_reasons": rejected,
                                          "declared_bytes": byte_count, "snapshot": checksum(snapshot / "snapshot.json"),
                                          "source_selection": selected, "kind_counts": Counter(x["kind"] for x in selected)})
    print(len(rows), "filtered metadata", len(elected), "eligible groups", len(selected), "selected",
          byte_count, "bytes", dict(Counter(x["kind"] for x in selected)), flush=True)


def retrieve(pool):
    manifest = json.loads((pool / "candidates.json").read_bytes())
    rows = manifest["source_selection"]
    if len(rows) > IMAGE_COUNT_CAP or sum(row["bytes"] for row in rows) != manifest["declared_bytes"] or (
        manifest["declared_bytes"] > ARCHIVE_CAP
    ):
        raise ValueError("Frozen media intake exceeds its prespecified scope")
    output = pool / "originals"
    output.mkdir(exist_ok=True)
    received = {}
    client = opener()
    rate_limited = False
    for row in rows:
        name = str(row["pageid"])
        path = output / f"{name}.jpg"
        if rate_limited and not path.exists():
            received[name] = {"failure": "Deferred after HTTP 429"}
            continue
        try:
            blob = path.read_bytes() if path.exists() else request(client, row["original"], row["bytes"])
            if len(blob) != row["bytes"] or sha1(blob).hexdigest() != row["sha1"]:
                raise ValueError("Original size or digest did not match")
            if not path.exists():
                path.write_bytes(blob)
            received[name] = {"bytes": len(blob), "sha256": sha256(blob).hexdigest()}
        except (OSError, ValueError) as err:
            received[name] = {"failure": str(err)}
            if isinstance(err, HTTPError) and err.code == 429:
                rate_limited = True
        print(name, "verified" if "bytes" in received[name] else "unavailable", flush=True)
        sleep(.45)
    report = {"frozen_list": checksum(pool / "candidates.json"), "files": received}
    save_json(pool / "downloads.json", report)


def overlaps(previous, inventory, new_rows):
    groups = [set(map(int, group)) for group in previous["provisional_groups"]]
    excluded = {}
    developments = local_consumed(load_entries())
    developments.update({entry[0]: {"fingerprints": [entry[1]], "pixels_sha256": entry[2]}
                         for entry in cached_consumed().values()})
    old_pictures = {int(key): row for key, row in previous["portraits_and_interiors"].items()}
    for key, identity in inventory.items():
        matched = [name for name, prior in developments.items() if fingerprint_alert(identity, prior)]
        if matched:
            excluded[key] = sorted(matched)
        else:
            groups.append({key})
    all_photos = {**old_pictures, **{key: item for key, item in inventory.items() if key not in excluded}}
    associations = []
    for left, right in combinations(sorted(all_photos), 2):
        if left not in new_rows and right not in new_rows:
            continue
        alert = fingerprint_alert(all_photos[left], all_photos[right])
        if not alert:
            continue
        associations.append({"pages": [left, right], **alert})
        selected = [group for group in groups if left in group or right in group]
        if len(selected) == 2:
            groups = [group for group in groups if all(group is not other for other in selected)]
            groups.append(set.union(*selected))
    return sorted(sorted(group) for group in groups), excluded, associations, len(developments)


def pair_candidates(groups, photographs):
    representatives = [min(group, key=lambda key: (photographs[key]["kind"] == "general",
                                                    photographs[key]["bytes"], key)) for group in groups]
    lanes = {kind: [key for key in sorted(representatives) if photographs[key]["kind"] == kind]
             for kind in ("portrait", "interior")}
    targets = []
    max_pairs = min(30, len(representatives) // 2)
    while len(targets) < max_pairs:
        requested = "interior" if len(targets) % 3 == 2 else "portrait"
        if lanes[requested]:
            targets.append(lanes[requested].pop(0))
        elif any(lanes.values()):
            remaining = next(keys for keys in lanes.values() if keys)
            targets.append(remaining.pop(0))
        else:
            break
    refs = sorted(set(representatives) - set(targets))
    return [{"case": i, "target": target, "reference": reference, "target_kind": photographs[target]["kind"],
             "status": "needs_capture_family_and_region_qualification"}
            for i, (target, reference) in enumerate(zip(targets, refs), 1)]


def audit(base, pool, output, reverse):
    previous = old_reference(base)
    original = {int(page): row for page, row in previous["sources"].items()}
    source_file = pool / "candidates.json"
    frozen = json.loads(source_file.read_bytes())
    downloads = json.loads((pool / "downloads.json").read_bytes())
    if downloads["frozen_list"] != checksum(source_file):
        raise ValueError("Download receipt did not refer to selected sources")
    new = {row["pageid"]: row for row in frozen["source_selection"]}
    inventory, failed = {}, {}
    for page in sorted(new, reverse=reverse):
        receipt = downloads["files"][str(page)]
        if "failure" in receipt:
            failed[page] = receipt["failure"]
            continue
        path = pool / "originals" / f"{page}.jpg"
        if checksum(path) != receipt["sha256"]:
            raise ValueError(f"Local original changed: {page}")
        try:
            inventory[page] = observed(path, new[page])
        except (OSError, ValueError) as err:
            failed[page] = str(err)
    groups, exclusions, linked, index_count = overlaps(previous, inventory, new)
    plan = pair_candidates(groups, {**original, **new})
    output.mkdir()
    photo_choices = {item[role] for item in plan for role in ("target", "reference")}
    if len(photo_choices) != 2 * len(plan) or len([group for group in groups if set(group) & photo_choices]) != len(photo_choices):
        raise ValueError("Prospective same-source roles overlap")
    save_json(output / "pair-candidates.json", {
        "former_receipt": OLD_RECEIPT, "second_candidate_sha256": checksum(source_file),
        "groups": groups, "candidates": plan, "failed_originals": failed,
        "excluded_due_to_development": exclusions, "new_links": linked, "new_original_index": inventory})
    data = {"previous_originals": len(original), "received": len(inventory),
            "new_bytes": sum(new[page]["bytes"] for page in inventory),
            "groups": len(groups), "new_development_perceptual_alerts": len(exclusions),
            "new_linked_pairs": len(linked), "existing_index_count": index_count,
            "draft_pairs": len(plan), "draft_targets": Counter(row["target_kind"] for row in plan),
            "qualified_pairs": 0, "predictions": 0, "protocol": checksum(PROTOCOL),
            "driver": checksum(Path(__file__)), "pair_manifest": checksum(output / "pair-candidates.json")}
    save_json(output / "summary.json", data)
    print(data, flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="cmd", required=True)
    p = subs.add_parser("collect")
    p.add_argument("root", type=Path)
    p = subs.add_parser("supplement")
    p.add_argument("existing", type=Path)
    p.add_argument("root", type=Path)
    p = subs.add_parser("selection")
    p.add_argument("base", type=Path)
    p.add_argument("snapshot", type=Path)
    p.add_argument("revision")
    p.add_argument("output", type=Path)
    p = subs.add_parser("retrieve")
    p.add_argument("pool", type=Path)
    p = subs.add_parser("audit")
    for name in ("base", "pool", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--reverse", action="store_true")
    args = vars(cli.parse_args())
    task = args.pop("cmd")
    {"collect": collect, "supplement": supplement, "selection": selection, "retrieve": retrieve, "audit": audit}[task](**args)
