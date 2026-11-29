"""Test chart-calibrated separation of a local warmth edit after RAW display headroom."""
from argparse import ArgumentParser
import os
from pathlib import Path

import h5py
import numpy as np
from PIL import Image

from probe_arri_shared_look import metrics
from probe_beyond_rgb_chart_anchor import CHARTS, LIGHT, PATCHES, gains_from_chart, linear, patch_points
from probe_beyond_rgb_transfer import XYZ_TO_SRGB
from probe_playraw_flash_room import PP3, RT_CLI, read
from probe_playraw_flash_room_workbench import added_endpoints
from probe_shared_authored_tone_admission import support
from probe_shared_local_warmth import prepare, rectangles
from probe_target_mirror_chroma import checked_json, digest, json_to, panel
from render_rawtherapee_sky_pair import check
from run_positional_warmth_trial import MANIFEST_SHA, ROLES, read_manifest, read_photo
from warm_capture_preflight import RT_PROFILE, RT_RUNTIME


CAMERA = {
    "1": {
        "oppo.h5": "5686157c0d101b00b25774b79fbe4b2b402ae22925fe96ff0e0b9f41de60f00c",
        "oppo_tags.json": "9ac1bf804a0319ad4f2479376415a1d33b2b9004e7bdf5e9681fbbd7e856161e",
    },
    "7": {
        "oppo.h5": "fa5f315c29e51ee0b565aaf2eede17b92d63e0612527d50f1a145a60c67247f6",
        "oppo_tags.json": "492e7087d795f91399a10c1f6fb1317a605951c7324975bb8a7e12f1998f1c8f",
    },
}
RENDER = {
    "1": "37d14a918b580896ed86d0a31a576380cfc185f30814f57ee5fd5e545058b0b2",
    "7": "46bf84d9b4772770843f5405f6a90295d7ced45c8402646926ce9c1f647e22d6",
}
METER_SHA = "3903a49f060cd0580c8dea7a07d86951abf2beab700976daae9c8b195c3a8853"
PURPOSE = ("fixed", "chart")
SCALE = .5


def srgb8(values):
    clipped = np.clip(values, 0, 1)
    encoded = np.where(clipped <= .0031308, 12.92 * clipped, 1.055 * clipped ** (1 / 2.4) - .055)
    return np.rint(encoded * 255).astype(np.uint8)


def camera_to_display(source, light):
    folder = source / f"WHITE_blue-light{light}"
    tag = checked_json(folder / "oppo_tags.json", CAMERA[light]["oppo_tags.json"])
    if int(tag["CalibrationIlluminant1"]) != 21:
        raise ValueError("Expected the fixed D65 matrix")
    matrix = np.fromstring(tag["ColorMatrix1"].strip("[]"), sep=" ").reshape(3, 3)
    original = folder / "oppo.h5"
    if digest(original) != CAMERA[light]["oppo.h5"]:
        raise ValueError("Changed HDF5 camera input")
    with h5py.File(original) as data:
        if data["oppo"].shape != (3072, 4096, 3):
            raise ValueError("Unexpected HDF5 dimensions")
        rgb = data["oppo"][1::4, 1::4]
    values = rgb @ (XYZ_TO_SRGB @ np.linalg.inv(matrix)).T
    old = source / "render-first" / f"light{light}.png"
    if digest(old) != RENDER[light]:
        raise ValueError("Changed original display")
    with Image.open(old) as png:
        if not np.array_equal(np.asarray(png), srgb8(values)):
            raise ValueError("Unscaled pipeline did not reproduce the archived display")
    raw_cut = np.load(old.with_suffix(".gamut.npy"))
    if not np.array_equal(raw_cut, np.any((values < 0) | (values > 1), axis=-1)):
        raise ValueError("Unscaled pipeline did not reproduce the archived gamut")
    dimmed = values * SCALE
    return srgb8(dimmed), matrix, (values, dimmed), {
        "unscaled_range": [float(values.min()), float(values.max())],
        "above_display_white": [float(np.any(x > 1, axis=-1).mean()) for x in (values, dimmed)],
        "below_display_black": float(np.any(dimmed < 0, axis=-1).mean()),
        "rescaled_input": [light, CAMERA[light]["oppo.h5"]],
    }


