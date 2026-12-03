"""Recheck repeated outputs and reported scores from saved pixels."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.distance import cdist


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def pixels(path):
    with Image.open(path) as file:
        return np.array(file)


def compare(first, second):
    photos = sorted(p.relative_to(first) for p in first.rglob("*.png"))
    other = sorted(p.relative_to(second) for p in second.rglob("*.png"))
    if photos != other or any(digest(first / path) != digest(second / path) for path in photos):
        raise ValueError("Repeat outputs differ")
    for name in ("renders.json", "results.json"):
        if load(first / name) != load(second / name):
            raise ValueError(f"Repeat data differ: {name}")
    return len(photos)


def check_pairs(parent, root):
    data = load(root / "results.json")
    identities = load(root / "renders.json")
    count = 0
    for family, group in data["groups"].items():
        source = parent / "input" / family
        if digest(root / family / "compare.png") != group["panel"]:
            raise ValueError("Changed comparison panel")
        for target, arms in group["scores"].items():
            region_names = arms["cubic"]["areas"]
            masks = {zone: pixels(source / f"region-{zone}.png") == 255 for zone in region_names}
            original = pixels(source / f"{target}.png").astype(float)
            expected = pixels(parent / "offline" / family / target / "expected.png").astype(float)
            for arm, result in arms.items():
                if not result["complete"]:
                    continue
                for lamp in ("base", "captured"):
                    if arm == "cubic":
                        frame = parent / "offline" / family / target / f"paired-{lamp}-on.png"
                    else:
                        frame = root / family / f"{target}-{lamp}-{arm}.png"
                        if digest(frame) != identities[family]["files"][lamp][arm][target]:
                            raise ValueError("Output hash differs")
                    output = pixels(frame).astype(float)
                    for zone, mask in masks.items():
                        truth = expected[mask] - original[mask]
                        actual = output[mask] - original[mask]
                        mae = float(np.abs(actual - truth).mean())
                        power = np.sum(np.square(truth))
                        projection = float(np.sum(actual * truth) / power) if power else None
                        row = result["areas"][zone]["lights"][lamp]
                        if not np.isclose(mae, row["on_matches_authored_mae"], atol=1e-12, rtol=0):
                            raise ValueError("Independent absolute error differs")
                        expected_projection = row["projection"]
                        if projection is None or expected_projection is None:
                            if projection != expected_projection:
                                raise ValueError("Inconsistent undefined projection")
                        elif not np.isclose(projection, expected_projection, atol=1e-12, rtol=0):
                            raise ValueError("Independent projection differs")
                        count += 2
    return count


def check_coverage(parent, root):
    source = parent / "input/gros"
    target = pixels(source / "target-relit.png")
    area = pixels(source / "region-cheek_right.png") == 255
    colors = target[area]
    summary = load(root / "results.json")["groups"]["gros"]["scores"]["target-relit"]["cubic"]["areas"]
    for lamp in ("base", "captured"):
        before = pixels(source / f"ref-{lamp}-off.png")
        y, x = np.indices(before.shape[:2])
        kept = before[(y//16 + x//16) % 2 == 0]
        unique = np.unique(kept, axis=0)
        distances = np.concatenate([
            cdist(chunk.astype(float), unique.astype(float)).min(axis=1)
            for chunk in np.array_split(colors, max(1, len(colors)//32))
        ])
        row = summary["cheek_right"]["coverage"][lamp]["native"]
        if not np.isclose((distances > 12).mean(), row["far_fraction"], atol=1e-12, rtol=0):
            raise ValueError("Native color coverage differs")
        if not np.isclose(np.median(distances), row["distance_p50"], atol=1e-12, rtol=0):
            raise ValueError("Native median color distance differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    count = compare(args.first, args.second)
    checks = check_pairs(args.parent, args.first)
    check_coverage(args.parent, args.first)
    print(f"{count} identical PNGs; {checks} independent image scores; both native cheek distances verified")
