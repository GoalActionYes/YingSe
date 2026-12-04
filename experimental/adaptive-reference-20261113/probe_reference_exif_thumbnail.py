
"""Check whether a normal JPEG thumbnail still depicts the unedited source."""
from argparse import ArgumentParser
from functools import lru_cache
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path
import struct

import numpy as np
from PIL import ExifTags, Image, ImageOps

from probe_commons_authored_portrait_replay import admit
from probe_reference_signed_parent import comparison, decode, digest, read_frozen
from probe_lumiere_portrait_stocks import text_digest


ROOT = Path(__file__).resolve().parent
PROTOCOL = ROOT / "reference-exif-thumbnail-protocol.md"
MAIN_SHA = "833a0aa036e73d5979e53005ac7f273fc8520fd8bf1475a55b93a3300f232541"
SOCIAL_SHA = "3d2fb93109f5698dd689bf5e8a57d4797b91707f624e8f8f0853cb5120a9eb55"
EXIF = b"Exif\0\0"
START, END = b"\xff\xd8", b"\xff\xd9"


def extract(payload):
    with Image.open(BytesIO(payload)) as photo:
        if photo.format != "JPEG":
            raise ValueError("Expected JPEG")
        blocks = [raw for kind, raw in photo.applist if kind == "APP1" and raw.startswith(EXIF)]
        if not blocks:
            return {"status": "no_exif"}, None
        if len(blocks) != 1:
            return {"status": "ambiguous_exif"}, None
        tags = photo.getexif()
        sub = tags.get_ifd(ExifTags.IFD.IFD1)
        offset, size = sub.get(513), sub.get(514)
        orientation = sub.get(274, tags.get(274, 1))
    if offset is None and size is None:
        return {"status": "no_thumbnail"}, None
    if (type(offset) is not int or type(size) is not int or offset < 8 or size < 4
            or offset + size > len(blocks[0]) - len(EXIF) or orientation not in range(1, 9)):
        return {"status": "invalid_bounds_or_orientation"}, None
    raw = blocks[0][len(EXIF) + offset:len(EXIF) + offset + size]
    if not raw.startswith(START) or not raw.endswith(END):
        return {"status": "bad_preview_markers"}, None
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format != "JPEG" or not all(8 <= axis <= 2048 for axis in image.size):
                return {"status": "unsupported_preview_dimensions"}, None
            image.getexif()[274] = orientation
            oriented = ImageOps.exif_transpose(image).convert("RGB")
            profile = image.info.get("icc_profile")
            with BytesIO() as output:
                oriented.save(output, format="PNG", icc_profile=profile)
                png = output.getvalue()
            row = {"status": "preview", "preview_bytes": size, "sha256": digest(raw), "size": list(oriented.size),
                   "color_basis": "own_icc" if profile else "diagnostic_srgb_assumption"}
        return row, png
    except (OSError, ValueError, Image.DecompressionBombError):
        return {"status": "preview_decode_failure"}, None


def matched_pair(earlier, later, jpeg_info):
    info, preview = jpeg_info
    if preview is None:
        return {"preview": info, "conclusion": "no_usable_preview"}, None
    row, (thumbnail, before, after) = comparison(earlier, later, preview)
    lead = row["rgb8_mae_to_current"] - row["rgb8_mae_to_earlier"]
    size_ok = min(row["size"]) >= 128 and row["aspect_ratio_discrepancy"] <= .01
    relation = "undetermined"
    alignment = None
    frames = None
    if size_ok and lead <= -1 and row["rgb8_mae_to_current"] <= 3:
        alignment, ok = admit(thumbnail, after)
        if ok:
            relation = "looks_current"
    elif row["matched"]:
        alignment, ok = admit(thumbnail, before)
        if ok:
            relation = "looks_earlier"
            frames = thumbnail, before, after
    return {"preview": info, "conclusion": relation, "difference": row, "geometry": alignment}, frames


def image_pair(base):
    source = json.loads(read_frozen(ROOT / "reference-document-lineage-inputs.json", MAIN_SHA))
    assets = {}
    runs, controls, independent = {}, {}, {}
    for label, row in source.items():
        for state in ("earlier", "later"):
            item = row[state]
            assets[f"{label}-{state}"] = read_frozen(base / item["file"], item["sha256"])
        runs[label] = (f"{label}-earlier", f"{label}-later")
        controls[label] = f"{label}-earlier"
        independent[label] = row["family"]

    social = json.loads(read_frozen(ROOT / "social-reference-preset-inputs.json", SOCIAL_SHA))
    for item in social["files"]:
        platform, filename = item["platform"], item["name"]
        raw = (base / "social-reference-preset-source" / platform / filename).read_bytes()
        git_blob = sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()
        if len(raw) != item["bytes"] or git_blob != item["blob"]:
            raise ValueError(f"Frozen platform image changed: {platform}/{filename}")
        label = platform + "-" + Path(filename).stem
        assets[label] = raw
        if filename == "original.jpg":
            controls[platform] = label
        else:
            runs[label] = (platform + "-original", label)
            independent[label] = "wifs-one-scene"
    return assets, runs, controls, independent


