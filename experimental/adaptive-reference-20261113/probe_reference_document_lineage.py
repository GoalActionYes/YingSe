"""Audit explicit XMP source links in frozen reference JPEG versions."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree as XML

from PIL import Image


PREFIX = b"http://ns.adobe.com/xap/1.0/\0"
EXTENSION = b"http://ns.adobe.com/xmp/extension/\0"
MM = "{http://ns.adobe.com/xap/1.0/mm/}"
REF = "{http://ns.adobe.com/xap/1.0/sType/ResourceRef#}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
NAMES = ("OriginalDocumentID", "DocumentID", "InstanceID")
LINKS = (("originalDocumentID", "OriginalDocumentID"),
         ("documentID", "DocumentID"), ("instanceID", "InstanceID"))


def values(node, key):
    data = [node.get(key, "")]
    data.extend(child.text or "" for child in node.findall(key))
    return {value.strip() for value in data if value.strip()}


def parse_jpeg(source):
    with Image.open(source) as photo:
        if photo.format != "JPEG":
            raise ValueError("Expected original JPEG")
        blocks = [body for label, body in photo.applist if label == "APP1"]
    standard = [body[len(PREFIX):] for body in blocks if body.startswith(PREFIX)]
    counts = {"standard": len(standard), "extended": sum(body.startswith(EXTENSION) for body in blocks),
              "unreadable": 0}
    ids = {name: set() for name in NAMES}
    parents = {name: set() for name, _ in LINKS}
    for packet in standard:
        try:
            root = XML.fromstring(packet.rstrip(b"\0"))
        except XML.ParseError:
            counts["unreadable"] += 1
            continue
        for rdf in root.iter(RDF + "RDF"):
            for description in rdf.findall(RDF + "Description"):
                for name in NAMES:
                    ids[name].update(values(description, MM + name))
                for derived in description.findall(MM + "DerivedFrom"):
                    for node in derived.iter():
                        for name in parents:
                            parents[name].update(values(node, REF + name))
    detail = {**counts, "ids": [name for name in ids if ids[name]],
              "parents": [name for name in parents if parents[name]]}
    return ids, parents, detail


def relationships(reference, earlier):
    current, parents, _ = reference
    base, _, _ = earlier
    reasons = []
    orig = current["OriginalDocumentID"]
    if orig & base["OriginalDocumentID"]:
        reasons.append("shared_original_id")
    if orig & base["DocumentID"]:
        reasons.append("original_id_points_to_document")
    reasons.extend("parent_" + name for name, own in LINKS if parents[name] & base[own])
    return reasons


def validate_reader():
    head = (
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:mm="http://ns.adobe.com/xap/1.0/mm/" '
        'xmlns:ref="http://ns.adobe.com/xap/1.0/sType/ResourceRef#">'
    )
    orig = '<rdf:Description mm:OriginalDocumentID="uuid:a" mm:DocumentID="uuid:source"/>'
    different = '<rdf:Description mm:OriginalDocumentID="uuid:unrelated"/>'
    derived = ('<rdf:Description mm:OriginalDocumentID="uuid:a"><mm:DerivedFrom '
               'ref:documentID="uuid:source"/></rdf:Description>')

    def encoded(body, quality):
        buffer = BytesIO()
        kwargs = {"xmp": f"{head}{body}</rdf:RDF>".encode()} if body is not None else {}
        Image.new("RGB", (16, 16), (89, 123, 128)).save(buffer, format="JPEG", quality=quality, **kwargs)
        buffer.seek(0)
        return parse_jpeg(buffer)

    source = encoded(orig, 96)
    expected = ["shared_original_id", "parent_documentID"]
    assert relationships(encoded(derived, 88), source) == expected
    assert relationships(encoded(different, 88), source) == []
    assert relationships(encoded(None, 88), source) == []
    assert relationships(encoded(orig, 55), source) == ["shared_original_id"]
    assert relationships(encoded('<rdf:Description mm:OriginalDocumentID="uuid:source"/>', 88), source) == [
        "original_id_points_to_document"]
    return {"derived": True, "different": True, "missing": True, "reencoded_matches": True,
            "source_document_id": True}


def run(root, manifest, out):
    entries = json.loads(manifest.read_bytes())
    images, earlier, later = {}, {}, {}
    if len(entries) != 10 or out.exists():
        raise ValueError("Expected ten frozen pairs and a new report path")
    for key, pair in entries.items():
        for role, group in (("earlier", earlier), ("later", later)):
            record = pair[role]
            path = root / record["file"]
            if sha256(path.read_bytes()).hexdigest() != record["sha256"]:
                raise ValueError(f"Frozen input changed: {key}/{role}")
            group[key] = parse_jpeg(path)
            images[f"{key}/{role}"] = {**record, **group[key][2]}
    matches, grouped = {}, {}
    incorrect, correct, unique = 0, 0, 0
    for key, query in later.items():
        row = matches[key] = {}
        for candidate, base in earlier.items():
            reasons = relationships(query, base)
            if reasons:
                row[candidate] = reasons
        group = entries[key]["family"]
        summary = grouped.setdefault(group, {"pairs": 0, "correct": 0, "unique": 0, "wrong": 0})
        summary["pairs"] += 1
        summary["correct"] += key in row
        only = list(row) == [key]
        summary["unique"] += only
        wrong = sum(key != selected for selected in row)
        summary["wrong"] += wrong
        incorrect += wrong
        correct += key in row
        unique += only
    result = {"controls": validate_reader(), "images": images, "matches": matches, "groups": grouped,
              "comparisons": len(earlier) * len(later), "correct": correct, "unique": unique,
              "incorrect": incorrect, "proceed": incorrect == 0 and all(row["unique"] for row in grouped.values())}
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.archive, args.manifest, args.output)
