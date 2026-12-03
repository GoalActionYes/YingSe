"""Verify a single-lamp filter change against one pinned digital warm look."""
from argparse import ArgumentParser
import json
from pathlib import Path, PurePosixPath
import tarfile

import numpy as np
from PIL import Image

from audit_fau_two_light_intake import ARCHIVE_SHA, LAB, native_rgb, sha
from audit_opposed_capture_edit_admission import measure
from background_intervention import target_regions
from probe_fau_two_light_response import encode
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import digest, json_to, panel, save
from warm_capture_preflight import registration


PROTOCOL = Path(__file__).with_name("fau-single-filter-protocol.md")
LOOK = "golden-hour"
STATES = {"left": ("w_b", "r_b"), "right": ("b_w", "b_r")}


def load_photo(archive, name):
    path = f"{LAB}/img/{name}.png"
    member = archive.getmember(path)
    if not member.isfile() or not 0 < member.size <= 2 * 1024**2:
        raise ValueError(f"Unexpected member length: {path}")
    with archive.extractfile(member) as stream:
        data = stream.read()
    rgb = native_rgb(data, 260, 452)
    bright = rgb.astype(np.uint32) * 4
    return encode(bright.clip(0, 65535)), {
        "source_sha256": sha(data), "bytes": len(data),
        "clipped_after_brightening": int((bright.max(axis=-1) > 65535).sum()),
    }


def score(frames, area, registered):
    a, b, ea, eb = frames
    skin = target_regions(a, np.zeros(a.shape[:2], dtype=bool))["neutral_proxy"]
    pixels = area & skin
    count = int(pixels.sum())
    if count < 256:
        return {"neutral_pixels": count, "passed": False, "reason": "insufficient_neutral_pixels"}
    result = measure(*(item[pixels].astype(np.int16) for item in (a, b, ea, eb)), registered)
    result["neutral_pixels"] = count
    result["warmer"] = all(v is not None and v[0] > v[2]
                           for v in (result.get("lamp_rgb8"), result.get("edit_rgb8")))
    result["matched"] = result["pixel_admitted"] and result["warmer"]
    return result


def run(archive_path, look_path, out, reverse):
    if digest(archive_path) != ARCHIVE_SHA:
        raise ValueError("Unexpected FAU MIRF archive")
    tables, records, _ = read_tables(look_path)
    table = tables[LOOK]
    out.mkdir(exist_ok=False)
    reads = {}
    trials = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        photos = {PurePosixPath(item.name).stem for item in archive if
                  item.isfile() and item.name.startswith(f"{LAB}/img/") and item.name.endswith(".png")}
        captures = sorted({name[:-4] for name in photos}, reverse=reverse)
        for capture in captures:
            for side, labels in STATES.items():
                names = [f"{capture}_{label}" for label in labels]
                key = f"{capture}-{side}"
                if not set(names).issubset(photos):
                    trials[key] = {"admitted": False, "missing": sorted(set(names) - photos)}
                    continue
                selected = [load_photo(archive, name) for name in names]
                frames = [record[0] for record in selected]
                reads.update((name, record[1]) for name, record in zip(names, selected, strict=True))
                edited = [apply_table(frame, table) for frame in frames]
                align = registration(*frames)
                areas = {}
                width = frames[0].shape[1]
                for region, columns in (("left", slice(0, width // 2)),
                                        ("right", slice(width // 2, width))):
                    zones = [image[:, columns] for image in (*frames, *edited)]
                    local = registration(*zones[:2])
                    scores = score(zones, np.ones(zones[0].shape[:2], dtype=bool),
                                   align["passed"] and local["passed"])
                    areas[region] = {"alignment": local, **scores}
                folder = out / key
                folder.mkdir()
                headers = ("white-filter capture", "red-filter capture")
                originals = dict(zip(headers, frames, strict=True))
                with_look = dict(zip(headers, edited, strict=True))
                trials[key] = {
                    "sources": names, "registered": align,
                    "admitted": areas[side].get("matched", False), "areas": areas,
                    "pngs": {label: save(folder / f"{label}.png", image) for label, image in zip(
                        ("base-off", "lamp-off", "base-on", "lamp-on"), (*frames, *edited), strict=True)},
                    "board": panel(folder / "compare.png", {"capture": originals,
                                                            "same warm look": with_look}),
                }
    summary = {
        "protocol_sha256": sha(PROTOCOL.read_text(encoding="utf-8").encode("utf-8")),
        "archive_sha256": ARCHIVE_SHA, "look": LOOK, "look_identity": records[LOOK],
        "captures": sorted(captures), "photos": dict(sorted(reads.items())),
        "trials": dict(sorted(trials.items())),
        "matched": sorted(key for key, item in trials.items() if item["admitted"]),
    }
    json_to(out / "results.json", summary)
    print(json.dumps({"pairs": sum("sources" in item for item in trials.values()),
                      "registered": sum(item.get("registered", {}).get("passed", False)
                                        for item in trials.values()),
                      "matched": summary["matched"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive_path", type=Path)
    parser.add_argument("look_path", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
