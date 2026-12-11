"""Recheck the frozen neutral candidate on two additional E-drive photo pairs."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from person_segmenter import PersonSegmenter
from probe_gros_local_editor_channel import serving
from probe_local_tint_postprocess import LUMA, WARM, differences, digest, rgb, roi
from probe_neutral_chroma_transfer import anchored_chroma, fixed_controls
from probe_warmth_development_workbench import Case, Picture, export_cases, record_routes, research13


# Selection was fixed after viewing only the four prepared input photos.
PAIRS = {
    "light-clothing": {
        "target": "target-a", "reference": "reference-a",
        "areas": {"左脸": (360, 334, 382, 357), "右脸": (446, 326, 469, 351),
                  "浅色衣料": (535, 666, 600, 765)},
    },
    "stage-background": {
        "target": "target-b", "reference": "reference-b",
        "areas": {"左脸": (199, 331, 222, 357), "右脸": (268, 312, 292, 340),
                  "浅色衣料": (395, 647, 460, 706)},
    },
}
OFFSETS = {
    "plain": np.zeros(3, dtype=np.float32),
    "warm": 6 * WARM, "cool": -6 * WARM,
    "lift": np.full(3, 12., np.float32), "dark": np.full(3, -12., np.float32),
}


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf8")


def shifted(source, offset, amount=1.):
    return np.rint(np.clip(source.astype(np.float32) + amount*offset, 0, 255)).astype(np.uint8)


def measure(pictures, expected, areas):
    data = {}
    for name, box in areas.items():
        a = roi(pictures["plain"], box)
        want_base = roi(expected["plain"], box)
        info = {}
        for role in OFFSETS:
            version, want = roi(pictures[role], box), roi(expected[role], box)
            actual_response, expected_response = version-a, want-want_base
            denom = float(np.square(expected_response).sum())
            ratio = float((actual_response*expected_response).sum()/denom) if denom else None
            d_luma = float((actual_response@LUMA).mean())
            d_warm = float((actual_response[...,0]-actual_response[...,2]).mean())
            info[role] = dict(
                absolute_mae=differences(version,want)["mae"],
                response_mae=float(np.abs(actual_response-expected_response).mean()),
                response_projection=ratio, warmth_delta=d_warm, luma_delta=d_luma)
        data[name] = info
    return data


def run(intake, out):
    started = monotonic()
    out.mkdir()
    receipt = json.loads((intake/"source-receipt.json").read_text(encoding="utf8"))
    frozen = {name: Picture(intake/f"{name}.png", info["prepared_sha256"]) for name,info in receipt.items()}
    assert set(frozen) == {v[key] for v in PAIRS.values() for key in ("target","reference")}
    for picture in frozen.values():
        assert digest(picture.path) == picture.sha256
    fixed_controls()
    torch.set_num_threads(4)
    cases = {}
    for group, spec in PAIRS.items():
        folder = out/"inputs"/group
        folder.mkdir(parents=True)
        source = rgb(frozen[spec["reference"]].path)
        images = {}
        for role, delta in OFFSETS.items():
            path = folder/f"{role}.png"
            Image.fromarray(shifted(source,delta)).save(path)
            images[role] = Picture(path,digest(path))
        cases[group] = Case(frozen[spec["target"]],images,{})
    dump(out/"plan.json", {"pairs": PAIRS, "source_receipt": receipt,
                           "reference_inputs": {key:{role:pic.sha256 for role,pic in case.references.items()}
                                                for key,case in cases.items()},
                           "offsets": {name: value.tolist() for name,value in OFFSETS.items()},
                           "strength": .8, "desired_projection_range": [.75,1.25]})
    baseline_out = out/"13"
    baseline_out.mkdir()
    with serving(research13(baseline_out/"session")) as server:
        baseline = export_cases(server,baseline_out,cases)
        record_routes(baseline_out/"session",baseline)
    engine = PersonSegmenter("cuda" if torch.cuda.is_available() else "cpu")
    frozen_predictions = {}
    before, after = {}, {}
    for name, case in cases.items():
        source = rgb(case.target.path)
        np.testing.assert_array_equal(rgb(baseline_out/f"identity-{case.target.sha256}.png"),source)
        person, _ = engine.predict(source)
        before[name],after[name],frozen_predictions[name] = {},{}, {}
        dest = out/"anchored"/name
        dest.mkdir(parents=True)
        for role, picture in case.references.items():
            path = baseline_out/"cases"/name/f"{role}.png"
            assert digest(path) == baseline["outputs"][name][role]["output"]
            before[name][role] = old = rgb(path)
            pixels, info = anchored_chroma(source,rgb(picture.path),old,person,.8,supported_luma=True)
            path = dest/f"{role}.png"
            Image.fromarray(pixels).save(path)
            after[name][role] = pixels
            frozen_predictions[name][role] = {"sha256":digest(path),"diagnostics":info}
    dump(out/"renders-before-scoring.json", {"13":baseline,"anchored":frozen_predictions})
    scores = {}
    for name,case in cases.items():
        original = rgb(case.target.path)
        expected = {}
        dest = out/"expected"/name
        dest.mkdir(parents=True)
        for role, offset in OFFSETS.items():
            expected[role] = shifted(original,offset,.8)
            Image.fromarray(expected[role]).save(dest/f"{role}.png")
        scores[name] = {arm: measure(images[name],expected,PAIRS[name]["areas"])
                        for arm,images in (("13",before),("anchored",after))}
    dump(out/"results.json",scores)
    for name, values in scores.items():
        print(name)
        for area in PAIRS[name]["areas"]:
            band = lambda arm, role: values[arm][area][role]
            print(area, "warm projection", *[round(band(arm,"warm")["response_projection"],3) for arm in values],
                  "base abs error", *[round(band(arm,"plain")["absolute_mae"],2) for arm in values],
                  "warm abs error", *[round(band(arm,"warm")["absolute_mae"],2) for arm in values],
                  "lift", *[round(band(arm,"lift")["luma_delta"],2) for arm in values],
                  "dark", *[round(band(arm,"dark")["luma_delta"],2) for arm in values])
    print(f"Elapsed: {monotonic()-started:.2f}s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.intake,args.out)
