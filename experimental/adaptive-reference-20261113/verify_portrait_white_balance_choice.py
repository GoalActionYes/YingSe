"""Verify authored input identity, paired renders and common-region readings."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_global_warm_light_look_overlap import cohorts
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_portrait_published_edits import LUMA, source_areas
from probe_portrait_white_balance_choice import sources
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_warmth_development_workbench import read_export


def files(folder):
    return {path.relative_to(folder): digest(path) for path in folder.rglob("*")
            if path.is_file() and "session" not in path.relative_to(folder).parts}


def chroma_contrast(codes):
    rgb = linear_rgb(codes)
    return (rgb[:, 0] - rgb[:, 2]) / rgb.sum(axis=1)


def verify_intake(result, records, photos):
    assert result["assets"] == records
    appeared = result["source_delta"]
    if appeared is None:
        assert not result["admitted"]
        return
    neutral, warm = photos["window"], photos["wall"]
    restricted = np.stack((neutral, warm))
    mask = (restricted.min(axis=(0, 3)) >= 16) & (restricted.max(axis=(0, 3)) <= 239)
    np.testing.assert_allclose(appeared["coverage"], mask.mean(), atol=1e-12, rtol=0)
    if mask.any():
        expected = np.median(chroma_contrast(warm[mask]) - chroma_contrast(neutral[mask]))
        np.testing.assert_allclose(appeared["chroma"]["signed_red_blue"], expected, atol=1e-12, rtol=0)
        assert result["admitted"] == bool(mask.mean() >= .5 and expected >= .005)
    if result["admitted"]:
        fitted = result["held_out_gain_fit"]
        rr, cc = np.nonzero(mask)
        training = ((rr // 16) ^ (cc // 16)) % 2 == 0
        training_ratio = linear_rgb(warm[rr[training], cc[training]]) / linear_rgb(neutral[rr[training], cc[training]])
        expected = np.median(training_ratio, axis=0)
        # Ratios and log ratios have the same median up to the midpoint convention
        # for even counts. Recalculate the geometric midpoint exactly.
        if len(training_ratio) % 2 == 0:
            middle = len(training_ratio)//2
            midpoint = np.partition(training_ratio, (middle-1, middle), axis=0)[middle-1:middle+1]
            expected = np.sqrt(midpoint[0]*midpoint[1])
        np.testing.assert_allclose(expected, fitted["gain"], atol=1e-12, rtol=0)
        original, observed = neutral[rr[~training], cc[~training]], warm[rr[~training], cc[~training]]
        predicted = encode(linear_rgb(original)*expected)
        holdout = float(np.abs(predicted.astype(float)-observed).mean())
        no_change = float(np.abs(original.astype(float)-observed).mean())
        np.testing.assert_allclose([holdout, no_change], [fitted["held_out_mae"], fitted["identity_mae"]],
                                   atol=1e-12, rtol=0)


def verify_rendered(out, base, result, photos):
    receipt = checked_json(out / "exports.json", result["exports"])
    _, _, _, gros_masks, _ = cohorts(base)["gros"]
    compared = {}
    for family, row in result["comparison"].items():
        versions, sources, chunks = {}, set(), []
        for version, exports in receipt.items():
            target_sha = exports["targets"][family]
            sources.add(target_sha)
            records = exports["outputs"][family]
            shape = tuple(records["window"]["shape"])
            target = read_export(out / "inputs" / f"{family}.png", target_sha, shape)
            identity = out / version / f"identity-{target_sha}.png"
            np.testing.assert_array_equal(read_export(identity, exports["identities"][target_sha], shape), target)
            frames = {}
            for role, entry in records.items():
                upload = out / "inputs" / f"{role}.png"
                np.testing.assert_array_equal(read_export(upload, entry["reference"], photos[role].shape), photos[role])
                frames[role] = read_export(out / version / "cases" / family / f"{role}.png", entry["output"], shape)
            versions[version] = frames
            chunks.extend(frames[role] for role in ("window", "wall"))
        assert len(sources) == 1
        shared = np.ones(shape[:2], dtype=bool)
        for image in chunks:
            shared &= (image.min(axis=2) >= 16) & (image.max(axis=2) <= 239)
        masks = gros_masks if family == "gros" else source_areas(target)
        values = {}
        for zone, mask in masks.items():
            eligible = shared & mask
            coverage = eligible.sum() / mask.sum()
            assert np.isclose(coverage, row["common_coverage"][zone], atol=1e-12, rtol=0)
            if coverage >= .5:
                values[zone] = {}
                for version, frames in versions.items():
                    signed = np.median(chroma_contrast(frames["wall"][eligible]) -
                                       chroma_contrast(frames["window"][eligible]))
                    native = row["versions"][version]["common_chroma"][zone]["signed_red_blue"]
                    assert np.isclose(signed, native, atol=1e-12, rtol=0)
                    delta = frames["wall"][eligible].astype(np.int16) - frames["window"][eligible]
                    raw_rb = float(np.median(delta[:, 0] - delta[:, 2]))
                    rgb = row["versions"][version]["common_rgb"][zone]
                    assert raw_rb == rgb["red_minus_blue_delta"]
                    baseline_delta = frames["window"][eligible].astype(np.int16) - target[eligible]
                    values[zone][version] = dict(linear_share=float(signed), red_minus_blue_rgb8=raw_rb,
                                                 window_vs_target_luma=float(np.median(baseline_delta @ LUMA)))
        compared[family] = dict(target=sources.pop(), coverage=row["common_coverage"], chroma=values)
    return compared


def verify(first, second, base, source, evidence):
    original = files(first)
    if original != files(second):
        raise ValueError("The two authored-white-balance runs differ")
    result = checked_json(first / "results.json", original[Path("results.json")])
    photos, records = sources(source)
    verify_intake(result, records, photos)
    comparisons = verify_rendered(first, base, result, photos) if result["admitted"] else {}
    essential = {field: value for field, value in result.items() if field != "comparison"}
    json_to(evidence, dict(study=essential, matching_files=len(original), report=original[Path("results.json")],
                           common_region_check=comparisons, verifier=digest(Path(__file__))))
    print(f"Verified {len(original)} reproducible artifacts and {len(comparisons)} target comparisons.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("first", "second", "base", "source", "evidence"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.first, args.second, args.base, args.source, args.evidence)
