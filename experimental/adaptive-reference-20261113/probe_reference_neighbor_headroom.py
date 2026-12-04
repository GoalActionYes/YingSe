
"""Test local highlight reconstruction before reference analysis in 13."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
import torch

from probe_commons_authored_portrait_replay import pixels
from probe_gros_local_editor_channel import serving
from probe_lumiere_display_headroom import read_asset, signed_srgb
from probe_lumiere_exposure_coverage import BASE_SHA, fixed_json
from probe_lumiere_grain_color_bound import image, read_receipt
from probe_lumiere_portrait_stocks import REGIONS, STATES, text_digest
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import json_to, panel
from probe_warmth_development_workbench import STRENGTH, Case, Picture, export_cases, read_export
from spatial_render import SpatialEngine, finish_spatial, validate_rgb
from spatial_workbench import make_spatial_workbench


PROTOCOL = Path(__file__).with_name("reference-neighbor-headroom-protocol.md")


def linear_rgb(rgb):
    channel = rgb.astype(np.float32) / 255
    return np.where(channel <= .04045, channel / 12.92, ((channel + .055) / 1.055) ** 2.4)


def ratios(rgb):
    total = rgb.sum(axis=-1, keepdims=True)
    return np.divide(rgb, total, out=np.zeros_like(rgb), where=total > 0)


def reconstruct(rgb):
    validate_rgb(rgb)
    clipped = rgb >= 254
    eligible = (clipped.sum(axis=-1) == 1) & (rgb >= 4).all(axis=-1)
    if not eligible.any():
        return rgb, eligible, None
    lum = linear_rgb(rgb)
    bright = (lum @ np.array([.2126, .7152, .0722], dtype=np.float32)) >= .30
    eligible &= bright
    source = ((rgb >= 4) & (rgb <= 249)).all(axis=-1) & bright
    if not eligible.any() or not source.any():
        return rgb, np.zeros(eligible.shape, bool), None
    radius = max(1, round(.02 * min(rgb.shape[:2])))
    diameter = 2 * radius + 1
    window = (diameter, diameter)
    support = cv2.boxFilter(source.astype(np.float32), -1, window, normalize=False)
    available = (support >= max(8, int(np.ceil(.05 * diameter**2)))) & eligible
    if not available.any():
        return rgb, available, None
    local = cv2.boxFilter(ratios(lum) * source[..., None], -1, window, normalize=False)[available]
    chroma = local / support[available, None]
    measured, flags = lum[available], clipped[available]
    kept = ~flags
    denom = (chroma**2 * kept).sum(axis=-1)
    scale = np.divide((measured * chroma * kept).sum(axis=-1), denom,
                      out=np.zeros_like(denom), where=denom > 0)
    extrapolated = chroma * scale[:, None]
    estimated = extrapolated[flags]
    error = (np.abs(extrapolated - measured) * kept).max(axis=-1)
    valid = (estimated >= 1.004) & (estimated <= 1.5) & (error <= .025)
    selected = available.copy()
    selected[available] = valid
    chosen = extrapolated[valid]
    if not len(chosen):
        return rgb, selected, None
    normalized = chosen / chosen.max(axis=-1, keepdims=True)
    restored = rgb.copy()
    restored[selected] = np.rint(np.clip(signed_srgb(normalized), 0, 1) * 255).astype(np.uint8)
    return restored, selected, chosen


class NeighborHeadroomEngine(SpatialEngine):
    def prepare(self, target, reference):
        restored, selected, _ = reconstruct(reference)
        prepared = super().prepare(target, restored)
        prepared.diagnostics["neighbor_highlight_pixels"] = int(selected.sum())
        return prepared


def neighbor_headroom_workbench(root):
    engine = NeighborHeadroomEngine("multiref-v1")
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    tag = server.store.engine_tag.encode("ascii") + Path(__file__).read_bytes()
    server.store.engine_tag = sha256(tag).hexdigest()
    return server


def diagnostics(native, float_dir, out):
    ordinary, pre = [read_receipt(p) for p in (native, float_dir)]
    boxes = json.loads(REGIONS.read_bytes())
    stats = {}
    for name in sorted(ordinary["photos"]):
        rgb = image(native, name, "clean", ordinary)
        expected = read_asset(float_dir, pre["photos"][name]["clean"], "pre_display")
        restored, mask, raw = reconstruct(rgb)
        np.testing.assert_array_equal(restored[~mask], rgb[~mask])
        use = ((expected < 0) | (expected > 1)).any(axis=-1)
        coverage = {"total": int(mask.sum()), "out_of_gamut": int((mask & use).sum()),
                    "absolute_reference_out_of_gamut": int(use.sum())}
        (x0, y0, x1, y1), = boxes[name]["light_material"]
        selection = mask[y0:y1, x0:x1]
        coverage.update({"light_material_selected": int(selection.sum()), "light_material_pixels": int(selection.size)})
        if raw is not None:
            actual = ratios(expected[mask])
            original = ratios(linear_rgb(rgb[mask]))
            predicted = ratios(raw)
            coverage["original_ratio_mae"] = float(np.abs(original - actual).mean())
            coverage["estimated_ratio_mae"] = float(np.abs(predicted - actual).mean())
        stats[name] = coverage
    json_to(out / "reconstruction.json", stats)


def run(base, first_result, float_dir, pictures_root, out, reverse):
    torch.set_num_threads(4)
    parent = fixed_json(first_result / "results.json", BASE_SHA)
    images = parent["inputs"]["images"]
    names = sorted(images, reverse=reverse)
    phases = STATES[::-1] if reverse else STATES
    cases = {}
    for target, reference in zip(names, reversed(names), strict=True):
        cases[target] = Case(Picture(pictures_root / f"{target}-clean.png", images[target]["clean"]),
                             {key: Picture(pictures_root / f"{reference}-{key}.png", images[reference][key])
                              for key in phases}, {})
    out.mkdir()
    destination = out / "candidate"
    with serving(neighbor_headroom_workbench(destination)) as server:
        exports = export_cases(server, destination, cases)
    json_to(out / "exports.json", exports)
    diagnostics(base, float_dir, out)
    bounds = json.loads(REGIONS.read_bytes())
    records, boards = {}, {}
    for target, reference in zip(names, reversed(names), strict=True):
        original = pixels(cases[target].target)
        areas = areas_for(original, bounds[target])
        sha = cases[target].target.sha256
        identity = destination / f"identity-{sha}.png"
        np.testing.assert_array_equal(read_export(identity, exports["identities"][sha], original.shape), original)
        outputs = {phase: read_export(destination / "cases" / target / f"{phase}.png",
                                      exports["outputs"][target][phase]["output"], original.shape) for phase in phases}
        for phase in phases:
            label = f"{target}-from-{reference}-{phase}"
            row = parent["states"][label]
            expected = pixels(Picture(pictures_root / f"{target}-{phase}.png", images[target][phase]))
            desired = finish_spatial(original, expected, STRENGTH)
            candidate = outputs[phase]
            absolute = {zone: measure(candidate, original, desired, m) for zone, m in areas.items()}
            response = ({zone: measure(candidate, original, desired, m, outputs["clean"]) for zone, m in areas.items()}
                        if phase != "clean" else None)
            passed = passed_image(absolute) and (response is None or passed_image(response))
            prior = first_result / "13" / "cases" / target / f"{phase}.png"
            stable = pixels(Picture(prior, parent_hash(first_result, target, phase)))
            boards[label] = {"original": original, "reference": pixels(cases[target].references[phase]),
                             "13": stable, "neighbor": candidate, "expected": desired}
            records[label] = {"old": row["absolute"]["13"], "old_pass": row["passes"]["13"],
                              "candidate": absolute, "response": response, "pass": passed}
    json_to(out / "results.json", {"parent": BASE_SHA, "cases": dict(sorted(records.items())),
                                  "panel_sha256": panel(out / "compare.png", dict(sorted(boards.items()))),
                                  "protocol_sha256": text_digest(PROTOCOL),
                                  "reconstruction": json.loads((out / "reconstruction.json").read_bytes())})


def parent_hash(root, target, phase):
    receipt = json.loads((root / "exports.json").read_bytes())["13"]
    return receipt["outputs"][target][phase]["output"]


def main():
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "first_result", "float_dir", "pictures_root", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.first_result, args.float_dir, args.pictures_root, args.out, args.reverse)


if __name__ == "__main__":
    main()
