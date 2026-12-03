"""Audit frozen source text and pair coverage without opening the evaluation photos."""

import argparse
from collections import Counter
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from itertools import combinations
import json
from pathlib import Path
import re


COMMONS = Path("commons-sealed-pairs-extension-post-cooldown-20261204")
FLICKR = Path("flickr-sealed-source-20261204-a")
ORIGINALS = Path("commons-original-reserve-20261203/verified-a/receipt.json")
CLUES = {
    "portrait": r"\b(?:portrait|headshot|selfie|faces?|model)\b",
    "light_surface": r"\b(?:white|pale|off[- ]white|light.colou?red)\s+(?:walls?|curtains?|backdrop|interior|ceilings?|rooms?)\b",
    "empty_scene": r"\b(?:empty (?:hall|room|gallery|interior)|unoccupied|no (?:people|person))\b",
    "exposure": r"\b(?:low.key|high.key|darker|brighten\w*|darken\w*|exposure|underexpos\w*|overexpos\w*)\b",
    "warm_cool": r"\b(?:warm(?:er)?|cool(?:er)?|golden.hour|blue.hour|white.balance|colour.temperature|color.temperature)\b",
    "saturation": r"\b(?:saturat\w*|vibran\w*|muted|desaturat\w*|monochrom\w*|black.and.white)\b",
    "editing": r"\b(?:colou?r.grad\w*|colour.correct\w*|color.correct\w*|lightroom|preset|post.process\w*|retouch\w*)\b",
    "uniform_edit": r"\b(?:global (?:colou?r|contrast|tone)|entire (?:image|photo|frame)|whole (?:image|photo|frame))\b",
}


def digest(blob):
    return sha256(blob).hexdigest()


def read(path, expected):
    blob = path.read_bytes()
    if digest(blob) != expected:
        raise ValueError(f"Receipt or source snapshot changed: {path.name}")
    return json.loads(blob)


def text(value):
    if isinstance(value, list):
        return " ".join(map(text, value))
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]*>", " ", str(value or "")))).strip()


def author(value):
    return "".join(char for char in text(value).casefold() if char.isalnum())


class StructuredImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.structured = False
        self.images = []
        self.page_text = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "meta" and attributes.get("property") in {"og:title", "og:description"}:
            self.page_text[attributes["property"]] = attributes.get("content")
        if tag == "script":
            self.structured = attributes.get("type") == "application/ld+json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.structured = False

    def handle_data(self, data):
        if not self.structured:
            return
        document = json.loads(data)
        nodes = document if isinstance(document, list) else document.get("@graph", [document])
        self.images.extend(node for node in nodes if node.get("@type") == "ImageObject")


def flickr_text(base, row, receipt):
    if receipt["kind"] != "verified":
        raise ValueError("Missing verification for a sealed Flickr photograph")
    blob = (base / FLICKR / "primary" / f"{row['photo_id']}.html").read_bytes()
    if digest(blob) != receipt["sha256"]:
        raise ValueError("Flickr photograph page changed")
    parser = StructuredImages()
    parser.feed(blob.decode("utf-8"))
    matches = [image for image in parser.images if image.get("contentUrl") == row["url"]]
    if len(matches) != 1:
        raise ValueError("The captured Flickr page does not identify the accepted JPEG exactly once")
    return text([parser.page_text.get("og:title"), parser.page_text.get("og:description")])



def commons_descriptions(base, rows, groups):
    source = base / "sealed-pair-commons-descriptions-20261204"
    receipt = json.loads((source / "summary.json").read_bytes())
    snapshot = read(source / "snapshot.json", receipt["sha256"])
    pages = {str(page["pageid"]): page["imageinfo"][0] for page in snapshot["query"]["pages"]}
    expected_pages = {str(key) for group in groups for key in group}
    if set(pages) != expected_pages:
        raise ValueError("The metadata response does not cover the frozen sources exactly")
    descriptions = {}
    for key, image in pages.items():
        if image["sha1"] != rows[key]["sha1"]:
            raise ValueError("The file behind a Commons page has changed")
        metadata = image.get("extmetadata", {})
        value = text(metadata.get("ImageDescription", {}).get("value"))
        if value:
            descriptions[key] = value
    return descriptions, receipt


