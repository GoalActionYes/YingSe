"""Measure display-only differences in known JPEG reference gain-map controls."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image, ImageCms, JpegImagePlugin
import torch

from coverage_duplicates import pixel_digest
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH
from probe_warmth_development_workbench import research13
from reference_color_app.media import decode_image


APPLE = "{http://ns.apple.com/HDRGainMap/1.0/}"
ADOBE = "{http://ns.adobe.com/hdr-gain-map/1.0/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
XMP = b"http://ns.adobe.com/xap/1.0/\0"
P3_Y = (.2289745641, .6917385218, .0792869141)
SRGB_Y = (.2126, .7152, .0722)
# The v1 fixture has MakerNote tag 33 = 1.518931985 and tag 48 = 0, giving 3 stops.
OLD_APPLE_MAKERNOTE_HEADROOM = 8.0
LIBAVIF_BLOB_SHA = {
    "apple_gainmap_v1.jpg": "2f5da6ecb965814e1b311ce6026428025f5d6929",
    "apple_gainmap_v2.jpg": "f39bd94c21dc556d9a729c089acbfe2accc3886a",
    "apple_gainmap_v3.jpg": "06c51ef925b8b7577ed84b287bd51b06b231b215",
}
INPUTS = {
    "apple_gainmap_v1.jpg": "2e4310a0dd37a98678e057e25d936bbc4f936bb6fe17380c0ce99e58ecaa603b",
    "apple_gainmap_v2.jpg": "492a94bd0636bcf15b3f560c68142a7783936c1597e78b0d0461d8be7fddc078",
    "apple_gainmap_v3.jpg": "071203c2a0ba754852e480a1cb70a1d45ea7476a25a79fc38e4433ea1aabb871",
    "example-03-color.jpg": "396d1ca484458fd8312ca31913e1d28675dbd751407281a52c9d024233e852a8",
    "example-03-mono-ref-hdr-no-gm.jpg": "45394703cf9d232b5b69182c4acce318e01651cceffc2ef653e08f79fec8b47a",
    "example-03-mono-ref-hdr.jpg": "83c1ac95dce3cc07a85900be281f1394bd89238d9b192d2f0c0ca11cf0ca1522",
    "example-03-mono-ref-sdr.jpg": "94b9e026951999b757118bf9155ab64bf578ed1dee9e0e118d688b751eb27fc8",
    "example-03-sdr.jpg": "b1b40d5d440d6ef3b7157949454e7affb95d0b3b54288b00c4a7cd2e18b80d91",
    "example-04-color.jpg": "09781968eec53d4ae4fdc2053fe535041e360b63a53f3b3d1109c6a43e15ef39",
    "example-04-mono-ref-hdr-no-gm.jpg": "4c13697d1c3f37268f9312f82b7d542635554614df23231aefb484a29846dc71",
    "example-04-mono-ref-hdr.jpg": "a38605dfa0d6cd88404ff427f3c07e83ebcbe4f0ced36e0630a52f6bdf26e8c9",
    "example-04-mono-ref-sdr.jpg": "f59049972c59695064a267fdbbc1f01352308d7cf752f07907c1f3c6ed78f1d4",
    "example-04-sdr.jpg": "f1a0b2ebf4e2a65b214eaf114b30d497b88362bc330e6a7335d1eb18f67cc57c",
    "interior-window-hdr.jpg": "5ec54f21a64ebca57c274987329c7965c175264a98c21a9bad1beb9be8a36beb",
    "interior-window-sdr.jpg": "fcb58f21b04e6447f03d450912f071fdad61fb00b13cf866835544b828c79d72",
}
TARGET_SHA = "ca496027eef654c33915f0a09bb947d05e234c1e520dac307f238144f5bd485e"
HDR_HIGHLIGHT_INPUT = 254
MIN_HIGHLIGHT_PIXELS = 64
HIGHLIGHT_CONTRAST_RATIO = 1.10


def sha(data):
    return sha256(data).hexdigest()


def decode_parts(path):
    payload = path.read_bytes()
    if sha(payload) != INPUTS[path.name]:
        raise ValueError(f"Unexpected source file {path.name}")
    if path.name in LIBAVIF_BLOB_SHA:
        git_blob = f"blob {len(payload)}\0".encode() + payload
        if sha1(git_blob).hexdigest() != LIBAVIF_BLOB_SHA[path.name]:
            raise ValueError(f"Upstream Git blob does not match {path.name}")
    # Use the JPEG parser explicitly. Pillow can expose a gain-map JPEG as either JPEG or MPO.
    with JpegImagePlugin.JpegImageFile(BytesIO(payload)) as base:
        if base.mode != "RGB" or base.getexif().get(274, 1) != 1:
            raise ValueError(f"Unexpected primary JPEG layout {path.name}")
        icc = base.info.get("icc_profile")
        profile = ImageCms.getProfileDescription(ImageCms.getOpenProfile(BytesIO(icc))).strip() if icc else ""
        table = base._getmp()
        primary = np.asarray(base)
        if not table:
            return primary, profile, None, None, None
        records = table[0xB002]
        if len(records) != 2 or records[0]["DataOffset"] != 0:
            raise ValueError(f"Expected two JPEG images in {path.name}")
        pos = base.info["mpoffset"] + records[1]["DataOffset"]
        end = pos + records[1]["Size"]
        aux = payload[pos:end]
        if payload[pos-2:pos] != b"\xff\xd9" or end != len(payload) or aux[:2] != b"\xff\xd8" or aux[-2:] != b"\xff\xd9":
            raise ValueError(f"Invalid auxiliary boundaries in {path.name}")
    with Image.open(BytesIO(aux)) as image:
        packets = [value[len(XMP):] for tag, value in image.applist if tag == "APP1" and value.startswith(XMP)]
        if image.format != "JPEG" or image.mode not in {"RGB", "L"} or len(packets) != 1:
            raise ValueError(f"Unknown auxiliary JPEG in {path.name}")
        return primary, profile, np.asarray(image), ET.fromstring(packets[0]), {"start": pos, "bytes": len(aux), "mpf_declared_primary_bytes": records[0]["Size"]}


def property_text(xml, field):
    child = xml.find(f".//{field}")
    if child is not None:
        values = [entry.text for entry in child.iter(RDF + "li")]
        return values if values else [child.text]
    found = next((node.attrib[field] for node in xml.iter() if field in node.attrib), None)
    return [found] if found is not None else []


def numbers(xml, field):
    values = np.array([float(text) for text in property_text(xml, field)], dtype=np.float32)
    if len(values) not in (1, 3) or not np.isfinite(values).all():
        raise ValueError(f"Invalid gain-map field {field}")
    return values


def srgb_inverse(rgb):
    value = np.float32(1 / 255) * rgb
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def rec709_inverse(value):
    return np.where(value < .081, value / 4.5, ((value + .099) / 1.099) ** (1 / .45))


def gain_samples(gain, base):
    h, w = base.shape[:2]
    if gain.shape[:2] != base.shape[:2]:
        gain = np.asarray(Image.fromarray(gain).resize((w, h), Image.Resampling.BILINEAR))
    return gain.astype(np.float32).reshape(h, w, -1) / 255


def reconstruct(name, base, gain, xml):
    encoded = gain_samples(gain, base)
    linear = srgb_inverse(base)
    if name == "apple_gainmap_v3.jpg":
        # This version carries both legacy Apple and newer parameter sets. Retain structure only.
        return None, {"status": "two_metadata_sets",
                      "legacy_headroom": numbers(xml, APPLE + "HDRGainMapHeadroom").tolist(),
                      "adobe_gain_max": numbers(xml, ADOBE + "GainMapMax").tolist()}
    if name in LIBAVIF_BLOB_SHA:
        headroom_field = property_text(xml, APPLE + "HDRGainMapHeadroom")
        headroom = float(headroom_field[0]) if headroom_field else OLD_APPLE_MAKERNOTE_HEADROOM
        return linear * (1 + (headroom - 1) * rec709_inverse(encoded)), {
            "status": "Apple document curve", "headroom": headroom,
            "input": "auxiliary XMP" if headroom_field else "published fixture MakerNote",
        }
    if property_text(xml, ADOBE + "BaseRenditionIsHDR") != ["False"]:
        raise ValueError("Only SDR Adobe base images are included")
    min_gain = numbers(xml, ADOBE + "GainMapMin")
    max_gain = numbers(xml, ADOBE + "GainMapMax")
    gamma = numbers(xml, ADOBE + "Gamma")
    sdr_offset = numbers(xml, ADOBE + "OffsetSDR")
    hdr_offset = numbers(xml, ADOBE + "OffsetHDR")
    if np.any(gamma <= 0) or np.any(max_gain < min_gain):
        raise ValueError("Invalid display gain parameters")
    log_gain = min_gain + (max_gain - min_gain) * encoded ** (1 / gamma)
    return (linear + sdr_offset) * np.exp2(log_gain) - hdr_offset, {
        "status": "Adobe XMP compatibility curve", "gain_min": min_gain.tolist(), "gain_max": max_gain.tolist(),
        "gamma": gamma.tolist(), "sdr_offset": sdr_offset.tolist(), "hdr_offset": hdr_offset.tolist(),
    }


def clipped_report(base, linear, hdr_y):
    clipped = np.all(base >= HDR_HIGHLIGHT_INPUT, axis=-1)
    count = int(clipped.sum())
    if hdr_y is None or not count:
        return {"near_white_pixels": count, "range_supported": False}
    lo, hi = np.percentile(hdr_y[clipped], [5, 95]).tolist()
    base_lo, base_hi = np.percentile(linear[clipped], [5, 95]).tolist()
    ratio = hi / lo if lo > 0 else None
    return {
        "near_white_pixels": count, "SDR_luma_05_95": [base_lo, base_hi], "HDR_luma_05_95": [lo, hi],
        "hdr_luma_ratio": ratio,
        "range_supported": count >= MIN_HIGHLIGHT_PIXELS and ratio is not None and ratio >= HIGHLIGHT_CONTRAST_RATIO,
    }


def read_sample(path):
    rgb, profile, gain, xml, auxiliary = decode_parts(path)
    np.testing.assert_array_equal(decode_image(path), rgb)
    if profile not in ("", "Display P3", "sRGB IEC61966-2.1"):
        raise ValueError(f"Unexpected color profile {profile}")
    weights = np.array(P3_Y if profile == "Display P3" else SRGB_Y, dtype=np.float32)
    sdr_luma = srgb_inverse(rgb) @ weights
    hdr_y = None
    parameters = None
    if gain is not None:
        hdr, parameters = reconstruct(path.name, rgb, gain, xml)
        hdr_y = None if hdr is None else hdr @ weights
    detail = dict(
        primary_pixel_sha256=pixel_digest(rgb), profile=profile or "assumed sRGB",
        auxiliary_pixel_sha256=None if gain is None else sha(np.asarray(gain.shape, dtype="<i8").tobytes() + gain.tobytes()),
        pixels_shape=list(rgb.shape), decoded_aux_shape=None if gain is None else list(gain.shape),
        parameters=parameters, near_white=clipped_report(rgb, sdr_luma, hdr_y), auxiliary_jpeg=auxiliary,
    )
    return rgb, sdr_luma, hdr_y, detail


def diff_rgb(first, second):
    delta = second.astype(np.int16) - first
    diff = np.abs(delta)
    return dict(mae=float(diff.mean()), max_rgb8=int(diff.max()), exact_pixels=not bool(diff.any()),
                mean_delta_rgb8=delta.mean(axis=(0, 1)).tolist())


def compare_sources(source, reverse):
    evidence = {}
    comparisons = {}
    groups = {
        "apple": tuple(LIBAVIF_BLOB_SHA),
        "makehdr": ("interior-window-sdr.jpg", "interior-window-hdr.jpg"),
        **{f"adobe_{i}": tuple(f"example-{i}-{role}.jpg" for role in
                              ("sdr", "color", "mono-ref-sdr", "mono-ref-hdr", "mono-ref-hdr-no-gm"))
           for i in ("03", "04")},
    }
    for group, names in sorted(groups.items(), reverse=reverse):
        order = tuple(reversed(names)) if reverse else names
        frames = {name: read_sample(source / name) for name in order}
        evidence.update({name: frames[name][3] for name in names})
        first = frames[names[0]]
        relations = {}
        for name in names[1:]:
            other = frames[name]
            relations[name] = diff_rgb(first[0], other[0])
        if group == "apple":
            early, late = frames[names[0]], frames[names[1]]
            if (not relations[names[1]]["exact_pixels"] or not relations[names[2]]["exact_pixels"]
                    or len({frames[name][3]["auxiliary_pixel_sha256"] for name in names}) != 1):
                raise ValueError("Apple metadata-only control changed the primary or gain-map pixels")
            top_luma = early[1] >= np.percentile(early[1], 95)
            selected_ratio = late[2][top_luma] / early[2][top_luma]
            relations["same_primary_and_gain_top5_ratio"] = np.percentile(selected_ratio, [5, 50, 95]).tolist()
        if group.startswith("adobe"):
            _, original, mono_sdr, mono_hdr, altered_sdr = (frames[name] for name in names)
            relations["rgb_vs_mono_sdr_primary"] = diff_rgb(original[0], mono_sdr[0])
            relations["alternate_sdr_base_vs_plain_export"] = diff_rgb(mono_hdr[0], altered_sdr[0])
            bright = original[2] >= np.percentile(original[2], 95)
            relations["abs_luma_diff_top5_reference_hdr"] = {
                "mono_preserving_sdr": float(np.abs(mono_sdr[2] - original[2])[bright].mean()),
                "mono_preserving_hdr": float(np.abs(mono_hdr[2] - original[2])[bright].mean()),
            }
        comparisons[group] = relations
    return evidence, comparisons


def workbench(source, target, output, reverse):
    if sha(target.read_bytes()) != TARGET_SHA or STRENGTH != .8:
        raise ValueError("Unexpected target or strength")
    torch.set_num_threads(4)
    exports = {}
    root = output / "exports"
    root.mkdir()
    plain = read_sample(source / "apple_gainmap_v1.jpg")[0]
    tagged_path = output / "apple-primary-with-icc.png"
    untagged_path = output / "apple-primary-without-icc.png"
    with Image.open(source / "apple_gainmap_v1.jpg") as reference:
        original_profile = reference.info["icc_profile"]
    Image.fromarray(plain).save(tagged_path, icc_profile=original_profile)
    Image.fromarray(plain).save(untagged_path)
    names = ("apple_gainmap_v1.jpg", "apple_gainmap_v2.jpg", "apple_gainmap_v3.jpg")
    variants = [source / name for name in names] + [tagged_path, untagged_path]
    with serving(research13(root / "session")) as server:
        source_id = request(server, "/api/media", target.read_bytes(), "target.png")["id"]
        for path in variants[::-1] if reverse else variants:
            reference_id = request(server, "/api/media", path.read_bytes(), path.name)["id"]
            frame, checksum = actual_png(server, source_id, reference_id, root / f"{path.stem}.png")
            prepared, _ = server.store.decode(server.store.get_media(reference_id))
            exports[path.name] = dict(
                png_sha256=checksum, rgb_sha256=pixel_digest(frame), analyzed_reference_sha256=pixel_digest(prepared),
            )
        identity, identity_hash = actual_png(server, source_id, source_id, root / "identity.png")
    np.testing.assert_array_equal(identity, decode_image(target))
    preserved_hashes = {exports[name]["rgb_sha256"] for name in (*names, tagged_path.name)}
    if len(preserved_hashes) != 1:
        raise ValueError("HDR-only packaging unexpectedly changed the 13 output with the profile preserved")
    original_output = decode_image(root / "apple_gainmap_v1.png")
    untagged_output = decode_image(root / "apple-primary-without-icc.png")
    return dict(
        comparisons=exports, same_input_png_sha256=identity_hash, checkpoint=CHECKPOINT, strength=STRENGTH,
        original_profile_sha256=sha(original_profile), profile_removed_difference=diff_rgb(original_output, untagged_output),
    )


def run(source, target, output, reverse):
    output.mkdir()
    assets, comparisons = compare_sources(source, reverse)
    exports = workbench(source, target, output, reverse)
    report = dict(
        input_files=INPUTS, target_sha256=TARGET_SHA, near_white_min_rgb8=HDR_HIGHLIGHT_INPUT,
        near_white_min_pixels=MIN_HIGHLIGHT_PIXELS, ratio_gate=HIGHLIGHT_CONTRAST_RATIO,
        input_properties=assets, source_comparisons=comparisons, workbench=exports,
    )
    (output / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("source", "target", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
