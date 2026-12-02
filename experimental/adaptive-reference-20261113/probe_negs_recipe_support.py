"""Check a native film recipe bridge and replace only the paired samples for replay."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms
import PyOpenColorIO as ocio

from probe_arri_paired_coverage import estimate, mapping
from probe_negs_same_exposure import PAIRS, STRENGTH, failures, measure, write_json
from probe_target_mirror_chroma import digest, panel
from spatial_render import finish_spatial


ROLES = ("before", "after")
CHART_GATE = (1.0, 2.0)


def rgb(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def rgb_srgb(path):
    with Image.open(path) as image:
        source = ImageCms.ImageCmsProfile(BytesIO(image.info["icc_profile"]))
        return np.array(ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"), outputMode="RGB"))


def prepare_chart(output):
    output.mkdir()
    axis = np.rint(np.linspace(0, 255, 8)).astype(np.uint8)
    colors = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(16, 32, 3)
    chart = output / "chart.png"
    Image.fromarray(colors.repeat(16, axis=0).repeat(16, axis=1)).save(chart)
    write_json(output / "catalog.json", {"samples": [
        dict(id="chart", source="generated-srgb-chart", width=512, height=256,
             bytes=chart.stat().st_size, sha256=digest(chart)),
    ]})


def checked_lut(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if "LUT_3D_SIZE 33" not in lines or "DOMAIN_MIN 0.0 0.0 0.0" not in lines or "DOMAIN_MAX 1.0 1.0 1.0" not in lines:
        raise ValueError(f"Unexpected LUT declarations: {path}")
    color_lines = [line for line in lines if line and line.split(maxsplit=1)[0].replace(".", "", 1).lstrip("-").isdigit()]
    table = np.loadtxt(color_lines)
    if table.shape != (33 ** 3, 3) or not np.isfinite(table).all():
        raise ValueError(f"Unexpected LUT rows: {path}")
    return table


def verify_exposure(exported, *, manual, raw):
    path = exported / "render-receipt.json"
    receipt = json.loads(path.read_bytes())
    for name, row in receipt["files"].items():
        if not name.endswith(".jpg"):
            continue
        states = {}
        for item in row["settings"]:
            label = item["nearby"] or item["label"] or ""
            if label.startswith("Auto exposure"):
                states["auto"] = item["checked"]
            elif label == "Match camera brightness":
                states["match"] = item["checked"]
            elif label == "Exposure (EV)":
                states["ev"] = float(item["value"])
        if states != {"auto": not manual, "match": raw and not manual, "ev": 0.0}:
            raise ValueError(f"Unverified exposure strategy: {name}: {states}")
        if row["settings"] != row["settingsReverse"]:
            raise ValueError(f"Exposure controls changed across repetitions: {name}")
        for rep in ("a", "b"):
            if digest(exported / rep / name) != row["sha256"]:
                raise ValueError(f"Export hash changed: {name}")
    return receipt, digest(path)


def verify_bound_inputs(photos, exports, baseline, frozen_zones):
    fixed, fixed_hash = verify_exposure(exports, manual=True, raw=True)
    automatic, auto_hash = verify_exposure(baseline, manual=False, raw=True)
    if fixed["identities"] != automatic["identities"]:
        raise ValueError("The two exposure arms use different source exposures")
    workbench = json.loads((photos / "results.json").read_bytes())
    for name, _ in PAIRS:
        for role in ROLES:
            f = f"{name}-{role}"
            result = workbench["inputs"][name][role]
            if (result["jpeg_sha256"] != fixed["files"][f"{f}.jpg"]["sha256"]
                    or result["source_dng"] != fixed["identities"][name]["sha256"]
                    or result["png_sha256"] != digest(photos / "inputs" / f"{f}.png")):
                raise ValueError(f"Unbound fixed-exposure input: {f}")
        if digest(photos / f"areas-{name}.npz") != digest(frozen_zones / f"areas-{name}.npz"):
            raise ValueError(f"Score region differs from the frozen copy: {name}")
    return workbench, dict(fixed_photo_receipt_sha256=fixed_hash, auto_photo_receipt_sha256=auto_hash)

def inspect_chart(source, exported, *, manual):
    receipt, receipt_hash = verify_exposure(exported, manual=manual, raw=False)
    if digest(source) != receipt["identities"]["chart"]["sha256"]:
        raise ValueError("Synthetic chart identity differs")
    input_colors = rgb(source).reshape(16, 16, 32, 16, 3)[:, 8, :, 8]
    results, tables = {}, []
    for role in ROLES:
        for ext in ("jpg", "cube"):
            name = f"chart-{role}.{ext}"
            row = receipt["files"][name]
            if any(digest(exported / rep / name) != row["sha256"] for rep in ("a", "b")):
                raise ValueError(f"Chart export changed: {name}")
        lut = exported / "a" / f"chart-{role}.cube"
        tables.append(checked_lut(lut))
        cpu = ocio.Config.CreateRaw().getProcessor(ocio.FileTransform(
            src=str(lut.absolute()), interpolation=ocio.INTERP_TETRAHEDRAL,
        )).getDefaultCPUProcessor()
        prediction = np.ascontiguousarray(input_colors, dtype=np.float32) / 255
        cpu.applyRGB(prediction)
        rendered = rgb_srgb(exported / "a" / f"chart-{role}.jpg").reshape(16, 16, 32, 16, 3)
        expected = np.median(rendered[:, 4:12, :, 4:12], axis=(1, 3))
        error = np.abs(np.rint(prediction * 255) - expected)
        results[role] = dict(mae=float(error.mean()), p95=float(np.quantile(error, .95)),
                             max=float(error.max()), lut_sha256=digest(lut))
    passed = all(v["mae"] <= CHART_GATE[0] and v["p95"] <= CHART_GATE[1] for v in results.values())
    return dict(passed=passed, measurements=results, receipt_sha256=receipt_hash), tables


def run(chart, auto, manual, photos, exports, baseline, frozen_zones, output, reverse):
    started = monotonic()
    output.mkdir()
    prior, _ = inspect_chart(chart, auto, manual=False)
    bridge, tables = inspect_chart(chart, manual, manual=True)
    if not bridge["passed"]:
        write_json(output / "results.json", dict(auto_chart=prior, manual_chart=bridge, cases={}))
        return
    existing, identities = verify_bound_inputs(photos, exports, baseline, frozen_zones)
    calibrated = mapping(*(np.rint(np.clip(table, 0, 1) * 255).astype(np.uint8) for table in tables))
    fitted, frames, boards = {}, {}, {}
    for donor, target in reversed(PAIRS) if reverse else PAIRS:
        original = rgb(photos / "inputs" / f"{target}-before.png")
        before, after = [rgb(photos / "inputs" / f"{donor}-{role}.png") for role in ROLES]
        y, x = np.indices(before.shape[:2])
        sampled = (x // 16 + y // 16) % 2 == 0
        from_photo = mapping(before[sampled], after[sampled])
        frames[target] = {}
        for arm, (colors, delta) in (("reference", from_photo), ("recipe", calibrated)):
            graded, distance = estimate(colors, delta, original)
            actual = finish_spatial(original, graded, STRENGTH)
            file = output / f"{target}-{arm}.png"
            Image.fromarray(actual).save(file)
            frames[target][arm] = dict(sha256=digest(file), distance=distance, samples=len(colors))
    write_json(output / "render-receipt.json", {target: {
        arm: {key: value for key, value in row.items() if key != "distance"}
        for arm, row in frames[target].items()} for _, target in PAIRS})
    for donor, target in PAIRS:
        original = rgb(photos / "inputs" / f"{target}-before.png")
        expected = rgb(photos / f"expected-{target}.png")
        graded = rgb(photos / "inputs" / f"{target}-after.png")
        np.testing.assert_array_equal(expected, finish_spatial(original, graded, STRENGTH))
        with np.load(photos / f"areas-{target}.npz") as z:
            masks = {name: z[name] for name in z}
        measures = {}
        tiles = {"13": rgb(photos / "13" / "cases" / target / "after.png"), "expected": expected}
        scores = existing["results"][target]["scores"]
        for arm in ("reference", "recipe"):
            sample = frames[target][arm]
            rendered = rgb(output / f"{target}-{arm}.png")
            tiles[arm] = rendered
            details = {name: measure(rendered, original, expected, mask) for name, mask in masks.items()}
            measures[arm] = dict(samples=sample["samples"], scores=details, sha256=sample["sha256"],
                                 failed_checks=failures({**scores, "replay": details}), distances={
                                      name: float(np.median(sample["distance"][mask])) for name, mask in masks.items()})
        boards[target] = tiles
        fitted[target] = dict(reference=donor, arms=measures)
    eye = fitted["DSC_2498"]["arms"]
    prior_pale, recipe_pale = (eye[arm]["scores"]["pale"] for arm in ("reference", "recipe"))
    amplitude = recipe_pale.get("projection")
    supports_pale = (prior_pale["available"] and recipe_pale["available"] and amplitude is not None
                     and .75 <= amplitude <= 1.25 and recipe_pale["mae"] <= 3
                     and prior_pale["mae"] - recipe_pale["mae"] >= .5)
    passed = sum(not case["arms"]["recipe"]["failed_checks"] for case in fitted.values())
    write_json(output / "results.json", dict(auto_chart=prior, manual_chart=bridge, cases=fitted,
               complete_passes=passed, pale_requirement=supports_pale, proceed=passed >= 2 and supports_pale,
               validated_inputs=identities,
               comparison_sha256=panel(output / "comparison.png", boards),
               render_receipt_sha256=digest(output / "render-receipt.json")))
    print(f"{len(fitted)} pictures compared, {passed} passed, {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prepare-chart", action="store_true")
    parser.add_argument("--chart", type=Path)
    parser.add_argument("--auto", type=Path)
    parser.add_argument("--manual", type=Path)
    parser.add_argument("--photos", type=Path)
    parser.add_argument("--portrait-exports", type=Path)
    parser.add_argument("--baseline-exports", type=Path)
    parser.add_argument("--frozen-zones", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.prepare_chart:
        prepare_chart(args.output)
    elif all((args.chart, args.auto, args.manual, args.photos, args.portrait_exports,
              args.baseline_exports, args.frozen_zones)):
        run(args.chart, args.auto, args.manual, args.photos, args.portrait_exports,
            args.baseline_exports, args.frozen_zones, args.output, args.reverse)
    else:
        parser.error("Provide the chart, both chart exports, portrait and baseline exports, and frozen score regions")