def chart_report(frames, charts):
    by_role = {role: gains_from_chart(pixels, charts[LIGHT[role]]) for role, pixels in frames.items()}
    stable = {}
    for off, on in (("base", "edited"), ("captured", "captured_edited")):
        chart = charts[LIGHT[off]]
        samples = [patch_points(chart[f"patch_{patch}"]["corners"], frames[off].shape) for patch in PATCHES]
        stable[LIGHT[off]] = all(np.array_equal(frames[off][y, x], frames[on][y, x]) for y, x in samples)
    return dict(readings=by_role, off_on_patch_identity=stable,
                qualified=all(stable.values()) and all(item["gain"] is not None for item in by_role.values()))


def normalized_reference(frames, chart, out, icc):
    reports, corrected = {}, {}
    gains = chart["readings"]
    for arm in PURPOSE:
        reports[arm], corrected[arm] = {}, {}
        for name, pixels in frames.items():
            gain = np.asarray(gains[name if arm == "chart" else "base"]["gain"])
            raw = linear(pixels) * gain
            output = srgb8(raw)
            file = out / f"{arm}-{name}.png"
            Image.fromarray(output).save(file, icc_profile=icc)
            saved, _, receipt = read(file, False)
            if not np.array_equal(saved, output) or receipt["icc_sha256"] != RT_PROFILE:
                raise ValueError("Saved reference did not preserve pixel values or profile")
            reports[arm][name] = dict(gains=gain.tolist(), sha256=digest(file),
                                     positive_out_of_range=float(np.any(raw > 1, axis=-1).mean()),
                                     added_endpoints=added_endpoints(pixels, saved))
            corrected[arm][name] = saved
    for role in ("base", "edited"):
        if reports["fixed"][role]["sha256"] != reports["chart"][role]["sha256"]:
            raise ValueError("The two light-7 anchors must be byte identical")
    panel(out / "reference-comparison.png", {"headroom": frames, **corrected})
    return corrected, reports


def difference(a, b, mask):
    return float(np.abs(a[mask].astype(np.int16) - b[mask]).mean())


def evaluate_reference(raw, images, artifacts, boxes):
    masks = rectangles(images["fixed"]["base"].shape, boxes)
    core = masks.pop("wall_left")
    across_all = tuple(raw.values()) + tuple(pixels for frames in images.values() for pixels in frames.values())
    common = core & np.logical_and.reduce([support(pixels) for pixels in across_all])
    coverage = float(common.sum() / core.sum())
    origin = dict(pixels=int(core.sum()), common_pixels=int(common.sum()), coverage=coverage)
    samples = (("full", core), ("common", common)) if common.any() else (("full", core),)
    details = {}
    for arm, frames in {"headroom": raw, **images}.items():
        off, on = [(frames[first], frames[second]) for first, second in (("base", "captured"), ("edited", "captured_edited"))]
        pairs = (("base", "edited"), ("captured", "captured_edited"))
        shifts = {}
        for first, second in pairs:
            expect_off, expect_on = images["fixed"][first], images["fixed"][second]
            measured = {key: metrics(expect_off, expect_on, frames[first], frames[second], region)
                        for key, region in samples}
            protected = {
                label: float(np.quantile(np.abs(frames[second][mask].astype(np.int16) - frames[first][mask]).mean(axis=-1), .95))
                for label, mask in masks.items()
            }
            shifts[first] = dict(measured=measured, protection=protected)
        details[arm] = dict(across={key: dict(off=difference(*off, region), on=difference(*on, region))
                                    for key, region in samples}, edits=shifts)
    chart = details["chart"]
    fixed = details["fixed"]
    passes = dict(
        common_support=coverage >= .8,
        cross_lamp_both=all(max(row.values()) <= 3 for row in chart["across"].values()),
        improves_lamp_delta=any(chart["across"]["full"][key] < fixed["across"]["full"][key] for key in ("off", "on")),
        clear_fixed_edit=all(row["measured"].get("common", {}).get("original_matches_authored_mae", 0.) >= 3
                             for row in fixed["edits"].values()),
        correct_edits=all(all(value["passed"] for value in row["measured"].values()) for row in chart["edits"].values()),
        stable_protection=all(all(p <= 1.5 for p in row["protection"].values()) for row in chart["edits"].values()),
        within_endpoints=max(row["added_endpoints"] for row in artifacts["chart"].values()) <= .02,
    )
    return dict(by_arm=details, support=origin, gates=passes, qualified=all(passes.values()))


