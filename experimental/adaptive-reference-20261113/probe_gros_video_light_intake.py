"""Take bounded native XAVC clip samples from the public Gros video ZIP."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack_into, unpack_from
from zipfile import ZipFile, ZIP_DEFLATED
import zlib

import numpy as np
from PIL import Image, ImageDraw

import audit_gros_portrait_light
from audit_gros_portrait_light import MIB, PublicRange, write
from reference_color_app import media


DATASET = "xgg8xcscr5"
URL = f"https://data.mendeley.com/public-files/datasets/{DATASET}/files/73d4565e-a42c-4b73-975e-7d531292e07b/file_downloaded"
ARCHIVE_BYTES = 5382791293
ETAG = '"59ba35c59fc31d181cc2c14520bb38cd-1027"'
LABELS = ("warm", "cold", "low", "med", "high")
PREFIX_BYTES = 16 * MIB
SUFFIX_BYTES = 512 * 1024
TIMES = (.35, .55)


def archive_member(reader, member, saved_leading=None):
    if member.compress_type != ZIP_DEFLATED or member.flag_bits & 1:
        raise ValueError(f"Unsupported ZIP member: {member.filename}")
    if member.compress_size <= PREFIX_BYTES + SUFFIX_BYTES:
        raise ValueError(f"Member does not support disjoint ranges: {member.filename}")
    reader.seek(member.header_offset)
    header = reader.read(30)
    if header[:4] != b"PK\x03\x04":
        raise ValueError("Invalid local ZIP header")
    length, extra = unpack_from("<HH", header, 26)
    if reader.read(length).decode("ascii") != member.filename:
        raise ValueError("ZIP member name mismatch")
    reader.seek(extra, 1)
    start = reader.tell()
    leading = reader.read(PREFIX_BYTES) if saved_leading is None else saved_leading.read_bytes()
    if len(leading) != PREFIX_BYTES:
        raise ValueError("The preserved prefix has the wrong range length")
    reader.seek(start + member.compress_size - SUFFIX_BYTES)
    trailing = reader.read(SUFFIX_BYTES)
    return start, leading, trailing


def mp4_box(data, offset):
    size, kind = unpack_from(">I4s", data, offset)
    if size == 1:
        return kind, unpack_from(">Q", data, offset + 8)[0], 16
    if size < 8:
        raise ValueError("An explicit MP4 box size is required")
    return kind, size, 8


def metadata_length(prefix, length):
    offset = 0
    while offset + 16 <= len(prefix):
        kind, size, header = mp4_box(prefix, offset)
        if kind == b"mdat":
            remaining = length - offset - size
            if not 1024 <= remaining <= 32768 or header != 16:
                raise ValueError("Unexpected native XAVC sample layout")
            return offset, remaining
        offset += size
    raise ValueError("Video data box missing")


def movie_tail(suffix, length):
    """Recover trailing boxes ending precisely at compressed-member EOF.

    Deflate restarts are bit aligned. A valid block start can still refer to
    earlier bytes. Decode with different histories and require the complete
    trailing MP4 structure to be independent of those missing bytes.
    """
    data = np.frombuffer(suffix, dtype=np.uint8)
    following = np.zeros_like(data)
    following[:-1] = data[1:]
    histories = (bytes(32768), b"\xff" * 32768)

    def decode(compressed, history):
        inflater = zlib.decompressobj(-15, zdict=history)
        inflated = inflater.decompress(compressed, 512 * 1024)
        if inflater.eof and len(inflater.unused_data) <= 1:
            return inflated[-length:]
        return b""

    for shift in range(8):
        aligned = bytes((data >> shift) | (following << (8 - shift))) if shift else suffix
        view = memoryview(aligned)
        for start, first in enumerate(aligned[:-8]):
            if first & 6 not in (2, 4):
                continue
            try:
                result = decode(view[start:], histories[0])
            except zlib.error:
                continue
            if len(result) != length or result[4:8] != b"moov" or b"avcC" not in result:
                continue
            if decode(view[start:], histories[1]) != result:
                continue
            offset = 0
            while offset < length:
                _, size, _ = mp4_box(result, offset)
                offset += size
            if offset == length:
                return result, start * 8 + shift
    raise ValueError("Native trailing MP4 metadata could not be recovered from the allowed range")


def build_partial(path, leading, trailing, size):
    body = bytearray(zlib.decompressobj(-15).decompress(leading, 3 * PREFIX_BYTES))
    if len(body) >= 3 * PREFIX_BYTES:
        raise ValueError("Unexpected compression expansion")
    mdat, tail_size = metadata_length(body, size)
    ending, bit_start = movie_tail(trailing, tail_size)
    # Video sample offsets inside the available prefix do not move.
    # The original index still describes the entire recording.
    pack_into(">Q", body, mdat + 8, len(body) - mdat)
    path.write_bytes(body + ending)
    return {"source_prefix_bytes": len(body), "native_tail_bytes": tail_size,
            "deflate_restart_bit": bit_start, "moov_sha256": sha256(ending).hexdigest()}


def extract(directory, label):
    image_paths, receipts = {}, {}
    clip = directory / f"{label}-prefix.mp4"
    for index, time in enumerate(TIMES):
        rgb, meta = media.decode_frame(clip, time)
        if rgb.shape != (2160, 3840, 3) or abs(meta["actual_frame_pts_seconds"] - time) > .035:
            raise ValueError(f"Unexpected frame identity: {label} {time} {meta}")
        target = directory / f"{label}-{index}.png"
        pic = Image.fromarray(rgb).resize((960, 540), Image.Resampling.LANCZOS)
        pic.save(target)
        receipts[str(index)] = {
            "requested": time, "actual": meta["actual_frame_pts_seconds"],
            "png_sha256": sha256(target.read_bytes()).hexdigest(),
        }
        image_paths[index] = target
    return {"stream": meta["video_stream"], "frames": receipts}, image_paths


def sheet(pictures, out):
    labels = [label for label in LABELS if label in pictures]
    view = Image.new("RGB", (984, 303 * len(labels)), "#181b21")
    canvas = ImageDraw.Draw(view)
    for row, label in enumerate(labels):
        for i, path in pictures[label].items():
            x, y = 12 + 486 * i, 8 + 303 * row
            canvas.text((x, y), f"{label} | {TIMES[i]:.2f}s", fill="white", font_size=19)
            with Image.open(path) as image:
                view.paste(image.resize((480, 270), Image.Resampling.LANCZOS), (x, y+26))
    view.save(out / "native-samples.png")


def prepare(out, proxy, labels, reuse_leading=None):
    if not labels:
        raise ValueError("At least one light label is required")
    out.mkdir()
    audit_gros_portrait_light.SEGMENT = 4 * MIB
    archive_reader = PublicRange(90 * MIB, proxy, url=URL, archive_size=ARCHIVE_BYTES, archive_tag=ETAG)
    records, pictures = {}, {}
    with ZipFile(archive_reader) as archive:
        members = [{"name": entry.filename, "raw_bytes": entry.file_size,
                    "compressed_bytes": entry.compress_size, "compression": entry.compress_type,
                    "crc32": f"{entry.CRC:08x}"} for entry in archive.infolist() if not entry.is_dir()]
        write(out / "catalog.json", members)
        for label in labels:
            entry = archive.getinfo(f"4/{label}.MP4")
            preserved = None if reuse_leading is None else reuse_leading / f"{label}-leading.deflate"
            preserved = preserved if preserved is not None and preserved.is_file() else None
            if preserved is not None and (reuse_leading / "catalog.json").read_bytes() != (out / "catalog.json").read_bytes():
                raise ValueError("The preserved prefix comes from a different archive inventory")
            offset, prefix, suffix = archive_member(archive_reader, entry, preserved)
            # Keep the range payloads so the decoded frames can be checked
            # locally with no further network access.
            (out / f"{label}-leading.deflate").write_bytes(prefix)
            (out / f"{label}-trailing.deflate").write_bytes(suffix)
            target = out / f"{label}-prefix.mp4"
            metadata = build_partial(target, prefix, suffix, entry.file_size)
            frame_receipts, pictures[label] = extract(out, label)
            records[label] = {
                "member": entry.filename, "compressed_start": offset,
                "compressed_bytes": entry.compress_size, "raw_bytes": entry.file_size,
                "reused_download": preserved is not None,
                "leading_sha256": sha256(prefix).hexdigest(), "trailing_sha256": sha256(suffix).hexdigest(),
                **metadata, **frame_receipts,
            }
            write(out / "intake.json", {"dataset": DATASET, "archive_bytes": ARCHIVE_BYTES, "etag": ETAG,
                                        "transfer_bytes": archive_reader.transferred, "records": records})
            print(label, frame_receipts, flush=True)
    sheet(pictures, out)


def replay(source, out):
    import json

    out.mkdir()
    intake = json.loads((source/"intake.json").read_bytes())
    pictures = {}
    for label, expected in intake["records"].items():
        prefix = (source / f"{label}-leading.deflate").read_bytes()
        suffix = (source / f"{label}-trailing.deflate").read_bytes()
        if sha256(prefix).hexdigest() != expected["leading_sha256"] or sha256(suffix).hexdigest() != expected["trailing_sha256"]:
            raise ValueError(f"Reproducibility input changed: {label}")
        metadata = build_partial(out / f"{label}-prefix.mp4", prefix, suffix, expected["raw_bytes"])
        actual, pictures[label] = extract(out, label)
        changed = [key for key, value in {**metadata, **actual}.items() if expected.get(key) != value]
        if changed:
            raise ValueError(f"Rebuilt source differs from intake: {label}, {changed}")
    sheet(pictures, out)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    download = sub.add_parser("prepare")
    download.add_argument("out", type=Path)
    download.add_argument("--proxy")
    download.add_argument("--reuse-leading", type=Path)
    download.add_argument("--labels", nargs="+", choices=LABELS, default=LABELS)
    local = sub.add_parser("replay")
    local.add_argument("source", type=Path)
    local.add_argument("out", type=Path)
    args = vars(parser.parse_args())
    command = args.pop("command")
    (prepare if command == "prepare" else replay)(**args)
