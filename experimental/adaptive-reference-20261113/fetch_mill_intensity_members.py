"""Fetch bounded, integrity-checked MILL sample members from the author archive."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import struct
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

from PIL import Image

from fetch_lsmi_daylight_switch import ArchiveWindow, read_range


URL = "https://datasets.cvc.uab.cat/color/MILLs-DSLR.zip"
SIZE = 204_658_447
ETAG = '"c32d70f-64eca8cb34694"'
TAIL_BYTES = 128 * 1024
TAIL_SHA = "1412ab7084c69186cffed1ea651062b313512820cb89389d3434e7757f4e2337"
LOCAL_HEADER_ALLOWANCE = 1024
FILES = {
    "9": "MILLs-DSLR/test/input/Test14-9.png",
    "10": "MILLs-DSLR/test/input/Test14-10.png",
    "11": "MILLs-DSLR/test/gt/Test14.png",
}


def catalog(base):
    path = base / "index-tail.bin"
    if not path.exists():
        data = read_range(URL, SIZE, ETAG, SIZE - TAIL_BYTES, TAIL_BYTES)
        if sha256(data).hexdigest() != TAIL_SHA:
            raise ValueError("Unexpected MILL archive catalog")
        with path.open("xb") as handle:
            handle.write(data)
    data = path.read_bytes()
    if len(data) != TAIL_BYTES or sha256(data).hexdigest() != TAIL_SHA:
        raise ValueError("Changed cached MILL catalog")
    return data


def read_member(entry, range_length):
    block = read_range(URL, SIZE, ETAG, entry.header_offset, range_length)
    header = struct.unpack_from("<4s5H3I2H", block)
    name_size, extra_size = header[-2:]
    start = 30 + name_size + extra_size
    if header[0] != b"PK\x03\x04" or header[2] & 1 or entry.compress_type != header[3]:
        raise ValueError("Wrong member signature or compression")
    if (start > LOCAL_HEADER_ALLOWANCE
            or block[30:30 + name_size].decode("ascii") != entry.filename):
        raise ValueError("Wrong local member name")
    data = block[start:start + entry.compress_size]
    if entry.compress_type == ZIP_DEFLATED:
        return zlib.decompress(data, -15)
    if entry.compress_type == ZIP_STORED:
        return data
    raise ValueError("Unexpected source compression method")


def inspect(data):
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (600, 400) or data[24:26] != bytes((8, 2)):
            raise ValueError("Unexpected MILL image format")
        profile = image.info.get("icc_profile")
        result = dict(size=image.size, mode=image.mode, format=image.format,
                      embedded_profile=bool(profile),
                      exif_count=len(image.getexif()), metadata_keys=sorted(image.info),
                      gamma=image.info.get("gamma"),
                      icc_sha256=sha256(profile).hexdigest() if profile else None,
                      png_bit_depth=data[24], png_color_type=data[25])
    with Image.open(BytesIO(data)) as image:
        image.verify()
    return result


def freeze_member(base, level, entry):
    range_length = entry.compress_size + LOCAL_HEADER_ALLOWANCE
    if range_length > 512 * 1024:
        raise ValueError("MILL member exceeds the fixed budget")
    path = base / f"Test14-level-{level}.png"
    is_cached = path.exists()
    data = path.read_bytes() if is_cached else read_member(entry, range_length)
    if len(data) != entry.file_size or zlib.crc32(data) != entry.CRC:
        raise ValueError("Wrong member length or CRC")
    inspection = inspect(data)
    if not is_cached:
        with path.open("xb") as file:
            file.write(data)
    details = dict(scene="Test14", level=int(level), url=URL, archive_size=SIZE, etag=ETAG,
                   member=entry.filename, length=len(data), range_bytes=range_length,
                   crc32=f"{entry.CRC:08x}", sha256=sha256(data).hexdigest(),
                   header_offset=entry.header_offset, compressed_length=entry.compress_size,
                   inspection=inspection)
    path.with_suffix(".json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(details), flush=True)


def run(base, levels):
    base.mkdir(parents=True, exist_ok=True)
    tail = catalog(base)
    with ZipFile(ArchiveWindow(SIZE - len(tail), tail)) as archive:
        for level in dict.fromkeys(levels):
            freeze_member(base, level, archive.getinfo(FILES[level]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("levels", nargs="+", choices=FILES)
    run(**vars(parser.parse_args()))