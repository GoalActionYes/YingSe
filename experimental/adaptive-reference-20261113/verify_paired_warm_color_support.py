"""Verify warm-donor renders and color support independently from the scorer."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.distance import cdist

from triplet_color import to_srgb
from verify_affine_lattice_look_replay import compare, digest, load, pixels


def score(original, expected, image):
    reference_change = expected - original
    output_change = image - original
    norm = np.dot(reference_change.ravel(), reference_change.ravel())
    return (float(np.abs(image - expected).mean()),
            float(np.dot(reference_change.ravel(), output_change.ravel()) / norm) if norm else None)


def verify_scores(parent, first):
    results = load(first / "results.json")
    renders = load(first / "renders.json")["families"]
    rows = 0
    for family, group in results["groups"].items():
        inputs = parent / "input" / family
        for target, arms in group["scores"].items():
            expected = pixels(parent / "offline" / family / target / "expected.png").astype(float)
            original = pixels(inputs / f"{target}.png").astype(float)
            for arm, record in arms.items():
                if not record["complete"]:
                    continue
                for lamp in ("base", "captured"):
                    path = first / family / f"{target}-{lamp}-{arm}.png"
                    case = renders[family][lamp][arm]
                    if case["fit_pixels"] != 8192 or digest(path) != case["outputs"][target]:
                        raise ValueError("Different sample count or render hash")
                    output = pixels(path).astype(float)
                    for zone, values in record["areas"].items():
                        area = pixels(inputs / f"region-{zone}.png") == 255
                        mae, projection = score(original[area], expected[area], output[area])
                        want = values["lights"][lamp]
                        np.testing.assert_allclose(mae, want["on_matches_authored_mae"], rtol=0, atol=1e-12)
                        if projection is None or want["projection"] is None:
                            if projection != want["projection"]:
                                raise ValueError("Undefined projection differs")
                        else:
                            np.testing.assert_allclose(projection, want["projection"], rtol=0, atol=1e-12)
                        rows += 2
    return rows


def fit_pixels(rgb):
    y, x = np.indices(rgb.shape[:2])
    return rgb[(x//16 + y//16) % 2 == 0]


def verify_support(base, parent, first):
    root = parent / "input/gros"
    target = pixels(root / "target-relit.png")
    area = pixels(root / "region-cheek_right.png") == 255
    wanted = target[area].astype(float)
    ref = fit_pixels(pixels(root / "ref-base-off.png"))
    fixed = ref[np.linspace(0, len(ref)-1, 8192, dtype=np.int64)[::2]]
    rows = load(first / "results.json")["groups"]["gros"]["scores"]["target-relit"]
    fingerprints = load(first / "renders.json")["donors"]
    coverage = {}
    for lamp in ("cold", "warm"):
        path = base / "gros-portrait-light-input-v3" / f"01-{lamp}.jpg"
        if digest(path) != fingerprints[lamp]["source_sha256"]:
            raise ValueError("Different donor identity")
        with Image.open(path) as file:
            rgb, _ = to_srgb(file)
            grid = fit_pixels(np.array(rgb.resize((1024, 683), Image.Resampling.LANCZOS)))
        colors = np.unique(grid, axis=0)
        donor = colors[np.linspace(0, len(colors)-1, 4096, dtype=np.int64)]
        training = np.vstack((fixed, donor)).astype(float)
        measured = np.concatenate([cdist(part, training).min(axis=1) for part in np.array_split(wanted, 30)])
        arm = f"{lamp}_donor"
        expected = rows[arm]["areas"]["cheek_right"]["covered"]["base"]
        coverage[lamp] = (measured > 12).mean()
        np.testing.assert_allclose(coverage[lamp], expected["far_fraction"], rtol=0, atol=1e-12)
        np.testing.assert_allclose(np.median(measured), expected["distance_p50"], rtol=0, atol=1e-12)
    condition = load(first / "results.json")["condition"]
    np.testing.assert_allclose(coverage["cold"] - coverage["warm"], condition["far_color_reduction"],
                               rtol=0, atol=1e-12)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "parent", "first", "second"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    images = compare(args.first, args.second)
    checks = verify_scores(args.parent, args.first)
    verify_support(args.base, args.parent, args.first)
    print(f"{images} identical PNGs; {checks} independent scores; donor coverage reproduced")
