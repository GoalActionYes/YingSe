"""Locate the published LUTBench portrait within the official FiveK index."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import cv2
import numpy as np
from PIL import Image

from audit_lutbench_local_originals import feature, match
from probe_lutbench_shared_look_coverage import FIGURE_SHA, prepare

OFFICIAL = "https://data.csail.mit.edu/graphics/fivek/"
SUBJECT = "person(s)"
INDEX_PATTERN = re.compile(
    r'<img src="img/thmb_c/([^"\r\n]+)\.jpg"[^>]*></a></td>[\s\S]*?Subject:<br>([^<]+)</td>'
)
MAX_TOTAL_BYTES = 96 * 1024 * 1024
MAX_IMAGE_BYTES = 128 * 1024
WORKERS = 6


def index_entries(folder):
    index = (folder / "index").read_bytes()
    entries = INDEX_PATTERN.findall(index.decode("utf-8"))
    if len(entries) != 5000 or len({name for name, _ in entries}) != 5000:
        raise ValueError("Expected exactly 5,000 unique official source entries")
    listed_names = set()
    for license_name in ("Adobe", "AdobeMIT"):
        license_text = folder / f"License{license_name}.txt"
        if "RESEARCH LICENSE" not in license_text.read_text(encoding="utf-8"):
            raise ValueError(f"Missing research license: {license_text.name}")
        source_names = (folder / f"files{license_name}.txt").read_text(encoding="utf-8")
        listed_names.update(line.strip() for line in source_names.splitlines())
    filenames = [name for name, subject in entries if subject == SUBJECT]
    if not all(name in listed_names and PurePosixPath(name).name == name for name in filenames):
        raise ValueError("Found a source outside the official license lists")
    return sha256(index).hexdigest(), filenames


def download(folder, names):
    folder.mkdir(exist_ok=True)
    lock = Lock()
    used_bytes = sum(path.stat().st_size for path in folder.glob("*.jpg"))
    halted = False

    def fetch(name):
        nonlocal used_bytes, halted
        path = folder / f"{name}.jpg"
        if path.is_file():
            return
        with lock:
            if halted:
                return
        request = Request(OFFICIAL + "img/thmb_c/" + quote(path.name),
                          headers={"User-Agent": "YingSe coursework source identification"})
        try:
            with urlopen(request, timeout=22) as response:
                size = int(response.headers["Content-Length"])
                if response.url != request.full_url or response.headers.get_content_type() != "image/jpeg":
                    raise ValueError(f"Unexpected thumbnail response for {name}")
                if not 0 < size <= MAX_IMAGE_BYTES:
                    raise ValueError(f"Thumbnail exceeds the per-file budget: {name}")
                with lock:
                    if used_bytes + size > MAX_TOTAL_BYTES:
                        raise ValueError("Thumbnail collection exceeds its budget")
                    used_bytes += size
                raw = response.read(size + 1)
                if len(raw) != size:
                    raise ValueError(f"Incomplete thumbnail: {name}")
            with Image.open(BytesIO(raw)) as image:
                image.verify()
            path.write_bytes(raw)
        except HTTPError as error:
            if error.code == 404:
                print(f"Missing official thumbnail: {name}", flush=True)
                return
            with lock:
                halted = True
            raise
        except Exception:
            with lock:
                halted = True
            raise

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for _ in pool.map(fetch, names):
            pass


def scan(figure, source, output, names, index_hash):
    output.mkdir()
    prepared = prepare(figure, output / "published")
    cv2.setNumThreads(1)
    cv2.setRNGSeed(47)
    sift = cv2.SIFT_create(nfeatures=600, contrastThreshold=.018)
    matcher = cv2.BFMatcher(cv2.NORM_L2)

    def features(path):
        with Image.open(path) as image:
            pixels = np.array(image.convert("RGB"))
        return feature(pixels, sift), pixels.shape[:2]

    query_keys, shape = features(prepared["portrait"]["original"].path)
    controls = {
        name: match(query_keys, features(roles["warm"].path)[0], shape, matcher)
        for name, roles in prepared.items()
    }
    if not controls["portrait"]["eligible"] or any(
        row["eligible"] for name, row in controls.items() if name != "portrait"
    ):
        raise ValueError("The published image controls failed")

    scanned = []
    missing = []
    for name in names:
        path = source / f"{name}.jpg"
        if not path.is_file():
            missing.append(name)
            continue
        keys, _ = features(path)
        result = match(query_keys, keys, shape, matcher)
        scanned.append({"id": name, **result})
    scanned.sort(key=lambda row: (-row["inliers"], row["id"]))
    candidates = [{**row, "thumbnail_sha256": sha256(
        (source / (row["id"] + ".jpg")).read_bytes()).hexdigest()}
        for row in scanned if row["eligible"]]
    report = {
        "figure_sha256": FIGURE_SHA,
        "index_sha256": index_hash,
        "subject": SUBJECT,
        "scheduled": len(names),
        "scanned": len(scanned),
        "missing": missing,
        "controls": controls,
        "best": scanned[:5],
        "candidates": candidates,
    }
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(scanned)}/{len(names)} portraits checked, {len(candidates)} candidates", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("figure", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    index_hash, names = index_entries(args.source)
    thumbnails = args.source / "thumbnails"
    if args.download:
        print(f"Fetching up to {len(names)} official research thumbnails", flush=True)
        download(thumbnails, names)
    scan(args.figure, thumbnails, args.output, names, index_hash)


if __name__ == "__main__":
    main()
