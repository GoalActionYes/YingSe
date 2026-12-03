"""Check exact recorded Camera Raw transitions across PPR10K capture groups."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path, PurePosixPath
import re
from time import perf_counter
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from audit_ppr_metadata import ARCHIVES, ASSETS, NS


CRS = "{" + NS + "}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
IGNORE = {"RawFileName", "Copyright"}
WHITE_BALANCE = {"Temperature", "Tint", "WhiteBalance"}
PROCESS_CONTEXT = (
    "ProcessVersion", "CameraProfile", "CameraProfileDigest", "Look", "AlreadyApplied",
)
COLOR_FIELDS = {
    "Exposure", "Exposure2012", "Contrast", "Contrast2012", "Brightness",
    "Highlights", "Highlights2012", "Shadows", "Shadows2012", "Whites2012",
    "Blacks2012", "Saturation", "Vibrance", "ConvertToGrayscale",
    "ShadowTint", "BlueHue", "BlueSaturation", "GreenHue", "GreenSaturation",
    "RedHue", "RedSaturation", "Dehaze",
}
COLOR_PREFIXES = (
    "HueAdjustment", "SaturationAdjustment", "LuminanceAdjustment",
    "GrayMixer", "ToneCurve", "Parametric", "SplitToning", "ColorGrade",
)
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
SAMPLE = re.compile(r"[0-9]+_[0-9]+\.xmp")
LIMIT_SECONDS = 120


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def scalar(value):
    if NUMBER.fullmatch(value) is None:
        return value
    number = Decimal(value)
    if not number:
        return "0"
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def structure(node):
    return (
        node.tag,
        tuple(sorted((key, scalar(value)) for key, value in node.attrib.items())),
        (node.text or "").strip(),
        tuple((structure(child), (child.tail or "").strip()) for child in node),
    )


def read_settings(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected XML definition")
    xml = ET.fromstring(raw)
    settings = {}
    for description in xml.findall(f".//{RDF}RDF/{RDF}Description"):
        fields = [
            (key.removeprefix(CRS), ("attribute", scalar(value)))
            for key, value in description.attrib.items()
            if key.startswith(CRS)
        ]
        fields.extend(
            (node.tag.removeprefix(CRS), ("element", structure(node)))
            for node in description if node.tag.startswith(CRS)
        )
        for field, value in fields:
            if field in IGNORE:
                continue
            if field in settings:
                raise ValueError("Repeated top-level Camera Raw field: " + field)
            settings[field] = value
    if not settings:
        raise ValueError("Missing Camera Raw settings")
    return settings


def check_budget(start):
    if perf_counter() - start >= LIMIT_SECONDS:
        raise TimeoutError("PPR10K audit exceeded configured budget")


def read_archive(path, reverse, start):
    settings = {}
    with ZipFile(path) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > 150_000_000:
            raise ValueError("Unexpected archive volume")
        for entry in reversed(entries) if reverse else entries:
            name = PurePosixPath(entry.filename).name
            if entry.is_dir() or entry.filename.startswith("__MACOSX/") or name.startswith("._"):
                continue
            check_budget(start)
            if not SAMPLE.fullmatch(name) or not 0 < entry.file_size <= 2_000_000:
                raise ValueError("Unexpected XMP member")
            sample = name[:-4]
            if sample in settings:
                raise ValueError("Repeated sample identifier")
            # ZipFile.read verifies each consumed member against its stored CRC.
            settings[sample] = read_settings(archive.read(entry))
    return settings


def group(sample):
    return int(sample.split("_", 1)[0])


def is_color(field):
    return field in COLOR_FIELDS or field.startswith(COLOR_PREFIXES)


def summarize(buckets):
    multi_group = []
    for samples in buckets.values():
        groups = {group(sample) for sample in samples}
        if len(groups) > 1:
            multi_group.append((len(samples), groups))
    return {
        "unique_signatures": len(buckets),
        "sample_count": sum(map(len, buckets.values())),
        "cross_group_signatures": len(multi_group),
        "cross_group_samples": sum(count for count, _ in multi_group),
        "cross_group_distinct_groups": len(set().union(*(groups for _, groups in multi_group))),
        "max_groups_per_signature": max((len(groups) for _, groups in multi_group), default=0),
        "signatures_with_four_or_more_groups": sum(len(groups) >= 4 for _, groups in multi_group),
    }


def compare(source, target, reverse, start):
    if source.keys() != target.keys() or len(source) != 11161:
        raise ValueError("Unexpected pairing coverage")
    group_count = len({group(sample) for sample in source})
    if group_count != 1681:
        raise ValueError("Unexpected capture-group count")
    buckets = {
        name: defaultdict(list)
        for name in (
            "changed_field_names", "all_exact_changes_with_color",
            "global_color_with_same_context", "complete_same_before_after",
            "white_balance_only",
        )
    }
    counts = Counter()
    for sample in sorted(source, reverse=reverse):
        check_budget(start)
        before, after = source[sample], target[sample]
        names = tuple(
            field for field in sorted(before.keys() | after.keys())
            if before.get(field) != after.get(field)
        )
        if not names:
            counts["no_observed_change"] += 1
            continue
        buckets["changed_field_names"][names].append(sample)
        changes = tuple((field, before.get(field), after.get(field)) for field in names)
        if WHITE_BALANCE.issuperset(names):
            buckets["white_balance_only"][changes].append(sample)
            continue
        if not any(is_color(field) for field in names):
            counts["changed_without_identified_color"] += 1
            continue
        buckets["all_exact_changes_with_color"][changes].append(sample)
        if not all(is_color(field) or field in WHITE_BALANCE for field in names):
            counts["color_with_noncolor_changes"] += 1
            continue
        context = tuple((before.get(field), after.get(field)) for field in PROCESS_CONTEXT)
        buckets["global_color_with_same_context"][(context, changes)].append(sample)
        complete = tuple(sorted(before.items())), tuple(sorted(after.items()))
        buckets["complete_same_before_after"][complete].append(sample)
    shortlist = [
        sorted(samples)
        for samples in buckets["global_color_with_same_context"].values()
        if len({group(sample) for sample in samples}) >= 2
    ]
    return {
        "pairs": len(source),
        "published_groups": group_count,
        "pair_categories": dict(sorted(counts.items())),
        "tiers": {name: summarize(values) for name, values in buckets.items()},
    }, sorted(shortlist)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    start = perf_counter()
    hashes, settings = {}, {}
    for role, (name, expected_size, expected_hash) in ARCHIVES.items():
        path = ASSETS / name
        actual_hash = digest(path)
        if actual_hash != expected_hash or path.stat().st_size != expected_size:
            raise ValueError("Archive identity mismatch: " + role)
        hashes[role] = actual_hash
        settings[role] = read_archive(path, args.reverse, start)
    summary, shortlist = compare(settings["source"], settings["target_a"], args.reverse, start)
    check_budget(start)
    protocol = Path(__file__).with_name("ppr-cross-group-edit-protocol.md")
    result = {
        "archives_sha256": hashes,
        "driver_sha256": digest(Path(__file__)),
        "protocol_sha256": digest(protocol),
        **summary,
    }
    args.output.mkdir(parents=True)
    (args.output / "evidence.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (args.output / "local-shortlist.json").write_text(
        json.dumps(shortlist, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{summary['pairs']} pairs in {summary['published_groups']} groups; {perf_counter() - start:.2f}s")
    for name, tier in summary["tiers"].items():
        print(f"{name}: {tier['cross_group_signatures']} signatures across groups")


if __name__ == "__main__":
    main()
