"""Use target chroma to reweight spatial interpolation of the frozen 13-series grid."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch
import torch.nn.functional as F

from probe_grade_drift_removal import CHANNELS, evaluate
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_portrait_published_edits import source_areas
from probe_portrait_white_balance_choice import common_interior
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, input_cases, read_export, suite_checks
from probe_xy_grid_chroma import ARCHIVES, LUMA, PILOTS, REGION_FILE, chroma, recolor, warmth_readout
from run_positional_warmth_trial import read_manifest
from spatial_render import SpatialEngine, coordinates, finite_output, finish_spatial


CHROMA_SCALE = .10
BUDGET = 300


def chroma_coordinates(rgb):
    return rgb[:, (0, 2)] - rgb[:, 1:2]


def indices(coordinate, size):
    position = ((coordinate + 1) * size / 2 - .5).clamp(0, size - 1)
    first = position.floor().long()
    return first, (first + 1).clamp(max=size - 1), position - first


def slice_grid(grid, coords, pixels=None, prototypes=None):
    volume = grid[0]
    nz, ny, nx = volume.shape[-3:]
    x0, x1, fx = indices(coords[..., 0], nx)
    y0, y1, fy = indices(coords[..., 1], ny)
    z0, z1, fz = indices(coords[..., 2], nz)
    combined, total = 0, 0
    for y, wy in ((y0, 1 - fy), (y1, fy)):
        for x, wx in ((x0, 1 - fx), (x1, fx)):
            weight = wx * wy
            if pixels is not None:
                distance = (pixels - prototypes[:, y, x]).square().sum(dim=0)
                weight = weight / (1 + distance / CHROMA_SCALE**2)
            coefficient = torch.lerp(volume[:, z0, y, x], volume[:, z1, y, x], fz)
            combined = combined + weight * coefficient
            total = total + weight
    return (combined / total)[None]


def validate_sampler():
    grid = torch.rand((1, 13, 8, 4, 5), generator=torch.Generator().manual_seed(91))
    coords = torch.rand((3, 7, 3), generator=torch.Generator().manual_seed(13)) * 2.2 - 1.1
    expected = F.grid_sample(grid, coords[None, None], mode="bilinear", padding_mode="border",
                             align_corners=False).squeeze(2)
    torch.testing.assert_close(slice_grid(grid, coords), expected, atol=2e-6, rtol=0)
    pixel_chroma = torch.ones(2, 3, 7)
    prototypes = torch.zeros(2, 4, 5)
    constant = torch.full_like(grid, .5)
    torch.testing.assert_close(slice_grid(constant, coords, pixel_chroma, prototypes),
                               torch.full_like(expected, .5), atol=1e-7, rtol=0)
    torch.testing.assert_close(slice_grid(grid, coords, pixel_chroma, prototypes), expected, atol=2e-6, rtol=0)
    point = torch.zeros(1, 1, 3)
    small_grid = torch.tensor([[[[[0., 1.]]]]])
    colors = torch.tensor([[[0., 1.]], [[0., 0.]]])
    left_pixel = torch.zeros((2, 1, 1))
    mixed = slice_grid(small_grid, point).item()
    biased = slice_grid(small_grid, point, left_pixel, colors).item()
    if mixed != .5 or not 0 < biased < .01:
        raise ValueError("Color-similar grid location should receive greater weight")


@torch.inference_mode()
def color_slice(prepared, rgb):
    height, width = rgb.shape[:2]
    tensor = prepared.engine.tensor(rgb)
    model = prepared.engine.model
    prototypes = F.adaptive_avg_pool2d(chroma_coordinates(tensor), prepared.grid.shape[-2:])[0]
    output = torch.empty((height, width, 3), dtype=torch.uint8, device=tensor.device)
    weights = F.softmax(model.sampler.L_weights, dim=1)
    for start in range(0, height, 128):
        stop = min(start + 128, height)
        band = tensor[:, :, start:stop]
        depth = (model.sampler.pre_guide(band) * weights).sum(1)
        finite_output(depth, (1, stop - start, width))
        coords = coordinates(width, height, start, stop, depth)[0, 0]
        coefficients = slice_grid(prepared.grid, coords, chroma_coordinates(band)[0], prototypes)
        raw = finite_output(model.apply_coeffs(coefficients, band), band.shape)
        output[start:stop] = raw[0].clamp(0, 1).mul(255).round().to(torch.uint8).permute(1, 2, 0)
    return output.cpu().numpy()


def predict(engine, original, reference, old):
    if np.array_equal(original, reference):
        np.testing.assert_array_equal(old, original)
        return original.copy(), {"identity": True}
    prepared = engine.prepare(original, reference)
    default = finish_spatial(original, prepared.apply(original), STRENGTH)
    if not np.array_equal(default, old):
        raise ValueError("Default 13-series export does not match the frozen workbench")
    rgb = finish_spatial(original, color_slice(prepared, original), STRENGTH)
    return recolor(old, rgb)


def render_group(engine, case, key, envelope, receipt, folder, deadline):
    original = checked_rgb(case.target.path, case.target.sha256)
    if receipt["targets"][key] != case.target.sha256:
        raise ValueError(f"Target identity differs: {key}")
    folder.mkdir(parents=True)
    records = {}
    for tag, ref in case.references.items():
        if monotonic() > deadline:
            raise TimeoutError("Frozen rendering budget exceeded")
        row = receipt["outputs"][key][tag]
        if row["reference"] != ref.sha256 or row["analysis"]["method"] != "grid":
            raise ValueError(f"Reference identity or default route differs: {key}/{tag}")
        original_png = envelope / "13" / "cases" / key / f"{tag}.png"
        baseline = read_export(original_png, row["output"], original.shape)
        reference = checked_rgb(ref.path, ref.sha256)
        new, notes = predict(engine, original, reference, baseline)
        half = finish_spatial(original, baseline, .5)
        records[tag] = {"baseline": row["output"], "candidate": save(folder / f"{tag}.png", new),
                        "half": save(folder / f"{tag}-half.png", half), "diagnostics": notes}
    return records


def read_group(case, key, envelope, folder, records):
    original = checked_rgb(case.target.path, case.target.sha256)
    values = {"baseline": {}, "candidate": {}, "half": {}}
    for tag, row in records.items():
        for label, path in (
            ("baseline", envelope / "13" / "cases" / key / f"{tag}.png"),
            ("candidate", folder / f"{tag}.png"), ("half", folder / f"{tag}-half.png"),
        ):
            values[label][tag] = read_export(path, row[label], original.shape)
    return original, values


def real_lamp(values, original, areas):
    rows = {}
    for arm, outputs in values.items():
        cold, warm = outputs["cold-off"], outputs["warm-off"]
        delta = np.subtract(warm, cold, dtype=np.int16)
        change = np.abs(chroma(delta, delta @ LUMA)).mean(axis=-1)
        rows[arm] = {zone: {"switch": float(change[area].mean()),
                            "cold": float(np.abs(np.subtract(cold[area], original[area], dtype=np.int16)).mean()),
                            "warm": float(np.abs(np.subtract(warm[area], original[area], dtype=np.int16)).mean())}
                     for zone, area in areas.items() if zone.startswith(("cheek", "screen"))}
    return rows


def author_warmth(values, regions):
    common = common_interior(*(image for arm in ("baseline", "candidate") for image in values[arm].values()))
    fixed = common_interior(*values["baseline"].values())
    stats = {}
    for zone, mask in regions.items():
        if not zone.startswith("cheek"):
            continue
        stats[zone] = {"coverage": float(common[mask].mean()),
                       "shared": {arm: warmth_readout(states, mask & common) for arm, states in values.items()},
                       "fixed": {arm: warmth_readout(states, mask & fixed) for arm, states in values.items()}}
    return stats


def run(base, out):
    validate_sampler()
    torch.set_num_threads(4)
    deadline = monotonic() + BUDGET
    manifest = read_manifest()
    folders = {suite: (base / folder, checked_json(base / folder / "results.json", identity))
               for suite, (folder, identity) in CHANNELS.items()}
    cases = input_cases(base, folders, manifest)
    envelope, receipt_hash, report_hash = ARCHIVES["lamp"]
    envelope = base / envelope
    baseline = checked_json(envelope / "results.json", report_hash)
    receipt = checked_json(envelope / "exports.json", receipt_hash)["13"]
    if STRENGTH != .8 or baseline["strength"] != STRENGTH or baseline["baselines"]["13"] != CHECKPOINT:
        raise ValueError("Frozen workbench identity differs")
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Frozen checkpoint differs")
    out.mkdir()
    records, identities, authors = {}, {}, {}
    for key, case in cases.items():
        records[key] = render_group(engine, case, key, envelope, receipt, out / "workbench" / key, deadline)
        if case.target.sha256 not in identities:
            source = checked_rgb(case.target.path, case.target.sha256)
            old = read_export(envelope / "13" / f"identity-{case.target.sha256}.png",
                              receipt["identities"][case.target.sha256], source.shape)
            same, _ = predict(engine, source, source, old)
            identities[case.target.sha256] = save(out / f"identity-{case.target.sha256}.png", same)
        print(key, flush=True)

    author_folder, author_receipt, author_report = ARCHIVES["authored"]
    author_repo = base / author_folder
    if checked_json(author_repo / "results.json", author_report)["exports"] != author_receipt:
        raise ValueError("Author study receipt mismatch")
    author_input = checked_json(author_repo / "exports.json", author_receipt)["13"]
    for name in ("gros", "linus"):
        target = Picture(author_repo / "inputs" / f"{name}.png", author_input["targets"][name])
        refs = {tag: Picture(author_repo / "inputs" / f"{tag}.png", author_input["outputs"][name][tag]["reference"])
                for tag in ("window", "wall")}
        case = Case(target, refs, {})
        images = render_group(engine, case, name, author_repo, author_input, out / "authored" / name, deadline)
        authors[name] = case, images
    json_to(out / "render-receipt.json", {"workbench": records, "identity": identities,
             "authors": {name: images for name, (_, images) in authors.items()}})

    bounds = frozen_json(REGION_FILE, REGIONS)
    groups, pilots = {}, {}
    for key, case in cases.items():
        folder = out / "workbench" / key
        original, values = read_group(case, key, envelope, folder, records[key])
        score, truth = evaluate(key, base, original, values, manifest, folders)
        if score["baseline"] != baseline["cases"][key]["regions"]["13"]:
            raise ValueError(f"Baseline scoring changed: {key}")
        checks = {arm: suite_checks(key.split("/")[0], rows) for arm, rows in score.items()}
        passed = {arm: all(row.values()) for arm, row in checks.items()}
        old, new = checks["baseline"], checks["candidate"]
        groups[key] = {"passed": passed, "scores": score, "gained": sorted(k for k in old if not old[k] and new[k]),
                       "lost": sorted(k for k in old if old[k] and not new[k])}
        if key in PILOTS:
            areas = areas_and_weight(bounds[key.split("/")[1].split("-from-")[0]], bounds["screen"])[0]
            pilots[key] = real_lamp(values, original, areas)
        if key in {*PILOTS, "wall/mit", "film/01-from-02", "neg/mit-2"}:
            panel(folder / "comparison.png", {"target": {"original": original, "expected": truth}, **values})

    author_stats = {}
    for name, (case, files) in authors.items():
        folder = out / "authored" / name
        original, values = read_group(case, name, author_repo, folder, files)
        zones = areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(original)
        author_stats[name] = author_warmth(values, zones)
        panel(folder / "comparison.png", {"target": {"original": original}, **values})

    comparisons = [(zone, b, pilots[key]["candidate"][zone]) for key in pilots
                   for zone, b in pilots[key]["baseline"].items()]
    warmth = [row for group in author_stats.values() for row in group.values()]
    gates = {
        "cheeks_reduce_25_percent": all(a["switch"] <= .75 * b["switch"] for zone, b, a in comparisons
                                         if zone.startswith("cheek")),
        "no_absolute_drift_above_one": all(a[light] <= b[light] + 1 for _, b, a in comparisons
                                           for light in ("cold", "warm")),
        "warming_retained": len(warmth) == 3 and all(
            row["coverage"] >= .5 and row["shared"]["candidate"]["linear_rb"] > 0
            and row["shared"]["baseline"]["linear_rb"] > 0
            and row["shared"]["candidate"]["rb"] >= row["shared"]["baseline"]["rb"] - 1
            for row in warmth),
        "new_joint_group": any(g["passed"]["candidate"] and not g["passed"]["baseline"]
                               and not g["passed"]["half"] for g in groups.values()),
        "no_lost_check": not any(g["lost"] for g in groups.values()),
    }
    json_to(out / "results.json", {"checkpoint": CHECKPOINT, "strength": STRENGTH, "groups": groups,
             "pilots": pilots, "authored": author_stats, "gates": gates, "scale": CHROMA_SCALE,
             "receipt": digest(out / "render-receipt.json")})
    print(gates, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.base.absolute(), args.output)
