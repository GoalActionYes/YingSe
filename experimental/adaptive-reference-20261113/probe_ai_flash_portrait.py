"""Read a bounded set of published AI Flash pairs and compare normal workbench exports."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from time import monotonic
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageOps
import requests
import torch

from audit_gros_portrait_light import MIB, SEGMENT, PublicRange
from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_pd1_workbench import passed_image, score
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, save
from probe_warmth_development_workbench import Case, Picture, STABLE_SHA, export_cases, research13, stable
from spatial_render import finish_spatial


REVISION = "0d360cde5d86f406455a8863632869deb03c4132"
ARCHIVE_SIZE = 494_662_479
ARCHIVE_SHA = "5a329eb9029ec14788102fcdcdc17e4008e8f5924d0d2bdd52f2e912f59a9a3a"
URL = f"https://huggingface.co/datasets/zsn1434/AI_Flash_Portrait/resolve/{REVISION}/Phase1_1k.zip"
PROTOCOL = Path(__file__).with_name("ai-flash-portrait-intake-protocol.md")
MIN_REGION_PIXELS = 128


class FlashArchive(PublicRange):
    def read_segment(self, start, stop):
        end = min(stop, start + SEGMENT) - 1
        length = end - start + 1
        proxies = {"https": self.proxy} if self.proxy else None
        headers = {"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"}
        with requests.get(self.url, proxies=proxies, headers=headers, stream=True, timeout=(10, 20)) as response:
            upstream = (response.history or [response])[0].headers
            if (upstream.get("X-Repo-Commit") != REVISION
                    or upstream.get("X-Linked-Etag", "").strip('"') != ARCHIVE_SHA):
                raise ValueError("Archive identity changed")
            expected = f"bytes {start}-{end}/{ARCHIVE_SIZE}"
            if response.status_code != 206 or response.headers.get("Content-Range") != expected:
                raise ValueError(f"Unexpected archive range: {response.status_code}")
            if int(response.headers.get("Content-Length", -1)) != length:
                raise ValueError("Unexpected range length header")
            data = response.raw.read(length + 1)
        if len(data) != length:
            raise ValueError("Unexpected archive response size")
        return data


def matched_entries(archive):
    by_role = {"input": {}, "gt": {}}
    names = set()
    for entry in archive.infolist():
        path = PurePosixPath(entry.filename)
        if path.is_absolute() or ".." in path.parts or entry.filename in names:
            raise ValueError(f"Unexpected or duplicated archive path: {entry.filename}")
        names.add(entry.filename)
        if path.suffix.lower() in {".jpg", ".jpeg"} and path.parent.name in by_role and path.stem.isascii() and path.stem.isdigit():
            role, key = path.parent.name, int(path.stem)
            if key in by_role[role]:
                raise ValueError(f"Duplicate role and ID: {role}/{key}")
            by_role[role][key] = entry
    ids = sorted(by_role["input"].keys() & by_role["gt"].keys())
    if len(ids) != 600 or any(set(rows) != set(ids) for rows in by_role.values()):
        raise ValueError(f"Unexpected paired ZIP index: {[(key, len(value)) for key, value in by_role.items()]}")
    selected = [ids[index * (len(ids) - 1) // 5] for index in range(6)]
    return by_role, selected


def fetch(output, proxy):
    reader = FlashArchive(limit=16 * MIB, proxy=proxy, url=URL, archive_size=ARCHIVE_SIZE, archive_tag=ARCHIVE_SHA)
    output.mkdir()
    records = {}
    with ZipFile(reader) as archive:
        entries, ids = matched_entries(archive)
        for key in ids:
            take = str(key).zfill(4)
            records[take] = {}
            for role, state in (("input", "off"), ("gt", "on")):
                entry = entries[role][key]
                if not (0 < entry.file_size <= 2 * MIB and entry.compress_size <= 2 * MIB):
                    raise ValueError(f"JPEG exceeds bounded sample size: {entry.filename}")
                raw = archive.read(entry)
                with Image.open(BytesIO(raw)) as image:
                    if image.format != "JPEG" or image.mode != "RGB":
                        raise ValueError(f"Expected an RGB JPEG: {entry.filename}")
                    profile = image.info.get("icc_profile")
                    meta = {"dimensions": list(ImageOps.exif_transpose(image).size),
                            "icc_sha256": sha256(profile).hexdigest() if profile else None,
                            "exif_camera_model": image.getexif().get(272)}
                    image.load()
                record = {"member": entry.filename, "bytes": len(raw),
                          "sha256": sha256(raw).hexdigest(), "crc32": f"{entry.CRC:08x}", **meta}
                (output / f"{take}-{state}.jpg").write_bytes(raw)
                records[take][state] = record
    json_to(output / "intake.json", {"archive": URL, "archive_sha256": ARCHIVE_SHA, "archive_bytes": ARCHIVE_SIZE,
                                    "paired_ids": len(entries["input"]), "transfer_body_bytes": reader.transferred,
                                    "photos": records})
    print("paired ids", list(records), "transferred bytes", reader.transferred, flush=True)


def setup(source, output, intake):
    inputs = output / "inputs"
    inputs.mkdir(parents=True, exist_ok=False)
    frames, pictures, registration, masks = {}, {}, {}, {}
    for key, pair in intake["photos"].items():
        frames[key] = {}
        pictures[key] = {}
        for state, record in pair.items():
            pixels = checked_rgb(source / f"{key}-{state}.jpg", record["sha256"])
            if list(pixels.shape[1::-1]) != record["dimensions"]:
                raise ValueError(f"Decode dimensions changed: {key}/{state}")
            path = inputs / f"{key}-{state}.png"
            frames[key][state] = pixels
            pictures[key][state] = Picture(path, save(path, pixels))
        before, after = frames[key]["off"], frames[key]["on"]
        registration[key] = (geometry(frames[key]) if before.shape == after.shape
                             else {"passed": False, "reason": "different_dimensions"})
        candidates = areas(before, "portrait")
        masks[key] = {name: mask for name, mask in candidates.items() if int(mask.sum()) >= MIN_REGION_PIXELS}
        registration[key]["mask_pixels"] = {name: int(mask.sum()) for name, mask in candidates.items()}
    return frames, pictures, registration, masks


def paired_admission(ids, frames, masks, registration):
    admitted, directions = {}, {}
    for first, second in zip(ids[::2], ids[1::2], strict=True):
        images = [frames[key]["off"] for key in (first, second)]
        if images[0].shape == images[1].shape:
            cross = geometry(dict(zip(("off", "on"), images, strict=True)))
        else:
            cross = {"passed": False, "reason": "different_dimensions"}
        by_key = {}
        for key in (first, second):
            before, after = frames[key]["off"], frames[key]["on"]
            if registration[key]["passed"]:
                change = finish_spatial(before, after, STRENGTH).astype(np.int16) - before
                by_key[key] = {zone: float(np.abs(change[area]).mean()) for zone, area in masks[key].items()}
        geometry_ok = len(by_key) == 2 and not cross["passed"]
        relevant = ("bright_neutral", "face_skin")
        measured = geometry_ok and all(groups.get(zone, 0) >= 1 for groups in by_key.values() for zone in relevant)
        admitted[f"{first}/{second}"] = {"similar_inputs": cross, "geometry_ok": geometry_ok,
                                        "author_change_rgb8": by_key, "development_measured": measured}
        if geometry_ok:
            directions.update({first: second, second: first})
    return admitted, directions


def compare(source, out, identity, reverse):
    start = monotonic()
    torch.set_num_threads(2)
    intake = checked_json(source / "intake.json", identity)
    frames, pictures, registration, masks = setup(source, out, intake)
    admission, directions = paired_admission(tuple(frames), frames, masks, registration)
    models = {"1.3": STABLE_SHA, "13": CHECKPOINT}
    cases = {key: Case(pictures[key]["off"], pictures[directions[key]], {})
             for key in sorted(directions, reverse=reverse)}
    receipts = {}
    if cases:
        for label, factory in (("1.3", stable), ("13", research13)):
            root = out / label
            root.mkdir()
            with serving(factory(root)) as server:
                receipts[label] = export_cases(server, root, cases)
        json_to(out / "exports.json", receipts)
    results = {}
    for key, reference in sorted(directions.items()):
        report = score(key, reference, frames, masks[key], receipts, out)
        for mode in ("1.3", "13", "13 half"):
            arm = report[mode]
            arm["increment_passed"] = passed_image(arm["increment"])
            arm["joint_passed"] = arm["negative_passed"] and arm["positive_passed"] and arm["increment_passed"]
        results[key] = {"reference": reference, "scores": report}
    if monotonic() - start > 180:
        raise TimeoutError("Comparison exceeded fixed run budget")
    json_to(out / "results.json", {"protocol_sha256": digest(PROTOCOL), "driver_sha256": digest(Path(__file__)),
                                  "intake_sha256": identity, "checkpoint_sha256": models, "strength": STRENGTH,
                                  "pair_registration": registration, "admission": admission, "results": results})
    print("development pairs", sum(row["development_measured"] for row in admission.values()),
          "directions", len(cases), f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser("fetch")
    reader.add_argument("output", type=Path)
    reader.add_argument("--proxy")
    comparator = commands.add_parser("compare")
    comparator.add_argument("source", type=Path)
    comparator.add_argument("output", type=Path)
    comparator.add_argument("intake_sha256")
    comparator.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(args.output.absolute(), args.proxy)
    else:
        compare(args.source.absolute(), args.output.absolute(), args.intake_sha256, args.reverse)
