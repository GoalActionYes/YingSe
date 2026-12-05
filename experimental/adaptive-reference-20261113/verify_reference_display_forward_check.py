"""Verify the fitted code bins with actual darktable output on the same pixel grid."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_display_reference_inverse import (
    REFERENCE_ROLES, RGB8_RESULTS_SHA, inverse_reference, make_atlas,
)
from probe_native_balance_transfer import CLI_SHAS, PROFILE_PATH, PROFILE_SHA, display, tail_settings
from probe_reference_display_forward_check import NATIVE, RGB8, RGB16, RGB16_SHA, SAMPLE, apply_refinement, read_rgb
from probe_target_mirror_chroma import checked_json, digest, json_to


def verify(base, cli, out):
    start = monotonic()
    if digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Wrong darktable version")
    rgb8, rgb16 = base / RGB8, base / RGB16
    low = checked_json(rgb8 / "results.json", RGB8_RESULTS_SHA)
    high = checked_json(rgb16 / "results.json", RGB16_SHA)
    with Image.open(base / PROFILE_PATH) as image:
        profile = image.info["icc_profile"]
    if sha256(profile).hexdigest() != PROFILE_SHA:
        raise ValueError("Wrong working profile")
    atlas = make_atlas()
    grid = atlas.reshape(100, 100, 100, 3)
    chart8 = read_rgb(rgb8 / "atlas/native.png", low["atlas_rgb8_sha256"], 8)
    chart16 = read_rgb(rgb16 / "atlas/native.png", high["atlas_rgb16_sha256"], 16)
    chart = chart16.reshape(grid.shape).astype(np.float32) * (255. / 65535.)
    refs = [read_rgb(rgb8 / role / "full/native.png",
                      low["reference_controls"][role]["decoded_rgb8_sha256"], 8) for role in REFERENCE_ROLES]
    estimates, _ = inverse_reference(atlas, chart8, refs)
    out.mkdir()
    results = {}
    for role, estimated, observed in zip(REFERENCE_ROLES, estimates, refs, strict=True):
        recipe = base / NATIVE / "capture" / role
        settings = tail_settings(recipe / "library.db", ("agx",), (recipe / "settings.xmp").read_bytes())
        goal = observed[SAMPLE, SAMPLE].astype(np.int16)
        before = estimated[SAMPLE, SAMPLE].copy()
        apply_refinement(estimated, observed, chart, grid[:, 0, 0, 0])
        variants = (("near", before), ("refined", estimated[SAMPLE, SAMPLE].copy()))
        results[role] = {}
        for name, samples in variants:
            where = out / role / name
            rendered, _ = display(cli, samples, profile, settings, where, limit=max(goal.shape[:2]))
            if rendered.shape != goal.shape:
                raise ValueError(f"Unexpected native sample dimensions for {role}")
            error = np.abs(rendered.astype(np.int16) - goal)
            results[role][name] = {"exact_fraction": float(np.all(error == 0, axis=-1).mean()),
                                   "mae_rgb8": float(error.mean()), "png_sha256": digest(where / "native.png")}
    json_to(out / "native-display-results.json", {"script_sha256": digest(Path(__file__)), "results": results})
    print(f"Native sample replay {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "cli", "out"):
        parser.add_argument(key, type=Path)
    verify(**vars(parser.parse_args()))
