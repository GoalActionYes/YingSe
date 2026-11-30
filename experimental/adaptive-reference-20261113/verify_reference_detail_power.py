"""Read the detail probe receipts and independently check pixel measurements and fold counts."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_reference_detail_power import enroll


SETTINGS = {"png": None, "jpeg92": {"quality": 92, "subsampling": 0}, "jpeg70": {"quality": 70, "subsampling": 2}}


def pixel_reads(pixels, receipt):
    assert sha256(pixels.tobytes()).hexdigest() == receipt["pixels_sha256"]
    pixels = pixels.astype(np.int16)
    tiles = np.lib.stride_tricks.sliding_window_view(pixels, (2, 2), axis=(0, 1))[::2, ::2]
    green = tiles[:, :, 1]
    support = (green.max(axis=(2, 3)) - green.min(axis=(2, 3)) <= 6)
    support &= (green.sum(axis=(2, 3)) >= 4 * 64) & (green.sum(axis=(2, 3)) <= 4 * 223)
    support &= (tiles.min(axis=(2, 3, 4)) >= 16) & (tiles.max(axis=(2, 3, 4)) <= 239)
    count = int(np.count_nonzero(support))
    assert [count, support.size] == receipt["coverage"]
    if count < 512 or count * 50 < support.size:
        assert receipt["detail"] is None and receipt["center"] is None
        return
    srgb = np.arange(256) / 255
    lookup = np.where(srgb > .04045, ((srgb + .055) / 1.055) ** 2.4, srgb / 12.92)
    points = lookup[tiles[support]]
    sums = points.sum(axis=(2, 3))
    signed = (points[:, :, 0, 0] + points[:, :, 1, 1]) - (points[:, :, 0, 1] + points[:, :, 1, 0])
    pooled = np.sort(signed ** 2 / sums, axis=0)
    cut = .95 * (count - 1)
    low = int(cut)
    cap = pooled[low] + (cut - low) * (pooled[low + 1] - pooled[low])
    power = (pooled[:low + 1].sum(axis=0) + (count - low - 1) * cap) / count
    np.testing.assert_allclose(power, receipt["power"], rtol=1e-11, atol=1e-17)
    if power[1] == 0 or power[2] == 0:
        assert receipt["detail"] is None
    else:
        np.testing.assert_allclose(np.log(power[1]) - np.log(power[2]), receipt["detail"], atol=1e-11)
    np.testing.assert_allclose(np.median(np.log(sums[:, 1]) - np.log(sums[:, 2])), receipt["center"], atol=1e-12)


def check_folds(report):
    for family, fold in report["folds"].items():
        for feature, arm in fold["arms"].items():
            cutoff = arm["cutoff"]
            for codec, counts in arm["test"].items():
                expected = {"on": 0, "off": 0, "ordered": 0, "n": len(report["records"][family])}
                for case in report["records"][family].values():
                    cold = case["off"]["scores"][codec][feature]
                    warm = case["on"]["scores"][codec][feature]
                    expected["off"] += int(cold is not None and cutoff is not None and cutoff >= cold)
                    expected["on"] += int(warm is not None and cutoff is not None and cutoff < warm)
                    expected["ordered"] += int(cold is not None and warm is not None and cold < warm)
                assert counts == expected
    for name, ordered in report["author_order"].items():
        case = report["records"]["mairi"]["author_choice"]
        values = [case[key]["scores"][name]["detail"] for key in ("off", "on")]
        assert ordered == (None not in values and values[1] > values[0])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    assert args.first.read_bytes() == args.second.read_bytes()
    result = json.loads(args.first.read_bytes())
    checked = 0
    for family, cases in enroll(args.base).items():
        for key, states in cases.items():
            for state, (path, identity) in states.items():
                row = result["records"][family][key][state]
                assert sha256(path.read_bytes()).hexdigest() == row["input_sha256"] == identity
                with Image.open(path) as source:
                    image = source.convert("RGB")
                for name, settings in SETTINGS.items():
                    if settings:
                        stream = BytesIO()
                        image.save(stream, "JPEG", **settings)
                        stream.seek(0)
                        with Image.open(stream) as decoded:
                            pixels = np.asarray(decoded.convert("RGB"))
                    else:
                        pixels = np.asarray(image)
                    pixel_reads(pixels, row["scores"][name])
                    checked += 1
    check_folds(result)
    print(f"Byte-identical reports; {checked} pixel/encoding receipts and all held-out counts verified.")


if __name__ == "__main__":
    main()
