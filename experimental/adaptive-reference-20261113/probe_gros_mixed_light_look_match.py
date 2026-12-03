"""Acquire and compare a fixed portrait lamp change and a fixed digital edit."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile, ZipInfo

import numpy as np
from PIL import Image, ImageDraw

from audit_gros_mixed_light_intensity import BASELINE, EXIF_FIELDS, REGIONS_HASH, pixels_and_record
from audit_gros_portrait_light import MIB, PublicRange, write
from audit_gros_remaining_archives import RELEASES


SUBJECTS = {2: 5, 4: 16}
ARCHIVED_SUBJECTS = {2: 4, 4: 11}
ARCHIVED_RECEIPT_SHA = "266b16091e9ceac3532f24694f5ef5a9d75544736e12c7e5cb245d95820f393f"
POSITIONS = {"cold": 1, "mixed": 4}
BUDGET = 26 * MIB
LOOK = "golden-hour"


def digest(data):
    return sha256(data).hexdigest()


def ordered_members(archive, part, subject):
    parent = PurePosixPath(f"part_{part}_of_4/{subject}/vanilla/pos_2/angle_4")
    members = {}
    for item in archive.infolist():
        path = PurePosixPath(item.filename)
        if item.is_dir() or path.parent != parent:
            continue
        match = re.fullmatch(r"IMG_(\d{4})\.JPG", path.name, flags=re.IGNORECASE)
        if not match or int(match[1]) in members:
            raise ValueError(f"Unexpected capture member {path}")
        members[int(match[1])] = item
    numbers = sorted(members)
    if len(numbers) != 5 or numbers != list(range(numbers[0], numbers[0] + 5)):
        raise ValueError(f"Expected five consecutive files in {parent}")
    return [members[number] for number in numbers]


def acquire(root, proxy):
    root.mkdir()
    transferred = 0
    for part, dataset, file_id, size, tag in RELEASES:
        if part not in SUBJECTS:
            continue
        subject = SUBJECTS[part]
        folder = root / str(subject)
        folder.mkdir()
        url = f"https://data.mendeley.com/public-files/datasets/{dataset}/files/{file_id}/file_downloaded"
        reader = PublicRange(BUDGET - transferred, proxy, url=url, archive_size=size, archive_tag=f'"{tag}"')
        with ZipFile(reader) as archive:
            members = ordered_members(archive, part, subject)
            selected = {role: members[index] for role, index in POSITIONS.items()}
            if sum(item.compress_size + 4096 for item in selected.values()) > reader.limit - reader.transferred:
                raise ValueError(f"Remaining transfer budget cannot cover subject {subject}")
            records = {}
            for role, member in selected.items():
                payload = archive.read(member)
                frame, record = pixels_and_record(payload, member)
                (folder / f"{role}.jpg").write_bytes(payload)
                if role == "cold":
                    frame.save(folder / "roi-preview.png")
                records[role] = record
                print(f"Subject {subject}: {role} verified, {len(payload)} bytes", flush=True)
        transferred += reader.transferred
        write(folder / "capture.json", dict(dataset=dataset, part=part, etag=tag, archive_bytes=size,
                                            sequence=[item.filename for item in members], photos=records,
                                            transfer_bytes=reader.transferred))
    print(f"Verified transfer: {transferred} / {BUDGET} bytes", flush=True)


def load_capture(path, expected):
    payload = path.read_bytes()
    if digest(payload) != expected["sha256"]:
        raise ValueError(f"Source file identity changed: {path}")
    member = ZipInfo(expected["member"])
    member.file_size = expected["bytes"]
    member.CRC = int(expected["crc32"], 16)
    image, record = pixels_and_record(payload, member)
    if json.loads(json.dumps(record)) != expected:
        raise ValueError(f"Capture settings changed: {path}")
    return np.asarray(image)


def archived_capture_inputs(base, coords):
    root = base / "gros-mixed-light-intensity-v1"
    receipt = (root / "results.json").read_bytes()
    if digest(receipt) != ARCHIVED_RECEIPT_SHA:
        raise ValueError("Previous archive control receipt changed")
    parts = json.loads(receipt)["parts"]
    for part, subject in ARCHIVED_SUBJECTS.items():
        saved = parts[str(part)]
        paths, photos = {}, {}
        for role, archived_role in (("cold", "cold"), ("mixed", "high")):
            archive_folder = BASELINE[part][0] if role == "cold" else root.name
            paths[role] = base / archive_folder / f"part-{part}" / f"{archived_role}.jpg"
            photos[role] = {key: value for key, value in saved["photos"][archived_role].items()
                            if key != "regions"}
        boxes = {name: coords[str(part)][name] for name in ("cheek_left", "cheek_right")}
        yield subject, paths, dict(part=part, dataset=saved["archive"], photos=photos,
                                   transfer_bytes=0, prior_receipt_sha256=ARCHIVED_RECEIPT_SHA), boxes


def new_capture_inputs(root, regions):
    for subject in SUBJECTS.values():
        folder = root / str(subject)
        paths = {role: folder / f"{role}.jpg" for role in POSITIONS}
        receipt = json.loads((folder / "capture.json").read_bytes())
        yield subject, paths, receipt, regions[str(subject)]


def evaluate(root, regions_path, out, tables_path, archived_controls=False):
    from probe_global_warm_light_look_overlap import overlap
    from probe_openstill_look_intake import STRENGTH, apply_table, read_tables
    from probe_portrait_published_edits import diagnose_alignment

    if STRENGTH != .8:
        raise ValueError("Expected fixed 80 percent edit strength")
    tables, records, _ = read_tables(tables_path)
    screen_path = Path(__file__).with_name("gros-local-editor-cross-regions.json")
    coords_data = screen_path.read_bytes()
    if digest(coords_data) != REGIONS_HASH:
        raise ValueError("Frozen archive rectangles changed")
    coords = json.loads(coords_data)
    regions_data = coords_data if archived_controls else regions_path.read_bytes()
    inputs = (archived_capture_inputs(root, coords) if archived_controls else
              new_capture_inputs(root, json.loads(regions_data)))
    out.mkdir()
    results = {}
    board = Image.new("RGB", (384 * 4, 280 * len(SUBJECTS)), "#20242c")
    draw = ImageDraw.Draw(board)
    for row, (subject, paths, receipt, cheeks) in enumerate(inputs):
        cold, mixed = [load_capture(paths[role], receipt["photos"][role]) for role in POSITIONS]
        cold_record = receipt["photos"]["cold"]
        mixed_record = receipt["photos"]["mixed"]
        fields = {key: cold_record["settings"][key] is not None
                  and cold_record["settings"][key] == mixed_record["settings"][key]
                  for key in EXIF_FIELDS}
        fields["color_policy"] = cold_record["color"] == mixed_record["color"]
        alignment = diagnose_alignment(cold, mixed)
        registered = alignment["same_coordinates"] and max(map(abs, alignment["shift"])) <= 1.
        cold_edit, mixed_edit = (apply_table(frame, tables[LOOK]) for frame in (cold, mixed))
        frames = {"cold": cold, "cold-edit": cold_edit, "mixed": mixed, "mixed-edit": mixed_edit}
        if set(cheeks) != {"cheek_left", "cheek_right"}:
            raise ValueError(f"Missing frozen cheek rectangles for {subject}")
        boxes = {**coords["screen"], **cheeks}
        scores = {}
        for name, (x0, y0, x1, y1) in boxes.items():
            if not (0 <= x0 < x1 <= 384 and 0 <= y0 < y1 <= 256):
                raise ValueError(f"Invalid rectangle for {subject}: {name}")
            images = [frame[y0:y1, x0:x1] for frame in (cold, mixed, cold_edit, mixed_edit)]
            scores[name] = overlap(*images)
        hashes = {}
        for col, (name, data) in enumerate(frames.items()):
            path = out / f"{subject}-{name}.png"
            frame = Image.fromarray(data)
            frame.save(path)
            with Image.open(path) as saved:
                if not np.array_equal(saved, data):
                    raise ValueError(f"Saved image pixels changed: {path}")
            hashes[name] = digest(path.read_bytes())
            x, y = 384 * col, 280 * row
            board.paste(frame, (x, y + 24))
            draw.text((x + 8, y + 6), f"{subject} / {name}", fill="white")
            for x0, y0, x1, y1 in boxes.values():
                draw.rectangle((x+x0, y+24+y0, x+x1-1, y+24+y1-1), outline="#5affcc")
        results[str(subject)] = dict(receipt=receipt, exif_match=fields, alignment=alignment,
                                     capture_eligible=registered and all(fields.values()),
                                     boxes=boxes, scores=scores, png_sha256=hashes)
        print(f"Subject {subject}: capture eligible={results[str(subject)]['capture_eligible']}, "
              f"numerical match={[name for name, value in scores.items() if value['passed']]}")
    path = out / "comparison.png"
    board.save(path)
    write(out / "results.json", dict(look=LOOK, strength=STRENGTH, table=records[LOOK],
                                    archived_controls=archived_controls,
                                    regions_sha256=digest(regions_data),
                                    screen_sha256=digest(coords_data),
                                    protocol_sha256=digest(Path(__file__).with_name(
                                        "gros-mixed-light-look-match-protocol.md").read_bytes()),
                                    transfer_bytes=sum(r["receipt"]["transfer_bytes"] for r in results.values()),
                                    subjects=results, board_sha256=digest(path.read_bytes())))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("acquire")
    fetch.add_argument("root", type=Path)
    fetch.add_argument("--proxy")
    score = commands.add_parser("evaluate")
    for argument in ("root", "out", "tables"):
        score.add_argument(argument, type=Path)
    source = score.add_mutually_exclusive_group(required=True)
    source.add_argument("--regions", type=Path)
    source.add_argument("--archived-controls", action="store_true")
    args = parser.parse_args()
    if args.command == "acquire":
        acquire(args.root, args.proxy)
    else:
        evaluate(args.root, args.regions, args.out, args.tables, args.archived_controls)
