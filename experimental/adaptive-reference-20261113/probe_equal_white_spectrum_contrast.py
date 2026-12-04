"""Build equal-white diagnostic swatches from measured skin reflectance."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import colour
import numpy as np
from scipy.io import loadmat

from probe_global_warm_light_look_overlap import ROLES
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_shared_warm_look_shading_bend import measure
from probe_skin_spectrum_matrix import CQS, CQS_SHA
from probe_skin_spectrum_white import CMF, LIGHTS, RGB_FROM_XYZ, SOURCES, checksum, to_srgb
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, Case, Picture, export_cases, record_routes, research13, stable
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equal-white-spectrum-contrast-protocol.md")
ASSETS = {
    "253": "d00fd8fcc1ba91b2f3bd99d00b9b904f9c8b96d78a11c4b72a267663b8ac46fd",
    "282": "cf7de4c23a977bc5571afa7004f626b25a23962109995afa1d753b01049c5159",
}
BANDS = np.arange(400, 721, 10)
COMPARISONS = ("FL7", "LED-B5")
AREA_SIZES = {"skin": 64, "cqs": 8, "neutral": 8}
TILE = 32
SHAPE = (8, 10)


def at_bands(csv):
    entries = np.loadtxt(csv, delimiter=",", encoding="utf-8-sig")
    index = np.searchsorted(entries[:, 0], BANDS)
    np.testing.assert_array_equal(entries[index, 0], BANDS)
    return entries[index, 1:]


def operators(folder):
    for name in (CMF, LIGHTS["D65"]):
        if checksum(folder / name, "md5") != SOURCES[name]:
            raise ValueError(f"Unexpected CIE source {name}")
    observer = at_bands(folder / CMF)
    lamps = {"D65": at_bands(folder / LIGHTS["D65"])[:, 0]}
    for name in COMPARISONS:
        distribution = colour.SDS_ILLUMINANTS[name]
        lamps[name] = np.interp(BANDS, distribution.wavelengths, distribution.values)
    transforms = {}
    neutral_white = {}
    for name, lamp in lamps.items():
        values = (observer * lamp[:, None]) @ RGB_FROM_XYZ.T
        neutral_white[name] = values.sum(axis=0)
        transforms[name] = .65 * values / neutral_white[name]
        np.testing.assert_allclose(transforms[name].sum(axis=0), .65, atol=1e-12, rtol=0)
    return transforms, dict(wavelengths=BANDS.tolist(), relative_spd={key: value.tolist() for key, value in lamps.items()},
                            raw_white_direction={key: (v / v[1]).tolist() for key, v in neutral_white.items()})


def supported(spectra, transforms):
    return np.logical_and.reduce([np.all((color >= .002) & (color <= .98), axis=-1)
                                  for color in (spectra @ model for model in transforms.values())])


def read_skin(path, stamp, transforms):
    if digest(path) != stamp:
        raise ValueError("Unexpected public reflectance matrix")
    scan = loadmat(path, variable_names=["datao"])["datao"]
    h, w, bands = scan.shape
    if bands != len(BANDS):
        raise ValueError("Wrong hyperspectral dimension")
    # Downsample to reflectance block averages, discard all image geometry before writing.
    blocks = scan[:h // 8 * 8, :w // 8 * 8].reshape(h//8, 8, w//8, 8, bands)
    valid = np.isfinite(blocks) & (blocks > 0) & (blocks <= 1)
    mean = blocks.mean(axis=(1, 3))[np.all(valid, axis=(1, 3, 4))]
    values = mean @ transforms["D65"]
    reference = to_srgb(values).astype(np.int16)
    chroma = (reference[:, 0] - reference[:, 1] >= 4) & (reference[:, 1] - reference[:, 2] >= 1)
    exposure = (reference[:, 0] >= 48) & (reference[:, 0] <= 232)
    good = supported(mean, transforms) & chroma & exposure
    filtered = mean[good]
    luma = values[good] @ np.array((.2126, .7152, .0722))
    if len(filtered) < AREA_SIZES["skin"]:
        raise ValueError("Insufficient eligible patches for this source")
    ordered = np.argsort(luma, kind="stable")
    ranks = np.rint(np.linspace(0, len(ordered)-1, AREA_SIZES["skin"])).astype(np.intp)
    return filtered[ordered[ranks]], {"shape": [h, w, bands], "valid_blocks": len(mean), "eligible_blocks": len(filtered)}


def make_swatches(base, intake, out, transforms, warm):
    cie = base / "skin-spectra-input" / CQS
    if digest(cie) != CQS_SHA:
        raise ValueError("Changed measured colour swatches")
    samples = at_bands(cie).T
    cqs = samples[supported(samples, transforms)][:AREA_SIZES["cqs"]]
    if len(cqs) != AREA_SIZES["cqs"]:
        raise ValueError("Too few CQS controls")
    neutral = np.broadcast_to(np.linspace(.10, .82, AREA_SIZES["neutral"])[:, None], (AREA_SIZES["neutral"], len(BANDS)))
    labels = np.repeat(list(AREA_SIZES), list(AREA_SIZES.values()))
    material = {}
    for identifier, stamp in ASSETS.items():
        skin, reading = read_skin(intake / f"{identifier}_reflectance.mat", stamp, transforms)
        spectra = np.concatenate((skin, cqs, neutral))
        permutation = np.random.default_rng(int(identifier)).permutation(len(spectra))
        areas = {name: (labels[permutation].reshape(SHAPE) == name).repeat(TILE, axis=0).repeat(TILE, axis=1)
                 for name in AREA_SIZES}
        areas["whole"] = np.ones(tuple(value*TILE for value in SHAPE), dtype=bool)
        frames, pointers = {}, {}
        folder = out / "inputs" / identifier
        folder.mkdir(parents=True)
        for lamp, model in transforms.items():
            shades = to_srgb(spectra[permutation] @ model).reshape(*SHAPE, 3)
            image = shades.repeat(TILE, axis=0).repeat(TILE, axis=1)
            for phase, rgb in (("off", image), ("on", apply_table(image, warm))):
                role = f"{lamp}-{phase}"
                path = folder / f"{role}.png"
                pointers[role] = Picture(path, save(path, rgb))
                frames[role] = rgb
        for lamp in COMPARISONS:
            np.testing.assert_array_equal(frames[f"{lamp}-off"][areas["neutral"]], frames["D65-off"][areas["neutral"]])
        material[identifier] = frames, pointers, reading, areas
    return material


def transfer_reports(out, cases, material, receipts):
    results, boards = {}, {}
    for name, (_, _, _, areas) in material.items():
        own_frames, _, reading, _ = material[name]
        results[name] = dict(reading=reading, viewpoints={})
        original, expected = (own_frames[f"D65-{phase}"] for phase in ("off", "on"))
        for lamp in COMPARISONS:
            label = f"{name}/{lamp}"
            source_delta = np.abs(own_frames[f"{lamp}-off"].astype(np.int16) - original)
            effect = {area: float(source_delta[mask].mean()) for area, mask in areas.items()}
            verdicts, boards[label] = {}, {}
            boards[label] = {"ideal": {"target": original, "known warm": expected, "computed equal-white shift": own_frames[f"{lamp}-off"]}}
            for engine, receipt in receipts.items():
                outputs = receipt["outputs"][label]
                target_key = receipt["targets"][label]
                identity = checked_rgb(out / engine / f"identity-{target_key}.png", receipt["identities"][target_key])
                np.testing.assert_array_equal(identity, original)
                rendered = {role: checked_rgb(out / engine / "cases" / label / f"{role}.png", row["output"])
                            for role, row in outputs.items()}
                verdicts[engine] = measure(original, expected, rendered, areas)
                boards[label][engine] = rendered
                if engine == "13":
                    half = {role: finish_spatial(original, rgb, .5) for role, rgb in rendered.items()}
                    verdicts["13-half"] = measure(original, expected, half, areas)
            for role, item in cases[label].references.items():
                boards[label].setdefault("same donor", {})[role] = checked_rgb(item.path, item.sha256)
            folder = out / "compare" / label
            folder.mkdir(parents=True)
            results[name]["viewpoints"][lamp] = {"measured_rgb8_delta": effect, "comparison": verdicts,
                                                "board": panel(folder / "compare.png", boards[label])}
    return results


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def run(base, out, reverse):
    started = monotonic()
    out.mkdir()
    transforms, calibration = operators(base / "skin-spectra-input")
    work = base / "uminho-reflectance-20261205"
    warm = read_tables(base / "openstill-look-intake-source")[0]["golden-hour"]
    materials = make_swatches(base, work, out, transforms, warm)
    identities = sorted(materials, reverse=reverse)
    cases = {}
    for target, ref in zip(identities, reversed(identities), strict=True):
        _, pics, _, _ = materials[ref]
        sample = materials[target][1]["D65-off"]
        for lamp in COMPARISONS:
            references = {role: pics[f"{lamp if role.startswith('captured') else 'D65'}-{role.split('-')[1]}"]
                          for role in ROLES}
            cases[f"{target}/{lamp}"] = Case(sample, references, {})
    receipts = {}
    for engine, factory in (("1.3", stable), ("13", research13)):
        with serving(factory(out / f"session-{engine}")) as server:
            receipts[engine] = export_cases(server, out / engine, cases)
            record_routes(server.store.root, receipts[engine])
    scores = transfer_reports(out, cases, materials, receipts)
    physical = all(any(row["measured_rgb8_delta"]["skin"] > 3 for row in data["viewpoints"].values())
                   for data in scores.values())
    write_json(out / "results.json", dict(protocol=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                                         script=digest(Path(__file__)), archive=ASSETS, model=CHECKPOINT,
                                         light=calibration, results=scores, exports=receipts,
                                         both_subjects_have_visible_shift=physical))
    print(f"Strong equal-white condition: {physical}; {monotonic()-started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