def run(base, out):
    base, out = base.absolute(), out.absolute()
    cli = base / RT_RUNTIME / "rawtherapee-cli.exe"
    if not all(path.as_posix().isascii() for path in (cli, out)):
        raise ValueError("Map the RawTherapee binary and output to ASCII paths")
    check(cli, RT_CLI)
    icc = check(cli.parent / "iccprofiles/output/RTv4_sRGB.icc", RT_PROFILE)
    template = check(base / "playraw-flash-room-intake-v1/martin.pp3", PP3)
    source = base / "beyond-rgb-near-white-v2"
    meter = checked_json(source / "official-first.json", METER_SHA)["scenes"]["WHITE_blue"]["measurements"]
    lux = {light: meter[light]["lux"] for light in CAMERA}
    light_fixture = dict(readings={light: meter[light] for light in CAMERA},
                         ratio=lux["1"] / lux["7"], xy_distance=float(np.linalg.norm(np.subtract(meter["1"]["xy"], meter["7"]["xy"]))))
    manifest = read_manifest()
    old = {name: read_photo(base, manifest["families"]["beyond_rgb"]["reference"][name], "beyond_rgb") for name in ROLES}
    metadata = "beyond-rgb-near-white-v2/warm-verified-first/results.json"
    geometry = checked_json(base / metadata, manifest["receipts"][metadata])
    charts = {light: checked_json(source / f"WHITE_blue-light{light}/oppo_cc_detection.json", sha)
              for light, sha in CHARTS.items()}
    frames, ranges, matrices, camera = {}, {}, [], {}
    for label, light in (("light-a", "1"), ("light-b", "7")):
        pixels, matrix, ranges[light], camera[light] = camera_to_display(source, light)
        frames[label] = pixels
        matrices.append(matrix)
    if not np.array_equal(*matrices):
        raise ValueError("Two lights were rendered with different matrices")
    out.mkdir()
    directory = out / "headroom"
    env = dict(os.environ, RT_SETTINGS=str(out / "settings"), RT_CACHE=str(out / "cache"), OMP_NUM_THREADS="1")
    grade = prepare(cli, template, icc, env, directory, frames, geometry["boxes"], dict.fromkeys(frames, True))
    core = rectangles(frames["light-a"].shape, geometry["boxes"])["wall_left"]
    for light, (original, reduced) in ranges.items():
        raw_masks = np.stack([np.stack((np.any(values < 0, axis=-1), np.any(values > 1, axis=-1)))
                             for values in (original, reduced)])
        location = out / f"light-{light}-display-range.npy"
        np.save(location, raw_masks)
        camera[light]["range_mask_sha256"] = digest(location)
        patch_counts = {}
        for patch in PATCHES:
            y, x = patch_points(charts[light][f"patch_{patch}"]["corners"], core.shape)
            patch_counts[patch] = raw_masks[:, :, y, x].sum(axis=-1).tolist()
        camera[light]["range_counts"] = dict(chart=patch_counts, wall_left=raw_masks[:, :, core].sum(axis=-1).tolist())
    if grade["profiles"] != geometry["profiles"] or list(grade["extent"]) != geometry["extent"]:
        raise ValueError("Exposure changed the authored warm grade geometry")
    played = {}
    roles = {"base": "light-b-off", "edited": "light-b-on", "captured": "light-a-off", "captured_edited": "light-a-on"}
    for name, prefix in roles.items():
        played[name], _, _ = read(directory / f"{prefix}.png", False)
        if prefix.endswith("-off") and not np.array_equal(played[name], frames[prefix.rsplit("-", 1)[0]]):
            raise ValueError("Authored off state changed the headroom image")
    old_readings, new_readings = chart_report(old, charts), chart_report(played, charts)
    if old_readings["qualified"]:
        raise ValueError("Archived gray card failure unexpectedly disappeared")
    results = dict(manifest=MANIFEST_SHA, chart_identity=CHARTS, camera=camera, exposure=SCALE, geometry=geometry["boxes"], meter=light_fixture,
                   grade=grade, original_display=old_readings, headroom=new_readings)
    json_to(out / "admission.json", results)
    if new_readings["qualified"]:
        corrected, records = normalized_reference(played, new_readings, out, icc)
        assessment = evaluate_reference(played, corrected, records, geometry["boxes"])
        results.update(references=records, reference_score=assessment)
        print(assessment["gates"], flush=True)
    json_to(out / "results.json", results)


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    for name in ("base", "out"):
        ap.add_argument(name, type=Path)
    run(**vars(ap.parse_args()))