def scan(base, evidence_path, reverse):
    evidence_blob = evidence_path.read_bytes().replace(b"\r\n", b"\n")
    sources = json.loads(evidence_blob)
    commons = read(base / COMMONS / "audit-a/pair-candidates.json", sources["commons"]["pair_manifest"])
    selection = read(base / COMMONS / "candidates.json", commons["second_candidate_sha256"])
    old = read(base / ORIGINALS, commons["former_receipt"])
    flickr = read(base / FLICKR / "audit-a/records.json", sources["flickr"]["local_records_sha256"])
    flickr_rows = read(base / FLICKR / "selection.json", sources["flickr"]["catalogue_sha256"])["rows"]
    receipts = read(base / FLICKR / "primary-review.json", sources["flickr"]["licences_sha256"])

    common_rows = {**old["sources"], **{str(row["pageid"]): row for row in selection["source_selection"]}}
    descriptions, description_receipt = commons_descriptions(base, common_rows, commons["groups"])
    flickr_rows = {row["photo_id"]: row for row in flickr_rows}
    data = {}
    for group in sorted(commons["groups"], reverse=reverse):
        for key in sorted(map(str, group), reverse=reverse):
            row = common_rows[key]
            data["commons", key] = {
                "author": author(row["author"]),
                "text": text([row["title"], row["categories"], row.get("categories_in_snapshot"),
                              descriptions.get(key)]),
                "dated": row["date"][:10] if re.match(r"^\d{4}-\d{2}-\d{2}", row["date"]) else "",
                "description": key in descriptions,
                "entities": old["structured_values"].get(key, []),
                "group": min(group),
            }
    for key in sorted(flickr["photos"], reverse=reverse):
        row, receipt = flickr_rows[key], receipts[key]
        data["flickr", key] = {
            "author": author(receipt["primary_creator"]),
            "text": flickr_text(base, row, receipt),
            "entities": [],
            "account": row["account"],
            "group": key,
        }

    usage = {}
    details = {}
    for site, group in (("commons", commons["candidates"]), ("flickr", flickr["pairs"])):
        for index in sorted(range(len(group)), reverse=reverse):
            pair = group[index]
            case = f"{site}-{index + 1:02}"
            row = {"target_kind": pair["target_kind"]}
            for role in ("target", "reference"):
                key = site, str(pair[role])
                if key in usage:
                    raise ValueError("A frozen photo is reused between roles")
                usage[key] = case, role
                row[role] = {"source": key, "clues": sorted(
                    name for name, pattern in CLUES.items() if re.search(pattern, data[key]["text"], re.I))}
            details[case] = row

    links = []
    for left, right in combinations(sorted(data), 2):
        a, b = data[left], data[right]
        reasons = []
        if a["author"] and a["author"] == b["author"]:
            reasons.append("normalized_creator")
        if left[0] == right[0] and a["group"] == b["group"]:
            reasons.append("existing_source_group")
        if left[0] == right[0] == "flickr" and a["account"] == b["account"]:
            reasons.append("flickr_account")
        if set(a["entities"]) & set(b["entities"]):
            reasons.append("shared_structured_entity")
        if reasons:
            link = {"left": left, "right": right, "reasons": reasons}
            if a.get("dated") and b.get("dated"):
                link["date_relation"] = "same_reported_date" if a["dated"] == b["dated"] else "different_reported_dates"
            links.append(link)

    used_links = [link for link in links if link["left"] in usage and link["right"] in usage]
    affected = {usage[link[side]][0] for link in used_links for side in ("left", "right")}
    same_pair = {usage[link["left"]][0] for link in used_links
                 if usage[link["left"]][0] == usage[link["right"]][0]}
    for case, row in details.items():
        row["source_review"] = "same_pair_clue" if case in same_pair else (
            "between_cases_clue" if case in affected else "pending")
        row["qualification"] = "pending_independent_review"

    creator_groups = Counter(row["author"] for row in data.values() if row["author"])
    counts = {role: Counter(clue for pair in details.values() for clue in pair[role]["clues"])
              for role in ("reference", "target")}
    records = {"cases": details, "source_links": links}
    report = {
        "source_summary_sha256": digest(evidence_blob),
        "protocol_sha256": digest(Path(__file__).with_name("sealed-pair-metadata-protocol.md").read_bytes()),
        "driver_sha256": digest(Path(__file__).read_bytes()),
        "sealed_photos": len(data),
        "paired_photos": len(usage),
        "photos_without_creator_string": sum(not row["author"] for row in data.values()),
        "distinct_normalized_creators": len(creator_groups),
        "sources_with_nonempty_text": {site: sum(bool(item["text"]) for key, item in data.items() if key[0] == site)
                                       for site in ("commons", "flickr")},
        "draft_pairs": len(details),
        "target_kinds": Counter(row["target_kind"] for row in details.values()),
        "commons_photos_with_description": sum(bool(row.get("description")) for row in data.values()),
        "commons_description_receipt": description_receipt,
        "source_links_all_photos": len(links),
        "reported_date_relation_between_paired_photos": Counter(link.get("date_relation", "unresolved")
                                                               for link in used_links),
        "links_between_paired_photos": len(used_links),
        "link_types_between_paired_photos": Counter(reason for link in used_links for reason in link["reasons"]),
        "pairs_with_source_clues": len(affected),
        "pair_roles_with_source_clues": len(same_pair),
        "role_text_clues": counts,
        "references_with_editing_and_style_clues": sum(
            "editing" in row["reference"]["clues"] and bool(
                {"exposure", "warm_cool", "saturation", "uniform_edit"}.intersection(row["reference"]["clues"]))
            for row in details.values()),
        "qualified_pairs": 0,
        "predictions": 0,
        "sealed_image_reads": 0,
    }
    return report, records


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    report, fields = scan(args.base, args.evidence, args.reverse)
    args.output.mkdir(parents=True)
    records = encode(fields)
    (args.output / "records.json").write_bytes(records)
    report["private_records_sha256"] = digest(records)
    (args.output / "summary.json").write_bytes(encode(report))


if __name__ == "__main__":
    main()
