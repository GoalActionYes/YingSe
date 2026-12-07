"""Verify the items, stored parameters and pixel geometry of three real HEIC samples."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import plistlib
import re
import struct
import subprocess
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageCms

from probe_reference_heic_style_items import boxes, inspect, item_properties
from probe_portrait_published_edits import diagnose_alignment


PROTOCOL = Path(__file__).with_name("ordinary-heic-style-intake-protocol.md")
SOURCES = {
    "heic.heic": (1220525, "41a51496463e32ced86e366e2b9780b9538357967fd2631d2a6e33afe3670223", "iPhone 15"),
    "user.heic": (1289580, "ef55a0e603c2db1570998a924a3fb7e4dd889612dd2eaa675f54dac190169607", "iPhone 16e"),
    "IMG_0307.HEIC": (3946347, "845daac2606330ec418f02713f3fbd563a9ea9216b00af21265c11fc79411699",
                      "iPhone 16 Pro Max"),
}
THUMB_SUFFIX = "-tag_apple.com,2023_photo_aux_linearthumbnail.png"
DELTA_SUFFIX = "-tag_apple.com,2023_photo_aux_styledeltamap.png"


def parameters(file, meta, wanted):
    locations = meta[b"iloc"]
    if locations[:6] != bytes.fromhex("010000004400"):
        raise ValueError("Expected the frozen location table layout")
    cursor = 8
    for _ in range(struct.unpack_from(">H", locations, 6)[0]):
        item, method, reference, count = struct.unpack_from(">HHHH", locations, cursor)
        cursor += 8
        if item == wanted:
            if method or reference or count != 1:
                raise ValueError("Expected a single file-local style payload")
            start, length = struct.unpack_from(">II", locations, cursor)
            payload = file[start:start + length]
            if len(payload) != length or not payload.startswith(b"bplist00"):
                raise ValueError("Invalid style payload")
            record = plistlib.loads(payload)
            return {"schema": record["0"], "bytes": length, "sha256": sha256(payload).hexdigest(),
                    "binary_field_bytes": {key: len(value) for key, value in record.items() if isinstance(value, bytes)}}
        cursor += 8 * count
    raise ValueError("Missing location table entry for the style item")


def summary(path):
    with Image.open(path) as image:
        profile = image.info.get("icc_profile")
        return {"size": image.size, "mode": image.mode,
                "icc": ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(profile))).strip()
                if profile else None, "sha256": sha256(path.read_bytes()).hexdigest()}


def pixels16(path):
    file = np.frombuffer(path.read_bytes(), dtype=np.uint8)
    image = cv2.imdecode(file, cv2.IMREAD_UNCHANGED)
    if image is None or image.dtype != np.uint16 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError(f"Expected a three-channel high-precision image: {path.name}")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def inspect_frame(file, structure, main):
    ids = structure["style_item_ids"]
    meta = dict(boxes(dict(boxes(file))[b"meta"][4:]))
    params = parameters(file, meta, ids["metadata"][0])
    thumb = main.with_name(main.stem + THUMB_SUFFIX)
    delta = main.with_name(main.stem + DELTA_SUFFIX)
    thumb_summary = summary(thumb)
    color_properties = [kind.decode("ascii") for item, kind, _ in item_properties(meta[b"iprp"])
                        if item == ids["linear_thumbnail"][0] and kind == b"colr"]
    thumbnail16 = pixels16(thumb)
    delta16 = pixels16(delta)
    with Image.open(main) as source:
        sized = source.convert("RGB").resize(thumb_summary["size"], Image.Resampling.LANCZOS)
    # Compare encoded gradients only. The thumbnail has no verified RGB display encoding.
    thumb8 = np.rint(thumbnail16 / 257).astype(np.uint8)
    first, second = (cv2.resize(frame, (192, 256), interpolation=cv2.INTER_AREA)
                     for frame in (np.asarray(sized), thumb8))
    geometry = diagnose_alignment(first, second)
    geometry["passes"] = geometry["same_coordinates"] and max(map(abs, geometry["shift"])) <= 1
    return {"style_record": params, "linear_thumbnail": thumb_summary, "style_delta_map": summary(delta),
            "thumbnail_color_properties": color_properties, "encoded_geometry": geometry,
            "thumbnail_16bit_percentiles": np.percentile(thumbnail16, [5, 50, 95], axis=(0, 1)).tolist(),
            "delta_16bit_percentiles": np.percentile(delta16, [5, 50, 95], axis=(0, 1)).tolist(),
            "verified_native_standard_render": False}


def run(source, decoder, out, reverse):
    started = monotonic()
    out.mkdir()
    cv2.setNumThreads(1)
    results = {}
    for name in sorted(SOURCES, reverse=reverse):
        native = source / name
        file = native.read_bytes()
        expected_bytes, expected_hash, model = SOURCES[name]
        if len(file) != expected_bytes or sha256(file).hexdigest() != expected_hash:
            raise ValueError(f"Unexpected camera file identity: {name}")
        structure = inspect(file)
        main = out / (native.stem + ".png")
        subprocess.run([str(decoder), "--quiet", "--with-aux", "--with-exif", "--skip-exif-offset", "--no-colons",
                        "--codec-threads", "2", "--tile-threads", "2", "--png-compression-level", "2",
                        str(native), str(main)], check=True, capture_output=True, timeout=15)
        model_tokens = re.findall(rb"iPhone [0-9]{1,2}(?:e| Pro Max| Pro| Plus| mini)?\x00",
                                  main.with_suffix(".exif").read_bytes())
        if model.encode("ascii") + b"\0" not in model_tokens:
            raise ValueError(f"Expected Apple model identifier for {name}")
        results[name] = {"model": model, "bytes": expected_bytes, "sha256": expected_hash, "structure": structure,
                         "primary": summary(main), "admitted_as_edit_pair": False}
        if structure["style_bundle_present"]:
            results[name]["available_style_data"] = inspect_frame(file, structure, main)
    report = {"protocol_sha256": sha256(PROTOCOL.read_bytes()).hexdigest(), "files": results}
    elapsed = monotonic() - started
    if elapsed > 60:
        raise TimeoutError("HEIC intake exceeded its fixed budget")
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"{len(results)} files; {sum(row['structure']['style_bundle_present'] for row in results.values())} style bundle; "
          f"{elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "decoder", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