def encoded(image, thumbnail=None, invalid=False):
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=97, subsampling=0)
    jpeg = buffer.getvalue()
    if thumbnail is None:
        return jpeg
    offset = 56
    if invalid:
        offset = 1 << 20
    exif = (EXIF + b"II" + struct.pack("<HI", 42, 8) + struct.pack("<HIH", 0, 14, 3)
            + struct.pack("<HHII", 259, 3, 1, 6) + struct.pack("<HHII", 513, 4, 1, offset)
            + struct.pack("<HHII", 514, 4, 1, len(thumbnail)) + struct.pack("<I", 0) + thumbnail)
    return START + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpeg[2:]


def validate():
    y, x = np.indices((192, 224))
    base = np.stack((65 + x % 80, 70 + (y % 80), 130 - (x + y) % 65), axis=2).astype(np.uint8)
    first, second = Image.fromarray(base), Image.fromarray(np.clip(base + 18, 0, 255).astype(np.uint8))
    earlier, later = encoded(first), encoded(second)
    old = encoded(second, earlier)
    new = encoded(second, later)
    frozen_same = encoded(first, earlier)
    broken = encoded(second, earlier, invalid=True)
    controls = {"photo_carries_older_thumbnail": matched_pair(earlier, old, extract(old))[0]["conclusion"],
                "photo_carries_current_thumbnail": matched_pair(earlier, new, extract(new))[0]["conclusion"],
                "unmodified_photo": matched_pair(frozen_same, frozen_same, extract(frozen_same))[0]["conclusion"],
                "preview_outside_app1": extract(broken)[0]["status"], "missing_preview": extract(earlier)[0]["status"]}
    expected = ["looks_earlier", "looks_current", "undetermined", "invalid_bounds_or_orientation", "no_exif"]
    if list(controls.values()) != expected:
        raise ValueError(f"Synthetic EXIF controls failed: {controls}")
    return controls


def audit(base, out, reverse):
    assets, cases, negative, groups = image_pair(base)
    preview = {k: extract(v) for k, v in assets.items()}
    rows, reference_frames, controls = {}, {}, {}
    for key in sorted(cases, reverse=reverse):
        earlier, later = cases[key]
        rows[key], found = matched_pair(assets[earlier], assets[later], preview[later])
        if found is not None:
            reference_frames[key] = found
    for key in sorted(negative, reverse=reverse):
        path = negative[key]
        controls[key] = matched_pair(assets[path], assets[path], preview[path])[0]
    if any(row["conclusion"] == "looks_earlier" for row in controls.values()):
        raise ValueError("Unchanged image yielded an earlier-thumbnail trigger")

    @lru_cache(maxsize=32)
    def resized(name, size):
        return decode(assets[name], size)

    cross, wrong = 0, []
    for key, (earlier, later) in sorted(cases.items()):
        info, data = preview[later]
        # All platform copies depict one original scene.
        earlier_pool = {name for label, name in negative.items()
                        if label != key and (groups[key] != "wifs-one-scene" or label not in {"PRE", "FB", "TL", "TW"})}
        for name in sorted(earlier_pool - {earlier}):
            cross += 1
            if data is None or min(info["size"]) < 128:
                continue
            size = tuple(info["size"])
            thumbnail = decode(data)
            original = resized(name, size)
            # Size is the dispatch condition, but the existing pair comparison
            # performs the aspect, color-distance and shape qualification.
            if float(np.abs(thumbnail.astype(np.int16) - original).mean()) > 3:
                continue
            result, _ = matched_pair(assets[name], assets[later], preview[later])
            if result["conclusion"] == "looks_earlier":
                wrong.append([key, name])
    family_labels = sorted({groups[key] for key in reference_frames})
    admitted = sorted(reference_frames)
    result = {"protocol_sha256": text_digest(PROTOCOL), "manifest_sha256": [MAIN_SHA, SOCIAL_SHA],
              "controls": validate(), "assets": {k: {"sha256": digest(v), **preview[k][0]} for k, v in assets.items()},
              "edited_cases": rows, "unchanged_controls": controls,
              "cross_content_checks": cross, "cross_content_false_earlier": wrong,
              "admitted_sources": family_labels, "admitted_cases": admitted,
              "ready_for_technical_replay": len(family_labels) >= 2 and not wrong}
    out.write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    audit(args.base, args.report, args.reverse)


if __name__ == "__main__":
    main()
