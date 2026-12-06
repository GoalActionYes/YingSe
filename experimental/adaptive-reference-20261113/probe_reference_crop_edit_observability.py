"""Measure when a crop hides a real selective grade in an ordinary reference."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps, __version__ as pillow_version, features

from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PAIRS = ("first-from-second", "home-from-first", "home-from-second", "second-from-first")
SIMPLE = ("darktable-info-equalizer-20261205-recovered", "355afb7c34ecfc26ff36a3118b09c5575b258341787220f8a8bc67404c38393d")
CROSSED = {
    "snow": ("equalizer-crossed-capture-native-20261205-a", "3a28817d180fdf71a4f9aa49d369f21fd4ab085970dabfe5135a0ab07f2d3768"),
    "grass": ("equalizer-grass-crossed-native-20261205-a", "3fc985f5c1e75c4ab823d61017e2a396a20a89e4eb1efcc7b02bbb082c45e792"),
}
ROOMS = ("copyroom-0", "copyroom-4", "living-0", "living-4")
SIZES = (
    ("full", (0, 0, 4, 4)),
    ("center", (1, 1, 3, 3)),
    ("top-left", (0, 0, 2, 2)),
    ("top-right", (2, 0, 4, 2)),
    ("bottom-left", (0, 2, 2, 4)),
    ("bottom-right", (2, 2, 4, 4)),
)
ENCODINGS = (("lossless", None), ("jpeg95", 95), ("jpeg85", 85))


def png(root, path, key, manifest):
    return checked_rgb(root / path / f"{key}.png", manifest[key]["sha256"])


def archived(base):
    simple_root = base / SIMPLE[0]
    simple = checked_json(simple_root / "results.json", SIMPLE[1])
    authors = simple["native"]
    refs = {f"author-{name}": tuple(png(simple_root, "native", f"{name}-{state}", authors)
                                   for state in ("off", "on")) for name in ("first", "second")}
    targets = {f"author-{pair}": (f"author-{pair.split('-from-')[1]}", pair)
               for pair in PAIRS}
    crossed = {}
    for family, (folder, sha) in CROSSED.items():
        root = base / folder
        manifest = checked_json(root / "native-results.json", sha)["outputs"]
        crossed[family] = root, manifest
        for name in ROOMS:
            refs[f"{family}-{name}"] = tuple(png(root, ".", f"{name}-{state}", manifest)
                                                   for state in ("off", "on"))
            for target in ROOMS:
                if name.split("-")[0] != target.split("-")[0]:
                    targets[f"{family}-{target}-from-{name}"] = (f"{family}-{name}", target)

    def ground_truth(tag, target):
        family = tag.split("-", 1)[0]
        if family == "author":
            original = png(simple_root, "native", f"{target.split('-from-')[0]}-off", authors)
            want = checked_rgb(simple_root / "comparisons" / target / "expected.png", simple["scores"][target]["expected"])
        else:
            root, manifest = crossed[family]
            original, edited = (png(root, ".", f"{target}-{state}", manifest) for state in ("off", "on"))
            want = finish_spatial(original, edited, STRENGTH)
        return original, want

    return refs, targets, ground_truth


def view(rgb, region, quality):
    image = Image.fromarray(rgb)
    w, h = image.size
    left, top, right, bottom = region
    image = image.crop((left * w // 4, top * h // 4, right * w // 4, bottom * h // 4))
    image.thumbnail((512, 512), Image.Resampling.LANCZOS)
    if quality is None:
        return np.array(image)
    stream = BytesIO()
    image.save(stream, format="JPEG", quality=quality, subsampling=2, optimize=False)
    stream.seek(0)
    with Image.open(stream) as decoded:
        return np.array(decoded.convert("RGB"))


def measure(off, on):
    diff = np.abs(on.astype(np.int16) - off)
    largest = int(diff.max())
    row = {"mae": float(diff.mean()), "maximum": largest, "nonzero_pixels": int(np.any(diff, axis=-1).sum()),
           "hashes": [sha256(x.tobytes()).hexdigest() for x in (off, on)], "shape": list(off.shape)}
    if largest <= 4:
        mid = (off.astype(np.int16) + on) // 2
        row["midpoint_max_errors"] = [int(np.abs(mid - x).max()) for x in (off, on)]
        if max(row["midpoint_max_errors"]) > 2:
            raise AssertionError("Common color exceeded 2 RGB8")
    return row


def run(base, out, reverse):
    start = monotonic()
    refs, targets, ground_truth = archived(base)
    out.mkdir()
    test = np.full((16, 16, 3), 96, dtype=np.uint8)
    assert measure(view(test, SIZES[0][1], 85), view(test, SIZES[0][1], 85))["maximum"] == 0
    assert measure(test, test + 32)["maximum"] == 32

    measured = {}
    for tag in sorted(refs, reverse=reverse):
        measured[tag] = {}
        for crop, rectangle in SIZES:
            for mode, quality in ENCODINGS:
                measured[tag][f"{crop}-{mode}"] = measure(*(view(rgb, rectangle, quality) for rgb in refs[tag]))
    json_to(out / "reference-receipt.json", dict(sorted(measured.items())))

    result, tiles, artifacts = {}, {}, {}
    for tag in sorted(targets):
        ref, target = targets[tag]
        off, on = ground_truth(tag, target)
        magnitude = np.abs(on.astype(np.int16) - off).mean(axis=-1)
        edited = magnitude >= 3.
        count = int(edited.sum())
        region = float(magnitude[edited].mean()) if count >= 256 else None
        strongest = max(float(magnitude.mean()), region or 0.)
        overlap = {unit: row["maximum"] for unit, row in measured[ref].items() if row["maximum"] <= 4}
        exact = [unit for unit, gap in overlap.items() if gap == 0 and strongest > 6.]
        near = [unit for unit, gap in overlap.items() if gap != 0 and strongest > 6.]
        result[tag] = {"reference": ref, "whole_mae": float(magnitude.mean()), "edited_pixels": count,
                       "edited_mae": region, "exact_conflicts": exact, "near_conflicts": near}
        if exact or near:
            unit = (exact or near)[0]
            crop, mode = unit.rsplit("-", 1)
            frames = [view(pixels, dict(SIZES)[crop], dict(ENCODINGS)[mode]) for pixels in refs[ref]]
            midpoint = ((frames[0].astype(np.int16) + frames[1]) // 2).astype(np.uint8)
            views = {"ref off": frames[0], "ref on": frames[1], "ref midpoint": midpoint,
                     "target off": off, "target on": on}
            artifacts[tag] = {key: save(out / f"{tag}-{key.replace(' ', '-')}.png", frame)
                              for key, frame in views.items()}
            tiles[tag] = views
    board = panel(out / "compare.png", tiles) if tiles else None
    json_to(out / "evidence.json", {"references_sha256": digest(out / "reference-receipt.json"),
                                  "decoder": {"pillow": pillow_version, "jpeg": features.version_codec("jpg")},
                                  "cases": result, "artifacts": artifacts, "board": board,
                                  "protocol_sha256": digest(Path(__file__).with_name("reference-crop-edit-observability-protocol.md"))})
    print(f"{len(measured)} references, {len(result)} directions, {sum(bool(x['exact_conflicts']) for x in result.values())} exact conflicts")
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
