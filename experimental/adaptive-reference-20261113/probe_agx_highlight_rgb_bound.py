"""Calculate an exact offline RGB8 lower bound in the fixed highlight regions."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from probe_agx_authored_highlights import PAIR, canonical_json, masks
from probe_shared_look_rgb_bound import encode, mae, median_intervals


def bound(rendered, output):
    output.mkdir()
    results = {}
    for name in PAIR:
        with Image.open(rendered / "inputs" / f"{name}-before.png") as file:
            original = np.asarray(file)
        with Image.open(rendered / name / "expected.png") as file:
            truth = np.asarray(file)
        focus = masks(name, original.shape)["highlight"]
        pixels = original[focus]
        target = truth[focus]
        colors = encode(pixels)
        keys, indices, counts = np.unique(colors, return_inverse=True, return_counts=True)
        groups, low, _ = median_intervals(colors, target)
        np.testing.assert_array_equal(keys, groups)
        optimal = low[indices]
        realized = original.copy()
        realized[focus] = optimal
        Image.fromarray(realized).save(output / f"{name}-oracle-highlight.png")
        errors = np.abs(np.subtract(optimal, target, dtype=np.int16)).mean(axis=1)
        endpoint = (pixels.max(axis=1) == 255) | (pixels.min(axis=1) == 0)
        results[name] = {
            "pixels": len(colors),
            "distinct_rgb8": len(keys),
            "repeated_pixels": int((counts[indices] > 1).sum()),
            "original_endpoint_pixels": int(endpoint.sum()),
            "original_mae": mae(pixels, target),
            "minimum_mae": mae(optimal, target),
            "endpoint_mae_contribution": float(errors[endpoint].sum() / len(colors)),
        }
    canonical_json(output / "results.json", results)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("rendered", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bound(args.rendered, args.output)
