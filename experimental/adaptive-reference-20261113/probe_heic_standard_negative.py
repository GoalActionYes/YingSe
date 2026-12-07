"""Test false transfer from an auxiliary image in a Standard iPhone HEIC."""
from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
import plistlib
import struct
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageCms

from probe_contentauth_tone_constrained_replay import LUMA, checker, encode, fit, render
from probe_known_base_removal import reveal
from probe_native_contrast_pivot import REGIONS, REGIONS_SHA, STRENGTH
from probe_ordinary_heic_style_intake import THUMB_SUFFIX, pixels16
from probe_rawmakase_warm_portraits import areas_for
from probe_reference_heic_style_items import boxes, entries, reference_links
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("heic-standard-negative-protocol.md")
HEIC_RECEIPT = "c0f3ccc1eb06d663dd84252e7833cdc7ede2315f2fdd452d95a9955501b2f8f0"
TARGET_RECEIPT = "d29c68c194fac3d06901557a9ec9b59531e55823bab3b2353f801efbd92358a9"
NAME = "IMG_0307"


def directory(payload, offset, endian):
    count, = struct.unpack_from(endian + "H", payload, offset)
    return dict((tag, (kind, length, value)) for tag, kind, length, value in
                (struct.unpack_from(endian + "HHII", payload, offset + 2 + 12 * i) for i in range(count)))


def apple_fields(file):
    meta = dict(boxes(dict(boxes(file))[b"meta"][4:]))
    primary = int.from_bytes(meta[b"pitm"][4:], "big")
    links = set(reference_links(meta[b"iref"]))
    exif_id, = (item for item, kind, _ in entries(meta[b"iinf"])
                if kind == b"Exif" and (b"cdsc", item, primary) in links)
    locations = meta[b"iloc"]
    if locations[:6] != bytes.fromhex("010000004400"):
        raise ValueError("Expected the pinned HEIC item location layout")
    cursor = 8
    for _ in range(struct.unpack_from(">H", locations, 6)[0]):
        item, method, reference, count = struct.unpack_from(">HHHH", locations, cursor)
        cursor += 8
        if item == exif_id:
            if method or reference or count != 1:
                raise ValueError("Expected one file-local Exif extent")
            start, size = struct.unpack_from(">II", locations, cursor)
            exif = file[start:start + size]
            break
        cursor += 8 * count
    else:
        raise ValueError("Missing primary Exif location")
    offset = 4 + int.from_bytes(exif[:4], "big")
    tiff = exif[offset:]
    if tiff[:4] != b"MM\0*":
        raise ValueError("Unexpected TIFF header on the frozen sample")
    root = directory(tiff, int.from_bytes(tiff[4:8], "big"), ">")
    details = directory(tiff, root[0x8769][2], ">")
    kind, size, offset = details[0x927C]
    note = tiff[offset:offset + size]
    if kind != 7 or not note.startswith(b"Apple iOS\0") or note[12:14] != b"MM":
        raise ValueError("Unexpected Apple MakerNote format")
    kind, size, offset = directory(note, 14, ">")[0x54]
    style = note[offset:offset + size]
    if kind != 7 or len(style) != size or not style.startswith(b"bplist00"):
        raise ValueError("Unexpected Apple style record")
    fields = plistlib.loads(style)
    return {key: fields[key] for key in ("1", "2", "3", "4")}


def srgb(image, source_profile):
    converted = ImageCms.profileToProfile(image, source_profile, ImageCms.createProfile("sRGB"), outputMode="RGB")
    return np.asarray(converted)


def reference_views(decoded, row):
    main, thumb = decoded / f"{NAME}.png", decoded / f"{NAME}{THUMB_SUFFIX}"
    if digest(main) != row["primary"]["sha256"] or digest(thumb) != row["available_style_data"]["linear_thumbnail"]["sha256"]:
        raise ValueError("Changed HEIC decoded frames")
    with Image.open(main) as image:
        profile = ImageCms.ImageCmsProfile(BytesIO(image.info["icc_profile"]))
        img = srgb(image.resize((192, 256), Image.Resampling.LANCZOS), profile)
    values = pixels16(thumb) / 65535
    assumptions = {}
    for name, color in (("encoded P3", values), ("linear P3", encode(values))):
        data = np.rint(255 * color).astype(np.uint8)
        tile = Image.fromarray(data).resize((192, 256), Image.Resampling.LANCZOS)
        assumptions[name] = srgb(tile, profile)
    return img, assumptions


def read_target(source, out, name, paths, bounds, curves):
    filename = f"{name}-off.png"
    image = checked_rgb(source / filename, paths[filename])
    masks = areas_for(image, bounds)
    measures, views = {}, {"unchanged": image}
    for label, curve in curves.items():
        graded, _ = render(image, curve)
        frame = finish_spatial(image, graded, STRENGTH)
        if label == "same image":
            np.testing.assert_array_equal(frame, image)
            continue
        path = out / f"{name}-{label.replace(' ', '-')}.png"
        checked_rgb(path, save(path, frame))
        change = frame.astype(np.int16) - image
        regions = {zone: {"rgb8_mae": float(np.abs(change[mask]).mean()),
                          "luma_median": float(np.median(change[mask] @ LUMA))}
                   for zone, mask in masks.items()}
        endpoints = reveal(image, frame)
        failed = sorted(zone for zone, reading in regions.items() if reading["rgb8_mae"] > 3)
        measures[label] = {"measured": regions, "above_3_rgb8": failed, "new_endpoints": endpoints,
                           "false_transfer": bool(failed) or endpoints > .01}
        views[label] = frame
    return measures, views


def run(native, decoded, targets, out, reverse):
    started = monotonic()
    cv2.setNumThreads(1)
    actual_receipts = (digest(decoded / "results.json"), digest(targets / "results.json"), digest(REGIONS))
    if actual_receipts != (HEIC_RECEIPT, TARGET_RECEIPT, REGIONS_SHA):
        raise ValueError("Frozen reference or target identity changed")
    heic = json.loads((decoded / "results.json").read_bytes())["files"][native.name]
    if heic["sha256"] != digest(native) or not heic["available_style_data"]["encoded_geometry"]["passes"]:
        raise ValueError("Expected the unchanged same-frame camera sample")
    style = apple_fields(native.read_bytes())
    if style != {"1": 0.0, "2": 0.0, "3": 1.0, "4": 1}:
        raise ValueError(f"Expected a Standard-style negative control, found {style}")
    main, thumbnails = reference_views(decoded, heic)
    bounds = json.loads(REGIONS.read_bytes())
    hashes = json.loads((targets / "results.json").read_bytes())["png_sha256"]
    learn = checker(main.shape)
    curves = {label: fit(picture, main, learn) for label, picture in {"same image": main, **thumbnails}.items()}
    out.mkdir()
    rows = {"reference": {"camera main": main, **thumbnails}}
    yield_results = {}
    for name in sorted(bounds, reverse=reverse):
        yield_results[name], rows[name] = read_target(targets, out, name, hashes, bounds[name], curves)
    panel(out / "comparison.png", dict(sorted(rows.items())), columns=3)
    result = {"protocol_sha256": digest(PROTOCOL), "style": style, "heic_sha256": heic["sha256"],
              "reference_receipt": HEIC_RECEIPT, "target_receipt": TARGET_RECEIPT, "targets": yield_results,
              "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 45:
        raise TimeoutError("Fixed HEIC negative control exceeded its budget")
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Standard index {style['4']}; {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("native", "decoded", "targets", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
