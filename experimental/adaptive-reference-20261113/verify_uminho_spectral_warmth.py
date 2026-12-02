"""Check the spectral integral and anonymous color metrics by an alternate calculation."""

from argparse import ArgumentParser
from pathlib import Path
import json

import colour
import numpy as np
from scipy.io import loadmat
from scipy.ndimage import map_coordinates

from probe_openstill_look_intake import read_tables
from probe_target_mirror_chroma import digest, json_to


def kernel():
    observer = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"]
    rows = {}
    for name in ("D65", "A"):
        spectral_power = colour.SDS_ILLUMINANTS[name]
        cmf = np.array([observer[wavelength] for wavelength in range(400, 721, 10)])
        power = np.array([spectral_power[wavelength] for wavelength in range(400, 721, 10)])
        rows[name] = power[:, None] * cmf
        rows[name] /= np.dot(power, cmf[:, 1])
    return rows


def render_samples(reflectance, response):
    weighted = np.einsum("nc,ck->nk", reflectance, response) * .8
    rgb = weighted @ colour.RGB_COLOURSPACES["sRGB"].matrix_XYZ_to_RGB.T
    valid = ((rgb >= 0) & (rgb <= 1)).all(axis=1)
    limited = np.clip(rgb, 0, 1)
    output = np.where(limited <= .0031308, 12.92 * limited, 1.055 * limited**(1 / 2.4) - .055)
    return np.rint(output * 255).astype(np.uint8), valid


def grade(frame, lut):
    coordinates = frame[:, ::-1].T.astype(np.float64) * ((lut.shape[0] - 1) / 255.0)
    looked_up = [map_coordinates(lut[..., channel], coordinates, order=1, mode="nearest") for channel in range(3)]
    rgb8 = np.rint(255 * np.column_stack(looked_up)).astype(np.uint8)
    mixed = frame.astype(np.float32) / 255 * .2 + rgb8.astype(np.float32) / 255 * .8
    return np.rint(255 * mixed).astype(np.uint8)


def verify(source, pack, first, second, receipt):
    for name in ("results.json", "swatches.png"):
        assert digest(first / name) == digest(second / name)
    report = json.loads((first / "results.json").read_bytes())
    assert report["source"]["sha256"] == digest(source)
    assert report["swatch_sha256"] == digest(first / "swatches.png")
    data = loadmat(source, variable_names=["datao"])["datao"]
    reflections = np.reshape(data, (-1, 33))
    fixed = np.flatnonzero(np.logical_and.reduce((np.min(reflections, axis=1) > 0,
                                                 np.max(reflections, axis=1) <= 1)))
    assert len(fixed) == report["source"]["eligible"]
    assert int(np.count_nonzero((reflections == 0).all(axis=1))) == report["source"]["zero_background"]
    selection = np.linspace(0, len(fixed) - 1, 4096, dtype=int)
    spectra = reflections[fixed[selection]]
    gray = np.repeat(np.array([[.18], [.40], [.70]]), 33, axis=1)
    response = kernel()
    base, base_valid = render_samples(spectra, response["D65"])
    neutral, _ = render_samples(gray, response["D65"])
    tables, records, _ = read_tables(pack)
    lut = tables["golden-hour"]
    assert records["golden-hour"] == report["limits"]["recipe"]
    edited, neutral_edit = grade(base, lut), grade(neutral, lut)
    assert int(base_valid.sum()) == report["limits"]["physical_base_valid"]
    weights = np.array([.2126, .7152, .0722])
    matches = []
    for label, row in report["details"].items():
        amount = int(label.split(" ")[1][:-1]) / 100
        new_response = response["D65"] * (1 - amount) + response["A"] * amount
        light, valid = render_samples(spectra, new_response)
        control, control_valid = render_samples(gray, new_response)
        common = base_valid & valid
        assert int(common.sum()) == row["samples"]
        assert row["neutral_controls"] == {"original_rgb8": neutral.tolist(), "physical_rgb8": control.tolist(),
                                            "edited_rgb8": neutral_edit.tolist(),
                                            "physical_in_gamut": control_valid.tolist()}
        center, brightness = [], []
        differences = []
        for variant in (light, edited):
            delta = variant[common].astype(float) - base[common]
            levels = delta @ weights
            residual = delta - levels[:, None]
            center.append(np.median(residual, axis=0))
            brightness.append(np.median(levels))
            differences.append(residual)
        np.testing.assert_allclose(center, [row["physical_median_chroma_rgb8"], row["edit_median_chroma_rgb8"]],
                                   rtol=0, atol=1e-9)
        np.testing.assert_allclose(brightness, [row["physical_median_luma"], row["edit_median_luma"]],
                                   rtol=0, atol=1e-9)
        mae = np.abs(differences[0] - differences[1]).mean()
        np.testing.assert_allclose(mae, row["paired_chroma_mae"], rtol=0, atol=1e-9)
        cosine, ratio = (np.dot(*center) / (np.linalg.norm(center[0]) * np.linalg.norm(center[1])),
                         np.linalg.norm(center[0]) / np.linalg.norm(center[1]))
        np.testing.assert_allclose([cosine, ratio], [row["cosine"], row["ratio"]], rtol=0, atol=1e-9)
        valid_match = common.mean() >= .95 and row["edit_norm"] >= 3 and row["edit_red_blue"] > 0
        if valid_match and cosine >= .90 and .75 <= ratio <= 1.25:
            matches.append(label)
    assert matches == report["matches"]
    json_to(receipt, {"matches": matches, "verified_mixtures": len(report["details"]),
                      "matching_files": 2, "source": report["source"], "report_sha256": digest(first / "results.json")})
    print(f"Verified {len(report['details'])} mixtures with alternate integration and table interpolation.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("source", "pack", "first", "second", "receipt"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    verify(args.source, args.pack, args.first, args.second, args.receipt)
