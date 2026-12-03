"""Check INRetouch Appendix F before-after crops for portrait provenance."""

from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image

from probe_commons_authored_portrait_replay import LUMA, admit
from probe_target_mirror_chroma import digest, json_to, panel, save


SOURCES = {
    "8": ("sigg_vis_const.png", 533582, (852, 312),
          "e4bbe0525b320d25941fe812dabf0e332e4eedbad2dc1e7bd3ace26980b7a16a"),
    "C": ("sigg_vis_cons_supp.png", 806995, (744, 504),
          "ce3a3b04dbd58da83edd11536635401c0ec70682a5222c8f7d7e6d20c7878b8d"),
    "F": ("sigg_bench_supp.png", 4850864, (1632, 1237),
          "f48ce70dd8b444437a14f2a00d8294b3c1182a7e2c3d863ece4f313d171e4f41"),
}
ROWS = {"rose": (3, 230, 108), "room_portrait": (5, 517, 108), "street": (8, 857, 164)}
COLS = {"reference_before": 3, "reference_after": 182, "target_before": 375, "target_gt": 1457}
PROTOCOL = Path(__file__).with_name("inretouch-portrait-figure-intake-protocol.md")


def inspect(source):
    rows = {}
    for key, (filename, size, dimensions, sha) in SOURCES.items():
        path = source / filename
        if path.stat().st_size != size or digest(path) != sha:
            raise ValueError(f"Unexpected publication object {key}")
        with Image.open(path) as image:
            if not (image.mode == "RGB" and image.format == "PNG" and image.size == dimensions):
                raise ValueError(f"Unexpected published format for {key}")
            image.verify()
        rows[key] = {"filename": filename, "width": dimensions[0], "height": dimensions[1],
                     "bytes": size, "sha256": sha, "url": f"https://arxiv.org/html/2412.03848v4/{filename}"}
    return rows


def classify(photos):
    original = photos["room_portrait"]["target_before"]
    luma = original @ LUMA
    neutral = (np.ptp(original, axis=2) <= 22) & (luma >= 65)
    pale = neutral & (luma >= 140) & (luma <= 245)
    return {"near_cheek": 110, "neutral_proxy": int(neutral.sum()), "pale_proxy": int(pale.sum())}


def repeated_reference(crops):
    rose, portrait = crops["rose"], crops["room_portrait"]
    return {
        key: {"exact": bool(np.array_equal(rose[key], portrait[key])),
              "rgb_mae": float(np.abs(np.subtract(rose[key], portrait[key], dtype=np.int16)).mean())}
        for key in ("reference_before", "reference_after")
    }


def run(source, output, reverse):
    records = inspect(source)
    output.mkdir()
    for name in ("LicenseAdobe.txt", "LicenseAdobeMIT.txt", "figure-attribution.txt"):
        copyfile(source / name, output / name)
    crops, evidence = {}, {}
    keys = reversed(ROWS) if reverse else ROWS
    with Image.open(source / SOURCES["F"][0]) as sheet:
        for key in keys:
            number, top, height = ROWS[key]
            photos, files = {}, {}
            for role, x in COLS.items():
                coords = [x, top, x + 172, top + height]
                photos[role] = np.array(sheet.crop(coords))
                sha = save(output / f"{key}-{role}.png", photos[role])
                files[role] = {"bounds_xyxy": coords, "sha256": sha}
            groups = {slot: admit(photos[slot + "_before"], photos[role])
                      for slot, role in (("reference", "reference_after"), ("target", "target_gt"))}
            crops[key] = photos
            evidence[key] = {"figure_row": number, "files": files,
                             "alignment": {slot: {"metrics": raw, "admitted": allowed}
                                           for slot, (raw, allowed) in groups.items()}}
    result = {
        "source": records, "protocol": digest(PROTOCOL), "rows": dict(sorted(evidence.items())),
        "rose_and_portrait_reference": repeated_reference(crops),
        "portrait_support": classify(crops),
        "board": panel(output / "development-comparison.png", dict(sorted(crops.items()))),
        "identified_cross_person_same_preset_pairs": 0,
    }
    json_to(output / "results.json", result)
    for key, values in sorted(evidence.items()):
        print(key, values["alignment"], flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.source, args.output, args.reverse)
