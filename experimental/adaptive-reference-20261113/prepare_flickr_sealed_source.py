"""Prepare a supplemental sealed Flickr photo manifest from public metadata."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha1, sha256
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import subprocess

from audit_commons_original_reserve import fingerprint_alert, observed
from prepare_commons_sealed_pairs import old_reference
from probe_pst50_reserve_fingerprints import cached_consumed, load_entries, local_consumed


QUERIES = (
    ("portrait", "natural light portrait"),
    ("portrait", "outdoor portrait headshot"),
    ("interior", "white wall living room"),
    ("interior", "white wall office"),
    ("portrait", "window light portrait"),
    ("portrait", "studio portrait headshot"),
    ("portrait", "portrait outdoors daylight"),
    ("interior", "white wall kitchen interior"),
    ("interior", "white hallway interior"),
    ("interior", "white gallery interior"),
)
PHOTO_VIEW = re.compile(r"/photos/([^/]+)/([0-9]+)/?")
PHOTO_JPEG = re.compile(r"/[0-9]+/([0-9]+)_[0-9a-f]+_[bk][.]jpg", re.IGNORECASE)
CC = re.compile(r"/(licenses/(by|by-sa)/[24][.]0|publicdomain/(zero)/1[.]0)/?")
MAX_PAGES = 60
IMAGE_CAP = 2**21
TOTAL_IMAGE_CAP = 2**26
PRIMARY = Path("commons-sealed-pairs-extension-registry-20261204")
PROTOCOL = Path(__file__).with_name("flickr-sealed-source-protocol.md")


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def fetch(client, link, hosts, cap, accept):
    address = urlsplit(link)
    if address.scheme != "https" or address.hostname not in hosts:
        raise ValueError("Unexpected source host")
    request = Request(link, headers={
        "User-Agent": "YingSe course research / photo source audit",
        "Accept": accept,
        "Accept-Encoding": "identity",
    })
    with client.open(request, timeout=12) as response:
        resolved = urlsplit(response.geturl())
        if resolved.scheme != "https" or resolved.hostname not in hosts:
            raise ValueError("Unexpected response host")
        length = response.headers.get("Content-Length")
        if length and int(length) > cap:
            raise ValueError("Source exceeds byte budget")
        payload = response.read(cap + 1)
        if len(payload) > cap:
            raise ValueError("Source exceeds byte budget")
        if length and len(payload) != int(length):
            raise ValueError("Incomplete response")
    return payload


def failure(exc):
    if isinstance(exc, HTTPError):
        return {"kind": f"HTTP {exc.code}", "retry_after": exc.headers.get("Retry-After")}
    return {"kind": type(exc).__name__}


def catalogues(client, preflight, out):
    results = []
    requests = {}
    for index, (kind, query) in enumerate(QUERIES):
        path = out / f"index-{index}.json"
        existing = preflight / f"query-{index}.json"
        denied = preflight / f"query-{index}-failure.json"
        if index < 4:
            if not existing.is_file():
                requests[index] = read(denied) if denied.exists() else {"kind": "preflight unavailable"}
                continue
            payload = existing.read_bytes()
        else:
            params = urlencode({
                "q": query, "source": "flickr", "license": "by,by-sa,cc0",
                "category": "photograph", "extension": "jpg",
                "page_size": 20, "page": 1, "mature": "false",
            })
            try:
                payload = fetch(client, "https://api.openverse.org/v1/images/?" + params,
                                {"api.openverse.org"}, 500_000, "application/json")
            except (OSError, ValueError) as exc:
                requests[index] = failure(exc)
                if isinstance(exc, HTTPError) and exc.code == 429:
                    break
                continue
        path.write_bytes(payload)
        rows = read(path)["results"]
        requests[index] = {"count": len(rows), "sha256": checksum(path)}
        results.extend((kind, index, rank, row) for rank, row in enumerate(rows))
    return results, requests


def license_identity(url):
    link = urlsplit(url)
    match = CC.fullmatch(link.path) if link.hostname == "creativecommons.org" else None
    return (match.group(2) or match.group(3), "https://creativecommons.org/" + match.group(1) + "/") if match else None


def photographer(value):
    return "".join(char for char in value.casefold() if char.isalnum())


def choose(base, rows):
    old = old_reference(base)["sources"]
    registered = read(base / PRIMARY / "candidates.json")["source_selection"]
    established_authors = {photographer(row["author"]) for row in list(old.values()) + registered}
    choices = {"portrait": [], "interior": []}
    blocked = Counter()
    accounts = Counter()
    seen = set()
    for kind, index, rank, raw in rows:
        landing = urlsplit(raw["foreign_landing_url"])
        view = PHOTO_VIEW.fullmatch(landing.path)
        link = urlsplit(raw["url"])
        media = PHOTO_JPEG.fullmatch(link.path)
        identity = license_identity(raw.get("license_url") or "")
        size = (raw.get("width") or 0, raw.get("height") or 0)
        if not view or landing.hostname != "www.flickr.com" or not media or link.hostname != "live.staticflickr.com" or media[1] != view[2] or not identity:
            blocked["source_or_licence"] += 1
            continue
        if min(size) < 600 or max(size) > 2048 or raw.get("mature"):
            blocked["dimensions_or_content_flag"] += 1
            continue
        author = raw.get("creator") or ""
        account, photo_id = view[1].casefold(), view[2]
        if not author or photographer(author) in established_authors or accounts[account] >= 2 or photo_id in seen:
            blocked["author_or_duplicate"] += 1
            continue
        accounts[account] += 1
        seen.add(photo_id)
        choices[kind].append({
            "source_kind": kind, "query": index, "rank": rank, "account": account, "photo_id": photo_id,
            "page": raw["foreign_landing_url"], "url": raw["url"], "index_licence": identity[0],
            "creator": author, "width": size[0], "height": size[1],
        })
    ordered = [row for slots in zip_longest(choices["portrait"], choices["interior"]) for row in slots if row]
    return ordered[:MAX_PAGES], dict(blocked)


class PhotoMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.structured = False
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.structured = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.structured = False

    def handle_data(self, data):
        if self.structured:
            result = json.loads(data)
            nodes = result.get("@graph", [result])
            self.images.extend(node for node in nodes if node.get("@type") == "ImageObject")


def primary_licence(blob, row):
    parser = PhotoMetadata()
    parser.feed(blob.decode("utf-8"))
    matching = [image for image in parser.images if image.get("contentUrl") == row["url"]]
    if len(matching) != 1:
        return "missing_licence_for_exact_media", None
    image = matching[0]
    licence = license_identity(image.get("license", ""))
    if licence is None:
        return "no_matching_open_licence", None
    if licence[0] != row["index_licence"]:
        return "catalogue_primary_licence_disagree", None
    author = image.get("creator", {}).get("name") or image.get("author", {}).get("name")
    if not author:
        return "missing_primary_creator", None
    return "verified", {"licence": licence[1], "primary_creator": author}


def capture_pages(client, out, rows):
    pages = out / "primary"
    pages.mkdir()
    reviews = {}
    for row in rows:
        photo_id = row["photo_id"]
        try:
            blob = fetch(client, row["page"], {"www.flickr.com", "flickr.com"}, 2_000_000, "text/html")
        except (OSError, ValueError) as exc:
            reviews[photo_id] = failure(exc)
            if isinstance(exc, HTTPError) and exc.code == 429:
                break
            continue
        (pages / f"{photo_id}.html").write_bytes(blob)
        try:
            verdict, details = primary_licence(blob, row)
        except (UnicodeError, ValueError, AttributeError):
            verdict, details = "unreadable_structured_metadata", None
        reviews[photo_id] = {"kind": verdict, "sha256": sha256(blob).hexdigest(), **(details or {})}
    return reviews


def retrieve(client, out, rows, reviews):
    photos = out / "photos"
    photos.mkdir()
    obtained = {}
    authors = set()
    transferred = 0
    for row in rows:
        photo_id = row["photo_id"]
        review = reviews.get(photo_id, {})
        if review.get("kind") != "verified":
            continue
        name = photographer(review["primary_creator"])
        if row["account"] in authors or name in authors:
            continue
        cap = min(IMAGE_CAP, TOTAL_IMAGE_CAP - transferred)
        if cap < 1:
            break
        try:
            blob = fetch(client, row["url"], {"live.staticflickr.com"}, cap, "image/jpeg")
        except (OSError, ValueError) as exc:
            obtained[photo_id] = failure(exc)
            # Charge unverifiable bytes to the same conservative budget.
            transferred += cap
            if isinstance(exc, HTTPError) and exc.code == 429:
                break
            continue
        transferred += len(blob)
        (photos / f"{photo_id}.jpg").write_bytes(blob)
        obtained[photo_id] = {"bytes": len(blob), "sha1": sha1(blob).hexdigest(), "sha256": sha256(blob).hexdigest()}
        authors.update((row["account"], name))
    return obtained, transferred


def collect(base, preflight, out):
    proxy = os.environ.get("YINGSE_RESEARCH_PROXY")
    client = build_opener(ProxyHandler({"https": proxy}) if proxy else ProxyHandler())
    out.mkdir()
    catalogue, queries = catalogues(client, preflight, out)
    rows, rejected = choose(base, catalogue)
    save(out / "selection.json", {"rows": rows, "queries": queries, "raw_rows": len(catalogue), "rejected": rejected})
    reviews = capture_pages(client, out, rows)
    save(out / "primary-review.json", reviews)
    obtained, charged = retrieve(client, out, rows, reviews)
    save(out / "downloads.json", {"photos": obtained, "charged_bytes": charged,
                                  "selection_sha256": checksum(out / "selection.json")})
    print("Photographs listed, checked and downloaded", len(rows), len(reviews),
          sum("bytes" in row for row in obtained.values()), flush=True)


def audit(base, out, result, reverse):
    checklist = read(out / "selection.json")
    reviews = read(out / "primary-review.json")
    receipt = read(out / "downloads.json")
    if checksum(out / "selection.json") != receipt["selection_sha256"]:
        raise ValueError("Photo selection hash changed")
    past = old_reference(base)["portraits_and_interiors"]
    previous = read(base / PRIMARY / "audit-a" / "pair-candidates.json")
    reserved = {**past, **previous["new_original_index"]}
    development = local_consumed(load_entries())
    development.update({entry[0]: {"fingerprints": [entry[1]], "pixels_sha256": entry[2]}
                        for entry in cached_consumed().values()})
    inventory, candidates, dropped = {}, {}, {}
    for row in sorted(checklist["rows"], key=lambda r: r["photo_id"], reverse=reverse):
        photo = row["photo_id"]
        outcome = receipt["photos"].get(photo, {})
        if "bytes" not in outcome:
            continue
        if reviews[photo]["kind"] != "verified":
            raise ValueError("Unverified upstream licence")
        path = out / "photos" / f"{photo}.jpg"
        if checksum(path) != outcome["sha256"]:
            raise ValueError("Downloaded JPEG changed")
        matched = subprocess.run(["git", "grep", "-F", "-q", photo, "HEAD", "--",
                                  "docs", "experimental", "scripts", "reference_color_app", "tests"],
                                 check=False, capture_output=True).returncode
        if matched == 0:
            dropped[photo] = "development_exact_source"
            continue
        if matched != 1:
            raise RuntimeError("Development source check failed")
        try:
            image = observed(path, {**row, **outcome})
            if image["container"] != "JPEG" or image["frame_count"] != 1:
                raise ValueError("Unexpected image container")
        except (OSError, ValueError):
            dropped[photo] = "image_identity_or_decode"
            continue
        if any(fingerprint_alert(image, other) for other in development.values()):
            dropped[photo] = "development_fingerprint_alert"
        elif any(fingerprint_alert(image, other) for other in reserved.values()):
            dropped[photo] = "sealed_fingerprint_alert"
        else:
            inventory[photo] = image
            candidates[photo] = row["source_kind"]

    accepted = {}
    for key, shape in sorted(inventory.items()):
        if any(fingerprint_alert(shape, other) for other in accepted.values()):
            dropped[key] = "new_pool_fingerprint_alert"
        else:
            accepted[key] = shape
    ids = sorted(accepted)
    targets = []
    lanes = {kind: [photo for photo in ids if candidates[photo] == kind] for kind in ("portrait", "interior")}
    while len(targets) < len(ids) // 2:
        preferred = "interior" if len(targets) % 3 == 2 else "portrait"
        other = "portrait" if preferred == "interior" else "interior"
        targets.append((lanes[preferred] or lanes[other]).pop(0))
    refs = sorted(set(ids) - set(targets))
    pairs = [{"target": target, "reference": reference, "target_kind": candidates[target]}
             for target, reference in zip(targets, refs)]
    result.mkdir()
    save(result / "records.json", {"photos": accepted, "pairs": pairs, "dropped": dropped})
    save(result / "summary.json", {
        "sources_indexed": checklist["raw_rows"], "planned_primary_checks": len(checklist["rows"]),
        "primary_reviews": Counter(row["kind"] for row in reviews.values()),
        "downloaded": sum("bytes" in row for row in receipt["photos"].values()),
        "downloaded_bytes": sum(row.get("bytes", 0) for row in receipt["photos"].values()),
        "download_failures": Counter(row["kind"] for row in receipt["photos"].values() if "kind" in row),
        "accepted_sealed": len(accepted), "accepted_by_kind": Counter(candidates[key] for key in accepted),
        "development_fingerprints": len(development), "prior_sealed_images": len(reserved),
        "added_provisional_pairs": len(pairs), "added_target_kinds": Counter(row["target_kind"] for row in pairs),
        "qualified_pairs": 0, "model_runs": 0, "filtered": Counter(dropped.values()),
        "protocol_sha256": checksum(PROTOCOL), "catalogue_sha256": checksum(out / "selection.json"),
        "licences_sha256": checksum(out / "primary-review.json"), "downloads_sha256": checksum(out / "downloads.json"),
        "local_records_sha256": checksum(result / "records.json"),
    })
    print((result / "summary.json").read_text(encoding="utf-8"), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("collect", "audit"))
    parser.add_argument("base", type=Path)
    parser.add_argument("pool", type=Path)
    parser.add_argument("other", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.mode == "collect":
        collect(args.base, args.other, args.pool)
    else:
        audit(args.base, args.pool, args.other, args.reverse)
