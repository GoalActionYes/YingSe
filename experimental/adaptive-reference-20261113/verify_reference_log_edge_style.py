"""Recheck gradient readings and rendered routes from two saved runs."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from verify_affine_lattice_look_replay import digest, load, pixels


def from_segment_sums(image, size):
    enc = image.astype(np.float64) / 255
    linear = np.where(enc <= .04045, enc / 12.92, ((enc + .055) / 1.055) ** 2.4)
    height, width = (length // size * size for length in linear.shape[:2])
    cropped = linear[:height, :width]
    rows = np.add.reduceat(cropped, np.arange(0, height, size), axis=0)
    return np.add.reduceat(rows, np.arange(0, width, size), axis=1)/(size*size)


def read_segments(image):
    values, counts = [], []
    for size in (8, 16):
        blocks = from_segment_sums(image, size)
        for left, right in ((blocks[:, :-1], blocks[:, 1:]), (blocks[:-1], blocks[1:])):
            both = np.minimum(left, right).min(axis=2) >= .025
            both &= np.maximum(left, right).max(axis=2) <= .9
            delta = np.log(right[both] / left[both])
            scale = np.sum(delta, axis=1)/3
            selected = (np.abs(scale) >= .04) & (np.abs(scale) <= .35)
            counts.append(int(selected.sum()))
            if counts[-1] >= 32:
                observed = delta[selected]
                slope = np.column_stack((observed[:, 0]-observed[:, 1], observed[:, 2]-observed[:, 1]))
                values.extend(np.percentile(slope / scale[selected, None], (10, 25, 50, 75, 90), axis=0).ravel())
    return counts, values if all(count >= 32 for count in counts) else None


def compare(first, second):
    names = sorted(path.relative_to(first) for path in first.rglob("*.png"))
    other = sorted(path.relative_to(second) for path in second.rglob("*.png"))
    if names != other or any(digest(first/name) != digest(second/name) for name in names):
        raise ValueError("Repeat renders differ")
    for name in ("predictions.json", "renders.json", "results.json"):
        if load(first/name) != load(second/name):
            raise ValueError("Repeat report differs")
    return len(names)


def verify_routes(archive, root):
    reports = load(root/"results.json")
    routes = load(root/"predictions.json")
    count = 0
    for case, records in reports["statistics"].items():
        _, extension = case.split("/")
        directory = root/case
        identity = pixels(directory/"identity.png")
        warm = pixels(directory/"fixed-warm.png")
        with Image.open(archive/"comparisons"/case/"expected.png") as image:
            np.testing.assert_array_equal(np.array(image), warm)
        for role, recorded in records.items():
            source = archive/"inputs"/case/f"{role}.{extension}"
            if digest(source) != recorded["sha256"]:
                raise ValueError("Reference identity differs")
            image = pixels(source)
            counts, feature = read_segments(image)
            if counts != recorded["counts"]:
                raise ValueError("Independent edge counts differ")
            if feature is not None:
                np.testing.assert_allclose(feature, recorded["features"], rtol=0, atol=1e-9)
            elif recorded["features"] is not None:
                raise ValueError("Expected a missing feature")
            state = routes[case][role]["state"]
            if state == "off":
                expected = identity
            elif state == "on":
                expected = warm
            else:
                expected = pixels(archive/"13"/"cases"/case/f"{role}.png")
            if np.array_equal(image, identity):
                expected = identity
            np.testing.assert_array_equal(pixels(directory/f"{role}.png"), expected)
            count += 1
    return count


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("archive", "first", "second"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    files = compare(args.first, args.second)
    routes = verify_routes(args.archive, args.first)
    print(f"{files} matching PNG files and {routes} independently checked reads and routes")
