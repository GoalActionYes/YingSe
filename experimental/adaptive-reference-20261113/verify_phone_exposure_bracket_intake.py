"""Check the archive receipt and independently reconstruct each selected digital exposure."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zlib import crc32
import json

import numpy as np
from PIL import Image

from probe_phone_exposure_bracket_intake import ARCHIVES, FRAMES, LIMIT, PAIRS, middle, preview
from verify_clemons_frontal_warmth import WEIGHTS, fingerprint, rgb


def checked_frame(path, row):
    content = path.read_bytes()
    assert len(content) == row["bytes"] and sha256(content).hexdigest() == row["sha256"]
    assert f"{crc32(content):08x}" == row["crc32"]


def gain_lut(gain):
    codes = np.arange(256) / 255
    linear = np.where(codes <= .04045, codes / 12.92, ((codes + .055) / 1.055)**2.4)
    changed = np.clip(np.exp(gain) * linear, 0., 1.)
    return np.rint(255*np.where(changed <= .0031308, changed*12.92, 1.055*changed**(1/2.4)-.055)).astype(np.int32)


def verify(input_root, first, second):
    hashes = fingerprint(first)
    assert hashes == fingerprint(second)
    receipt = json.loads((input_root / "intake.json").read_bytes())
    info = (input_root / "info.txt").read_bytes()
    assert sha256(info).hexdigest() == receipt["info_sha256"] and len(info) == receipt["info_bytes"]
    intake = receipt["scenes"]
    assert set(intake) == set(ARCHIVES)
    report = json.loads((first / "results.json").read_bytes())
    observations = 0
    for scene, row in report.items():
        archive = intake[scene]
        assert (archive["length"], archive["etag"]) == ARCHIVES[scene]
        assert 0 < archive["bytes_read"] <= LIMIT
        assert list(map(int, archive["frames"])) == list(FRAMES)
        assert [r["members"] for r in row["comparisons"]] == [list(pair) for pair in PAIRS]
        for number, frame in archive["frames"].items():
            checked_frame(input_root / scene / f"{number}.jpg", frame)
            observations += 1
        selected = next((item for item in row["comparisons"] if item["passed"]), None)
        if not row["exports"]:
            assert selected is None
            continue
        assert selected is not None
        assert selected["time_support"] == "exif" or row["monotone"]
        assert selected["gradient_cosine"] >= .90 and max(map(abs,selected["estimated_shift_yx"])) <= 1
        assert selected["central_coverage"] >= .5 and selected["mean_ydrop"] >= 3.
        a, b = selected["members"]
        directory = first / scene
        images = {role: rgb(directory / f"{role}.png", row["exports"][role]) for role in ("base", "optical", "digital")}
        for number, role in ((a,"base"), (b,"optical")):
            parent = preview(input_root / scene / f"{number}.jpg", archive["frames"][str(number)])
            np.testing.assert_array_equal(parent, images[role])
        gain = selected["proof"]["gain_log"]
        np.testing.assert_array_equal(gain_lut(gain)[images["base"]], images["digital"])
        base, dark, recolored = (middle(images[key]) for key in ("base", "optical", "digital"))
        valid = ((base >= 16) & (base <= 239) & (dark >= 16) & (dark <= 239)).all(axis=-1)
        delta = recolored[valid] - dark[valid]
        delta_y = delta @ WEIGHTS
        removing_luma = delta[:,(0,2)]*10000 - delta_y[:,None]
        results = selected["proof"]
        assert results["green_medians"] == [float(np.median(view[...,1][valid])) for view in (base,dark,recolored)]
        for actual, name in ((np.abs(delta).mean(),"abs_mae"), (np.abs(delta_y).mean()/10000,"luma_mae"),
                             (np.abs(removing_luma).mean()/10000,"chroma_mae")):
            np.testing.assert_allclose(actual, results[name], atol=1e-10)
        assert hashes[f"{scene}/comparison.png"] == row["exports"]["comparison"]
        with Image.open(directory / "comparison.png") as panel:
            assert panel.size == (3*images["base"].shape[1], images["base"].shape[0]+30)
    assert observations == 16
    print(f"Verified {observations} CRC/SHA source records and {len(hashes)} byte-identical outputs.")
    print(hashes["results.json"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for mode in ("source", "first", "second"):
        parser.add_argument(mode, type=Path)
    args = parser.parse_args()
    verify(args.source, args.first, args.second)
