"""Independently reconstruct exposure-platform eligibility after decoding the frozen cohort."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_paired_style_response import recode
from probe_reference_highlight_plateau_exposure import known_sets, optical_sets


def verify_picture(image, saved):
    for codec, source in (("native", image), ("jpeg92", recode(image))):
        pil = Image.fromarray(source)
        pil.thumbnail((512, 512), Image.Resampling.BILINEAR)
        pixels = np.asarray(pil)
        observed = saved[codec]
        assert sha256(pixels.tobytes()).hexdigest() == observed["rgb_sha256"]
        np.testing.assert_allclose((pixels == 255).all(axis=2).mean(), observed["white255"], atol=1e-12)
        assert float(np.median(pixels[..., 1])) == observed["median_green"]
        h, w = (length//4*4 for length in pixels.shape[:2])
        subsamples = np.stack([pixels[y:h:4, x:w:4] for y in range(4) for x in range(4)], axis=2)
        high, low = (measure(subsamples, axis=(2, 3)).astype(int) for measure in (np.max, np.min))
        levels = np.rint(np.sum(subsamples, axis=(2, 3), dtype=np.int32) / 48).astype(int)
        upper = np.percentile(levels, 98)
        np.testing.assert_allclose(upper, observed["top98"], atol=1e-12)
        prominent = np.zeros(levels.shape, bool)
        for pairs in ((levels[1:], levels[:-1]), (levels[:, 1:], levels[:, :-1])):
            higher, lower = pairs
            a, b = (prominent[1:], prominent[:-1]) if higher.shape[0] != levels.shape[0] else (prominent[:, 1:], prominent[:, :-1])
            a |= higher - lower >= 8
            b |= lower - higher >= 8
        assert np.count_nonzero((high == 255) & (low == 255) & prominent) == observed["white_edge_tiles"]
        selection = levels[(high-low <= 2) & (levels >= 205) & (levels <= 253) & (np.abs(levels-upper) <= 2) & prominent]
        hist = Counter(selection.tolist())
        level = min(hist, key=lambda value: (-hist[value], value)) if hist else None
        count = sum(hist[v] for v in range(level-1, level+2)) if level is not None else 0
        assert (level,count,len(selection),levels.size) == tuple(observed[key] for key in ("level", "count", "candidates", "tiles"))
        if level is not None and count >= 8 and count > .001*levels.size and count >= .6 * len(selection):
            predicted = 2.4 * np.log((level/255 + .055)/1.055)
            np.testing.assert_allclose(predicted, observed["gain"], atol=1e-12, rtol=0.)
        else:
            assert observed["gain"] is None


def verify(base, first, second):
    original = (first / "results.json").read_bytes()
    assert original == (second / "results.json").read_bytes()
    records = json.loads(original)
    families, authors = known_sets(base)
    verified = 0
    for name, groups in families.items():
        for case, states in groups.items():
            for role, image in states.items():
                verify_picture(image, records["cases"][name][case][role])
                verified += 2
    for name, pairs in authors.items():
        for stage, source in pairs.items():
            verify_picture(source, records["authors"][name][stage])
            verified += 2
    for key, (states, match) in optical_sets(base).items():
        row = records["dast"][key]
        assert match == row["match"]
        expected_medians = [float(np.median(states[role][..., 1])) for role in ("nominal", "ue1", "digital_match")]
        assert expected_medians == match["medians"]
        first_value, true_value, replacement = expected_medians
        assert match["matched"] == (first_value - true_value > 2 and abs(true_value - replacement) <= 2)
        for role, image in states.items():
            verify_picture(image, row["states"][role])
            verified += 2
    assert verified == 194
    scopes = records["verdict"]
    assert records["passed"] == all(value["passed"] for scope in scopes.values() for value in scope.values())
    print(f"Identical reports, {verified} real-image/encoding observations recalculated.")
    print(sha256(original).hexdigest())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second"):
        parser.add_argument(name, type=Path)
    arguments = parser.parse_args()
    verify(arguments.base, arguments.first, arguments.second)
