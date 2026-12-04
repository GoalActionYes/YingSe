"""Reuse the verified symmetric black-padding rule for an explicit reference edit."""
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from reference_color_app.storage import _json


def trim_bars(frame):
    height = frame.shape[0]
    rows = np.flatnonzero(np.any(frame != 0, axis=(1, 2)))
    if not rows.size:
        return frame
    start, stop = int(rows[0]), int(rows[-1]) + 1
    if start != height - stop or start < max(8, height * .02) or start * 2 > height * .40:
        return frame
    edge_content = np.any(frame[[start, stop - 1]] != 0, axis=-1).mean(axis=1)
    if np.min(edge_content) < .25:
        return frame
    return frame[start:stop]


def toggle_reference_padding(store, reference):
    """Return a derived sRGB reference or restore its stored source."""
    source = reference["metadata"].get("uncropped_reference_id")
    if source is not None:
        return store.get_media(source), 0
    with Image.open(reference["path"]) as image:
        if "transparency" in image.info:
            return reference, 0
        if "A" in image.getbands() and image.getchannel("A").getextrema() != (255, 255):
            return reference, 0

    frame, _ = store.decode(reference)
    cropped = trim_bars(frame)
    if cropped is frame:
        return reference, 0
    with tempfile.TemporaryDirectory(prefix="reference-padding-", dir=store.root) as folder:
        path = Path(folder) / "reference.png"
        Image.fromarray(cropped).save(path)
        name = f"{Path(reference['name']).stem[:240]}-已去黑边.png"
        result = store.add_media(path, name)
    result["metadata"]["uncropped_reference_id"] = reference["id"]
    _json(store._record("media", result["id"]), result)
    return result, (frame.shape[0] - cropped.shape[0]) // 2
