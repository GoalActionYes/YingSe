"""Test an anonymous, measured-spectrum control for illuminant versus editing warmth."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import colour
import numpy as np
from PIL import Image, ImageDraw
from scipy.io import loadmat

from probe_openstill_look_intake import LUMA, apply_table, read_tables
from probe_target_mirror_chroma import digest, json_to


SPECTRA_SHA = "d00fd8fcc1ba91b2f3bd99d00b9b904f9c8b96d78a11c4b72a267663b8ac46fd"
OBSERVER = "CIE 1931 2 Degree Standard Observer"
MIXES = (.05, .10, .15, .20, .30, .40, .50)
EXPOSURE = .8
COUNT = 4096


def reflectances(path):
    if digest(path) != SPECTRA_SHA:
        raise ValueError("Unexpected public reflectance source")
    data = loadmat(path, variable_names=("datao",))["datao"]
    if data.shape != (696, 587, 33):
        raise ValueError("Unexpected wavelength or image dimensions")
    flat = data.reshape(-1, 33)
    accepted = np.isfinite(flat).all(axis=1) & (flat > 0).all(axis=1) & (flat <= 1).all(axis=1)
    valid = flat[accepted]
    if len(valid) < COUNT:
        raise ValueError("Not enough valid reflectance samples")
    samples = valid[np.linspace(0, len(valid) - 1, COUNT, dtype=np.int64)]
    return samples, {"shape": list(data.shape), "eligible": len(valid), "sampled": COUNT,
                     "zero_background": int(np.count_nonzero(np.all(flat == 0, axis=1))), "sha256": SPECTRA_SHA}


def responses():
    shape = colour.SpectralShape(400, 720, 10)
    observer = colour.MSDS_CMFS[OBSERVER].copy().align(shape)
    outputs = {}
    for name in ("D65", "A"):
        illuminant = colour.SDS_ILLUMINANTS[name].copy().align(shape)
        weights = observer.values * illuminant.values[:, None]
        reference = weights / weights[:, 1].sum()
        np.testing.assert_allclose(reference[:, 1].sum(), 1, atol=1e-12)
        outputs[name] = reference
    return outputs


def encode(spectra, response):
    xyz = EXPOSURE * (spectra @ response)
    linear = colour.XYZ_to_sRGB(xyz, apply_cctf_encoding=False)
    valid = np.isfinite(linear).all(axis=-1) & (linear >= 0).all(axis=-1) & (linear <= 1).all(axis=-1)
    display = colour.cctf_encoding(np.clip(linear, 0, 1), function="sRGB")
    return np.rint(255 * display).astype(np.uint8), valid


def change(source, output):
    delta = np.subtract(output, source, dtype=np.int16)
    brightness = delta @ LUMA
    color = delta - brightness[:, None]
    return color, brightness, delta


def compare(original, physical, edited, permitted):
    if not permitted.any():
        raise ValueError("No common display-representable samples")
    lamp, lamp_y, _ = change(original[permitted], physical[permitted])
    grade, grade_y, grade_rgb = change(original[permitted], edited[permitted])
    first, second = np.median(lamp, axis=0), np.median(grade, axis=0)
    norm1, norm2 = map(float, (np.linalg.norm(first), np.linalg.norm(second)))
    direction = float(np.dot(first, second) / (norm1 * norm2)) if norm1 and norm2 else None
    ratio = norm1 / norm2 if norm2 else None
    red_blue = float(np.median(grade_rgb[:, 0] - grade_rgb[:, 2]))
    approved = (float(permitted.mean()) >= .95 and norm2 >= 3 and red_blue > 0 and direction is not None
                and direction >= .90 and .75 <= ratio <= 1.25)
    return {"samples": int(permitted.sum()), "fraction": float(permitted.mean()),
            "physical_median_chroma_rgb8": first.tolist(), "edit_median_chroma_rgb8": second.tolist(),
            "physical_norm": norm1, "edit_norm": norm2, "edit_red_blue": red_blue,
            "cosine": direction, "ratio": ratio, "physical_median_luma": float(np.median(lamp_y)),
            "edit_median_luma": float(np.median(grade_y)),
            "paired_chroma_mae": float(np.abs(lamp - grade).mean()),
            "passes": approved}


def draw_swatches(path, colors):
    board = Image.new("RGB", (len(colors) * 136, 110), "#252a33")
    draw = ImageDraw.Draw(board)
    for index, (label, rgb) in enumerate(colors.items()):
        x = 8 + index * 136
        draw.rectangle((x, 12, x+118, 84), fill=tuple(rgb))
        draw.text((x, 90), label, fill="#ffffff")
    board.save(path)


def palette(image):
    return np.rint(np.median(image, axis=0)).astype(int).tolist()


def run(raw, pack, out):
    start = monotonic()
    spectra, source = reflectances(raw)
    weights = responses()
    tables, registry, _ = read_tables(pack)
    background = np.repeat(np.array([[.18], [.40], [.70]]), 33, axis=1)
    base, base_valid = encode(spectra, weights["D65"])
    gray, _ = encode(background, weights["D65"])
    edited = apply_table(base[None], tables["golden-hour"])[0]
    gray_edit = apply_table(gray[None], tables["golden-hour"])[0]
    variants = {}
    colors = {"D65": palette(base), "Fixed edit": palette(edited)}
    for fraction in MIXES:
        matrix = (1 - fraction) * weights["D65"] + fraction * weights["A"]
        warm, warm_valid = encode(spectra, matrix)
        gray_warm, gray_valid = encode(background, matrix)
        label = f"A {fraction:.0%}"
        variants[label] = compare(base, warm, edited, base_valid & warm_valid)
        variants[label]["neutral_controls"] = {
            "original_rgb8": gray.tolist(), "physical_rgb8": gray_warm.tolist(), "edited_rgb8": gray_edit.tolist(),
            "physical_in_gamut": gray_valid.tolist()}
        colors[label] = palette(warm)
    limits = {"exposure": EXPOSURE, "observer": OBSERVER, "wavelengths_nm": list(range(400, 721, 10)),
              "physical_base_valid": int(base_valid.sum()), "recipe": registry["golden-hour"]}
    out.mkdir()
    draw_swatches(out / "swatches.png", colors)
    out_report = {"source": source, "limits": limits, "matches": [name for name, row in variants.items() if row["passes"]],
                  "swatches": colors, "details": variants, "swatch_sha256": digest(out / "swatches.png"),
                  "script_sha256": digest(Path(__file__)),
                  "protocol_sha256": digest(Path(__file__).with_name("uminho-spectral-warmth-protocol.md"))}
    json_to(out / "results.json", out_report)
    if monotonic() - start > 120:
        raise TimeoutError("Spectral control exceeded fixed runtime")
    print(f'{len(variants)} mixtures in {monotonic()-start:.2f}s; matched: {out_report["matches"]}', flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("raw", "pack", "out"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    run(args.raw, args.pack, args.out)
