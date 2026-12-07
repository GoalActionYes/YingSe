"""Inspect linked style and stereo items in a published camera HEIC."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
from time import monotonic

import numpy as np
from PIL import Image, ImageCms

from audit_pst50_video_family_metadata import box_header
from probe_portrait_published_edits import diagnose_alignment


SOURCE_SHA = "e0edd0e3e46d33a6ae16e2de02230b4dbd02e6404e8cade4573c311e70d1a866"
EXPECTED = {
    "metadata": b"tag:apple.com,2023:photo:metadata:styles",
    "linear_thumbnail": b"tag:apple.com,2023:photo:aux:linearthumbnail",
    "style_delta": b"tag:apple.com,2023:photo:aux:styledeltamap",
}
PROTOCOL = Path(__file__).with_name("reference-heic-style-intake-protocol.md")


def boxes(data):
    offset = 0
    while offset < len(data):
        length, kind, header = box_header(data, offset, len(data))
        yield kind, data[offset + header:offset + length]
        offset += length


def entries(data):
    prefix = 6 if data[0] == 0 else 8
    for kind, payload in boxes(data[prefix:]):
        if kind != b"infe" or payload[0] not in (2, 3):
            raise ValueError("Unexpected HEIC item type or version")
        width = 2 if payload[0] == 2 else 4
        item = int.from_bytes(payload[4:4 + width], "big")
        start = 4 + width + 2
        yield item, payload[start:start + 4], payload[start + 4:].split(b"\0")


def item_properties(data):
    parts = dict(boxes(data))
    properties = [None, *boxes(parts[b"ipco"])]
    encoded = parts[b"ipma"]
    version, flag, number = struct.unpack_from(">B3sI", encoded)
    width = 2 if version == 0 else 4
    index_width = 2 if flag[-1] & 1 else 1
    offset = 8
    for _ in range(number):
        item = int.from_bytes(encoded[offset:offset + width], "big")
        count = encoded[offset + width]
        offset += width + 1
        for _ in range(count):
            index = int.from_bytes(encoded[offset:offset + index_width], "big") & (0x7f if index_width == 1 else 0x7fff)
            offset += index_width
            if index:
                kind, payload = properties[index]
                yield item, kind, payload
    if offset != len(encoded):
        raise ValueError("Unexpected property allocation size")


def reference_links(data):
    width = 2 if data[0] == 0 else 4
    for kind, payload in boxes(data[4:]):
        sender = int.from_bytes(payload[:width], "big")
        count = int.from_bytes(payload[width:width + 2], "big")
        links = payload[width + 2:]
        if len(links) != count * width:
            raise ValueError("Unexpected HEIC reference count")
        for offset in range(0, len(links), width):
            yield kind, sender, int.from_bytes(links[offset:offset + width], "big")


def inspect(data):
    metadata = dict(boxes(dict(boxes(data))[b"meta"][4:]))
    primary = int.from_bytes(metadata[b"pitm"][4:], "big")
    properties = list(item_properties(metadata[b"iprp"]))
    refs = set(reference_links(metadata[b"iref"]))
    items = list(entries(metadata[b"iinf"]))
    style = {
        "metadata": sorted(i for i, kind, fields in items
                           if kind == b"uri " and len(fields) > 1 and fields[1] == EXPECTED["metadata"]
                           and (b"cdsc", i, primary) in refs),
    }
    aux = {item: raw[4:].split(b"\0", 1)[0] for item, kind, raw in properties
           if kind == b"auxC" and (b"auxl", item, primary) in refs}
    for role in ("linear_thumbnail", "style_delta"):
        style[role] = sorted(item for item, label in aux.items() if label == EXPECTED[role])
    groups = []
    for kind, raw in boxes(metadata.get(b"grpl", b"")):
        if kind == b"ster":
            group_id, count = struct.unpack_from(">II", raw, 4)
            ids = struct.unpack_from(f">{count}I", raw, 12)
            groups.append({"group_id": group_id, "image_ids": list(ids)})
    linked_dimensions = {"primary": [], "stereo": {}, "auxiliary": {}}
    for item, kind, raw in properties:
        if kind != b"ispe":
            continue
        dimensions = list(struct.unpack_from(">II", raw, 4))
        if item == primary:
            linked_dimensions["primary"] = dimensions
        if any(item in group["image_ids"] for group in groups):
            linked_dimensions["stereo"][str(item)] = dimensions
        if item in aux:
            linked_dimensions["auxiliary"][str(item)] = dimensions
    return {"primary_id": primary, "container_items": len(items),
            "style_item_ids": style, "dimensions": linked_dimensions,
            "auxiliary_types": {str(k): v.decode("ascii") for k, v in aux.items()}, "stereo_groups": groups,
            "style_bundle_present": all(style.values())}


def summarize_decoding(decoder, source, out):
    subprocess.run([str(decoder), "--quiet", "--with-aux", "--no-colons", "--codec-threads", "2",
                    "--tile-threads", "2", str(source), str(out / "capture.png")],
                   check=True, capture_output=True, timeout=60)
    frames = {}
    for path in sorted(out.glob("capture*.png")):
        with Image.open(path) as image:
            profile = image.info.get("icc_profile")
            frames[path.name] = {"size": list(image.size), "mode": image.mode,
                                 "icc_sha256": sha256(profile).hexdigest() if profile else None,
                                 "sha256": sha256(path.read_bytes()).hexdigest()}
    eyes = []
    for number in (2, 3):
        with Image.open(out / f"capture-{number}.png") as image:
            image.thumbnail((256, 256), Image.Resampling.LANCZOS)
            profile = ImageCms.ImageCmsProfile(BytesIO(image.info["icc_profile"]))
            eyes.append(np.asarray(ImageCms.profileToProfile(image, profile, ImageCms.createProfile("sRGB"),
                                                              outputMode="RGB")))
    alignment = diagnose_alignment(*eyes)
    alignment["rgb8_mae"] = float(np.abs(eyes[0].astype(np.int16) - eyes[1]).mean())
    return frames, alignment


def run(source, decoder, out):
    started = monotonic()
    data = source.read_bytes()
    if sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError("Expected the original public camera sample")
    structure = inspect(data)
    out.mkdir()
    frames, alignment = summarize_decoding(decoder, source, out)
    if monotonic() - started > 120:
        raise TimeoutError("Fixed HEIC intake exceeded its budget")
    result = {"source_sha256": SOURCE_SHA, "protocol_sha256": sha256(PROTOCOL.read_bytes()).hexdigest(),
              "structure": structure, "decoded_images": frames, "stereo_alignment": alignment,
              "admitted_as_edit_pair": False}
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(structure["style_item_ids"], alignment, f"{monotonic() - started:.2f} seconds", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for argument in ("source", "decoder", "out"):
        cli.add_argument(argument, type=Path)
    run(**vars(cli.parse_args()))
