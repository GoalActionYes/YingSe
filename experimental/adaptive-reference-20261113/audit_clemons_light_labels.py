"""Match the published lighting examples to bounded JPEG previews in the public archive."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from struct import unpack_from
from subprocess import CalledProcessError
import zipfile
import zlib

import numpy as np
from PIL import Image, ImageOps

from audit_gros_portrait_light import PublicRange


URL = ("https://data.mendeley.com/public-files/datasets/t2y7cm69m6/files/"
       "6f73ff3a-4313-4cfb-be3c-9cea23f42e55/file_downloaded")
ARCHIVE_SIZE = 2_000_774_230
ETAG = '"afcab5739bbdc0e0ca8336e3aaa8204f-382"'
FIGURE_SHA = "f7955a13b4b5dc1c4448458961f3f2b2b550753bcd20fad2aeaa3a927ee3fede"
ENTRY = re.compile(r"sort-by-person/(\d+)/IMG_(\d+)\.JPG\Z")
PREFIX = 32 * 1024
MAX_TRANSFER = 24 * 1024**2
# Coordinates from the layout of Figure 3, expressed on its 718 by 700 preview.
FIGURE = {
    "left_5600k_100": (4, 4, 233, 347),
    "left_center_3300k_100": (244, 4, 473, 347),
    "center_4400k_25": (484, 4, 713, 347),
    "right_center_4400k_60": (124, 352, 353, 695),
    "right_4400k_100": (364, 352, 593, 695),
}
LUMA = np.array([.2126, .7152, .0722])


def hash_bytes(data):
    return sha256(data).hexdigest()


def archive_entries(reader):
    with zipfile.ZipFile(reader) as archive:
        entries = sorted((entry for entry in archive.infolist() if not entry.is_dir()), key=lambda entry: entry.filename)
    if len(entries) != 505 or any(not ENTRY.fullmatch(entry.filename) for entry in entries):
        raise ValueError("Unexpected public manifest")
    return entries


def jpeg_prefix(reader, entry):
    if entry.compress_size < PREFIX:
        raise ValueError("Archive member unexpectedly smaller than prefix budget")
    chunk = reader.read_segment(entry.header_offset, entry.header_offset + PREFIX)
    if chunk[:4] != b"PK\x03\x04":
        raise ValueError("Invalid local ZIP header")
    method, = unpack_from("<H", chunk, 8)
    name_size, extra_size = unpack_from("<HH", chunk, 26)
    if chunk[30:30 + name_size].decode("ascii") != entry.filename or method != entry.compress_type:
        raise ValueError("Local ZIP identity differs from manifest")
    compressed = chunk[30 + name_size + extra_size:]
    if method == zipfile.ZIP_STORED:
        return compressed
    if method == zipfile.ZIP_DEFLATED:
        return zlib.decompressobj(-15).decompress(compressed, 64 * 1024)
    raise ValueError("Unexpected ZIP compression method")


def exif_thumbnail(jpeg):
    with Image.open(BytesIO(jpeg)) as image:
        tiff = image.info["exif"][6:]
        orientation = image.getexif().get(274, 1)
    endian = {b"II": "<", b"MM": ">"}[tiff[:2]]
    base, = unpack_from(endian + "I", tiff, 4)
    count, = unpack_from(endian + "H", tiff, base)
    second, = unpack_from(endian + "I", tiff, base + 2 + 12 * count)
    if not second:
        raise ValueError("EXIF secondary image is absent")
    count, = unpack_from(endian + "H", tiff, second)
    entries = {}
    for i in range(count):
        tag, kind, length, value = unpack_from(endian + "HHII", tiff, second + 2 + 12 * i)
        if kind == 4 and length == 1:
            entries[tag] = value
    offset, size = entries[513], entries[514]
    data = tiff[offset:offset + size]
    if offset <= 0 or len(data) != size:
        raise ValueError("Truncated EXIF thumbnail")
    with Image.open(BytesIO(data)) as im:
        rgb = im.convert("RGB")
    rotate = {1: None, 3: Image.Transpose.ROTATE_180, 6: Image.Transpose.ROTATE_270, 8: Image.Transpose.ROTATE_90}
    transform = rotate[orientation] if rgb.width > rgb.height else None
    return rgb.transpose(transform) if transform is not None else rgb


def signature(im):
    # Fit the publication and embedded previews to the same native portrait aspect.
    return np.asarray(ImageOps.fit(im, (32, 48), Image.Resampling.LANCZOS), dtype=np.float64)


def figure_signatures(path):
    if hash_bytes(path.read_bytes()) != FIGURE_SHA:
        raise ValueError("Unexpected publication figure identity")
    with Image.open(path) as image:
        image = image.convert("RGB")
        w, h = image.size
        return {label: signature(image.crop((round(x0*w/718), round(y0*h/700), round(x1*w/718), round(y1*h/700))))
                for label, (x0, y0, x1, y1) in FIGURE.items()}


def read_previews(reader, entries, folder):
    def fetch(entry):
        target = folder / f"{Path(entry.filename).parent.name}-{Path(entry.filename).stem}.png"
        try:
            image = exif_thumbnail(jpeg_prefix(reader, entry))
            image.save(target, format="PNG")
            return entry.filename, target.name, None
        except (CalledProcessError, KeyError, ValueError, OSError) as exc:
            # Do not record redirected URLs or environment details.
            return entry.filename, None, type(exc).__name__

    if reader.transferred + len(entries) * PREFIX > MAX_TRANSFER:
        raise ValueError("The prefix scan would exceed its transfer budget")
    folder.mkdir()
    with ThreadPoolExecutor(max_workers=10) as pool:
        for idx, result in enumerate(pool.map(fetch, entries), 1):
            if idx % 50 == 0 or idx == len(entries):
                print(f"Checked {idx}/{len(entries)} public JPEG headers", flush=True)
            yield result


def match(figure, samples):
    target_y = figure @ LUMA
    rgb, shape = [], []
    for entry, im in samples.items():
        rgb.append((float(np.abs(im - figure).mean()), entry))
        y = im @ LUMA
        shape.append((float(np.abs((y - np.median(y)) - (target_y - np.median(target_y))).mean()), entry))
    rgb.sort()
    shape.sort()
    margin = [order[1][0] - order[0][0] for order in (rgb, shape)]
    accepted = rgb[0][1] == shape[0][1] and rgb[0][0] <= 14 and min(margin) >= .5
    return dict(best_rgb=rgb[:3], best_centered_luma=shape[:3], margins=margin,
                accepted=accepted, matched=rgb[0][1] if accepted else None)


def identify(path, figure, out):
    rows = json.loads(path.read_bytes())
    samples, labels = {}, figure_signatures(figure)
    people = defaultdict(list)
    for name, local, error in rows["previews"]:
        person, camera = map(int, ENTRY.fullmatch(name).groups())
        people[person].append(camera)
        if error is None:
            with Image.open(path.parent / "previews" / local) as preview:
                samples[name] = signature(preview)
    if len(samples) < 480:
        raise ValueError("Insufficient archive preview coverage")
    matches = {label: match(target, samples) for label, target in labels.items()}
    for row in matches.values():
        if row["accepted"]:
            person, camera = map(int, ENTRY.fullmatch(row["matched"]).groups())
            row["participant_index"] = person
            row["rank_by_camera"] = sorted(people[person]).index(camera) + 1
    result = dict(figure=FIGURE_SHA, preview_index=hash_bytes(path.read_bytes()), matched=matches,
                  participants={str(key): len(value) for key, value in sorted(people.items())},
                  previews_loaded=len(samples), named_same_pose_pair=False)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({role: row.get("matched") for role, row in matches.items()}), flush=True)


def run(figure, out, *, proxy=None, offline=False):
    if not offline:
        figure_signatures(figure)
        reader = PublicRange(1024**2, proxy, url=URL, archive_size=ARCHIVE_SIZE, archive_tag=ETAG)
        entries = archive_entries(reader)
        summaries = list(read_previews(reader, entries, out / "previews"))
        counts = Counter(error for _, _, error in summaries if error)
        info = dict(archive_etag=ETAG, archive_bytes=ARCHIVE_SIZE, directory_bytes=reader.transferred,
                    requested_prefix_bytes=len(entries) * PREFIX, errors=dict(counts), previews=summaries)
        (out / "preview-index.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    identify(out / "preview-index.json", figure, out / ("matching-replay.json" if offline else "matching.json"))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("figure", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--proxy")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    run(args.figure, args.out, proxy=args.proxy, offline=args.offline)
