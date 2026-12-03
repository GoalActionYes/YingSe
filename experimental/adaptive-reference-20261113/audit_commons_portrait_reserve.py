"""Freeze metadata-only portrait source candidates; no media is opened or fetched."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit


AFTER = date(2026, 4, 17)
BEFORE = date(2026, 12, 3)
DERIVED = re.compile(r"\b(?:cropp?ed|crop|retouched|derivative|colourised|colorized|"
                     r"black and white|black-and-white|ai-generated|ai generated|photomontage)\b", re.I)
LICENSE = re.compile(r"/(?:licenses/(?:by|by-sa)/[1-4]\.0|publicdomain/zero/1\.0)/?$")
SOURCE_PATHS = ("docs", "experimental", "reference_color_app", "scripts", "tests")


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    parser = PlainText()
    parser.feed(value)
    parser.close()
    return " ".join("".join(parser.parts).split())


def stable(value):
    return " ".join(value.replace("_", " ").casefold().split())


def group_title(title):
    title = re.sub(r"^file:", "", stable(title))
    title = re.sub(r"\.(?:jpg|jpeg)$", "", title)
    title = re.sub(r"[\W_]*\d[\d\W_]*$", "", title)
    return title.strip() or stable(title)


def summary(page):
    entry = page["imageinfo"][0]
    attrs = entry.get("extmetadata", {})
    text = {name: plain(value["value"]) for name, value in attrs.items()}
    record = {
        "pageid": page["pageid"], "title": page["title"], "sha1": entry["sha1"],
        "posted": entry["timestamp"], "bytes": entry["size"], "width": entry["width"],
        "height": entry["height"], "mime": entry["mime"], "page": entry["descriptionurl"],
        "original": entry["url"].split("?")[0], "author": text.get("Artist", ""),
        "credit": text.get("Credit", ""), "date": text.get("DateTimeOriginal", ""),
        "license": text.get("LicenseShortName", ""), "license_url": text.get("LicenseUrl", ""),
        "restrictions": text.get("Restrictions", ""), "categories": text.get("Categories", ""),
    }
    return record


def exclusions(row):
    reasons = []
    if row["mime"] != "image/jpeg" or min(row["width"], row["height"]) < 600 or row["bytes"] > 12 * 2**20:
        reasons.append("format_or_size")
    match = re.match(r"^\d{4}-\d\d-\d\d(?=$|[T\s])", row["date"])
    try:
        captured = date.fromisoformat(match[0]) if match else None
    except ValueError:
        captured = None
    if not captured or not AFTER <= captured <= BEFORE:
        reasons.append("capture_date")
    if ((not row["author"] or stable(row["author"]) in {"unknown", "unknown author"}) or not row["credit"]):
        reasons.append("author_or_source")
    license = urlsplit(row["license_url"])
    if not row["license"] or license.hostname != "creativecommons.org" or not LICENSE.fullmatch(license.path):
        reasons.append("explicit_cc_license")
    if DERIVED.search(row["title"].replace("_", " ")) or DERIVED.search(row["categories"].replace("_", " ")):
        reasons.append("declared_derivative_or_monochrome")
    return reasons


def read_snapshot(folder):
    pages = {}
    files = []
    for source in sorted(folder.glob("page-*.json")):
        raw = source.read_bytes()
        decoded = json.loads(raw)
        listed = decoded["query"]["pages"]
        files.append({"name": source.name, "sha256": sha256(raw).hexdigest(), "count": len(listed),
                      "bytes": len(raw), "continued": bool(decoded.get("continue", {}).get("gcmcontinue"))})
        for page in listed:
            row = summary(page)
            key = row["pageid"]
            if key in pages and pages[key] != row:
                raise ValueError(f"Conflicting category entries for page {key}")
            pages[key] = row
    if not pages or len(files) > 6 or sum(row["bytes"] for row in files) > 5 * 2**20:
        raise ValueError("Unexpected metadata snapshot size")
    return pages, files


def source_groups(accepted):
    roots = {key: key for key in accepted}
    known = {}

    def root(key):
        while key != roots[key]:
            key = roots[key]
        return key

    for key, row in sorted(accepted.items()):
        signals = (("author_month", stable(row["author"]), row["date"][:7]),
                   ("title", group_title(row["title"])), ("hash", row["sha1"]))
        for signal in signals:
            other = known.setdefault(signal, key)
            left, right = sorted([root(other), root(key)])
            roots[right] = left
    groups = defaultdict(list)
    for key in accepted:
        groups[root(key)].append(key)
    return [sorted(keys) for _, keys in sorted(groups.items())]


def development_matches(accepted, revision):
    if not accepted:
        return {}
    fields = {}
    for key, row in accepted.items():
        parts = [row["sha1"], unquote(urlsplit(row["original"]).path).split("/")[-1],
                 unquote(urlsplit(row["page"]).path).split("/")[-1], row["title"]]
        fields[key] = {part.casefold() for part in parts if part and "\n" not in part}
    data = ("\n".join(sorted(set.union(*fields.values()))) + "\n").encode()
    searched = subprocess.run(["git", "grep", "-I", "-l", "-z", "-i", "-F", "-f", "-", revision,
                               "--", *SOURCE_PATHS], input=data, capture_output=True, check=False)
    if searched.returncode not in {0, 1}:
        raise RuntimeError(searched.stderr.decode(errors="replace"))
    hits = defaultdict(list)
    for ref in searched.stdout.decode().split("\0"):
        if not ref:
            continue
        text = subprocess.check_output(["git", "show", ref]).decode(errors="replace").casefold()
        for key, identities in fields.items():
            if any(identity in text for identity in identities):
                hits[key].append(ref.partition(":")[2])
    return dict(hits)


def run(snapshot, revision, out):
    rows, files = read_snapshot(snapshot)
    out.mkdir()
    accepted, counts = {}, Counter()
    for key, row in rows.items():
        rejected = exclusions(row)
        if rejected:
            counts.update(rejected)
        else:
            accepted[key] = row
    groups = source_groups(accepted)
    hits = development_matches(accepted, revision)
    available = [keys for keys in groups if not set(keys) & hits.keys()]
    sealed = []
    for keys in available:
        preferred = min(keys, key=lambda key: (accepted[key]["posted"], key))
        members = [accepted[key] for key in keys]
        sealed.append({"representative": preferred, "members": members})
    register = out / "source-candidates.json"
    write_json(register, sealed)
    chosen = [accepted[group["representative"]] for group in sealed]
    result = {
        "source_snapshot": files, "development_revision": revision, "unique_files": len(rows),
        "filter_counts_overlapping": dict(counts), "passed_metadata": len(accepted),
        "provisional_groups": len(groups), "excluded_development_groups": len(groups) - len(available),
        "development_matches": len(hits), "remaining_groups": len(available),
        "remaining_representative_bytes": sum(record["bytes"] for record in chosen),
        "candidate_list_sha256": sha256(register.read_bytes()).hexdigest(), "media_downloaded": 0,
        "source_groups_provisional": True,
    }
    write_json(out / "results.json", result)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("development_revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.snapshot, args.development_revision, args.output)
