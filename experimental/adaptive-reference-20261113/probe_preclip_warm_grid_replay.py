"""Probe whether 13-series edit changes survive by moving subtraction before clipping."""

from argparse import ArgumentParser
from dataclasses import dataclass
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch
import torch.nn.functional as F

from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_reference_edit_direction_overlap import GROS_EXPORTS, GROS_INPUT, GROS_RESULT
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import SpatialEngine, coordinates, finish_spatial


WARM_RESULT = "dc8b978a58b5f2d16380f3a5bbe5c003c10f163669d9d2ea83fa2adcaf4e951a"
WARM_EXPORT = "a4aa6e75dec62a79555a9da8dbc907d770f907060620977e8ac2f09938b814b2"
PROTOCOL = Path(__file__).with_name("preclip-warm-grid-replay-protocol.md")
STRENGTH = .80
ARMS = ("png_delta", "float_delta", "preclip_delta")


@dataclass(frozen=True)
class Case:
    target: Path
    target_sha: str
    old: Path
    outputs: dict
    reference_sha: dict
    expected: Path
    expected_sha: str
    areas: dict
    source_store: Path


def warm_cases(base):
    root = base / "rawmakase-warm-portrait-workbench-a"
    prepared = base / "rawmakase-warm-portrait-develop-a"
    previous = checked_json(root / "results.json", WARM_RESULT)
    manifest = checked_json(root / "exports.json", WARM_EXPORT)["13"]
    for target, roles in manifest["outputs"].items():
        for role in sorted(key.removesuffix("-off") for key in roles if key.endswith("-off")):
            rows = {phase: roles[f"{role}-{phase}"] for phase in ("off", "on")}
            detail = previous["registered"][target]
            yield f"warm-{target}-from-{role}", Case(
                prepared / f"{target}-off.png", manifest["targets"][target], root / "13/cases" / target,
                {phase: (f"{role}-{phase}.png", row["output"]) for phase, row in rows.items()},
                {phase: row["reference"] for phase, row in rows.items()},
                root / f"{target}-expected.png", detail["expected_sha256"],
                {"bounds": previous["regions"][target]}, root / "13",
            )


def gros_cases(base):
    root = base / "target-lamp-crossed-look-a"
    record = checked_json(root / "inputs.json", GROS_INPUT)["gros"]
    manifest = checked_json(root / "exports.json", GROS_EXPORTS)["outputs"]
    scores = checked_json(root / "results.json", GROS_RESULT)["cases"]
    media = root / "input/gros"
    for target, source in record["target"].items():
        tag = f"gros/{target}"
        for lamp in ("base", "captured"):
            rows = {phase: manifest[tag][f"{lamp}-{phase}"] for phase in ("off", "on")}
            yield f"gros-{target}-from-{lamp}", Case(
                media / f"{target}.png", source["png"], root / "normal/cases" / tag,
                {phase: (f"{lamp}-{phase}.png", row["output"]) for phase, row in rows.items()},
                {phase: row["reference"] for phase, row in rows.items()},
                root / "offline" / tag / "expected.png", scores[tag]["expected"],
                {"masks": record["regions"], "folder": media}, root / "normal/session",
            )


def cache_index(root):
    index = {}
    for file in (root / "mappings").glob("*.json"):
        row = json.loads(file.read_bytes())
        key = (row["identity"]["target"], row["identity"]["reference"])
        index[key] = row
    return index


def load_grid(case, index, phase):
    from hashlib import sha256

    record = index[(case.target_sha, case.reference_sha[phase])]
    diag = record["diagnostics"]
    if diag["engine"] != "spatial" or diag["certified_aligned"]["accepted"]:
        raise ValueError("Expected a native spatial-grid route")
    with np.load(case.source_store / "cache" / (record["cache_key"] + ".npz"), allow_pickle=False) as saved:
        grid = saved["grid"]
    actual = sha256(grid.tobytes()).hexdigest()
    if grid.shape != (1, 13, 8, 16, 16) or grid.dtype != np.float32 or actual != diag["grid_sha256"]:
        raise ValueError("Changed spatial-grid identity")
    return grid, actual


@torch.inference_mode()
def preclip(engine, rgb, grids):
    target = engine.tensor(rgb)
    height, width = rgb.shape[:2]
    model = engine.model
    supported = [torch.from_numpy(grid).to(engine.device) for grid in grids]
    weights = F.softmax(model.sampler.L_weights, dim=1)
    latent = [np.empty(rgb.shape, np.float32) for _ in supported]
    for start in range(0, height, 256):
        stop = min(start + 256, height)
        band = target[:, :, start:stop, :]
        guide = (model.sampler.pre_guide(band) * weights).sum(1)
        coords = coordinates(width, height, start, stop, guide)
        elements = (stop - start) * width
        color = model.pre_guide(2 * band - 1).flatten(2).permute(0, 2, 1).reshape(elements, 3, 1)
        for grid, output in zip(supported, latent, strict=True):
            fields = F.grid_sample(grid, coords, mode="bilinear", align_corners=False,
                                   padding_mode="border").squeeze(2)
            coefficients = (fields[:, :-1] / fields[:, -1:]).flatten(2).permute(0, 2, 1)
            matrix = coefficients[..., :9].reshape(elements, 3, 3)
            bias = coefficients[..., 9:].reshape(elements, 3, 1)
            raw = torch.bmm(matrix, color) + bias
            output[start:stop] = raw.reshape(stop-start, width, 3).cpu().numpy()
    if not all(np.isfinite(values).all() for values in latent):
        raise ValueError("Nonfinite preclip response")
    return latent


class PostGuide:
    def __init__(self, engine):
        model = engine.model.post_guide
        self.engine = engine
        self.model = model
        self.curves = [model._mono(weights, 0, 1).detach().cpu().numpy()
                       for weights in (model.lut_L, model.lut_Ct, model.lut_Cp)]
        if any(np.any(np.diff(curve) <= 0) for curve in self.curves):
            raise ValueError("Cannot invert a non-monotone post guide")

    def inverse(self, rgb):
        anchors = [np.interp(rgb[..., channel], curve, np.linspace(-1., 1., len(curve)))
                   for channel, curve in enumerate(self.curves)]
        return np.stack(anchors, axis=-1).astype(np.float32)

    @torch.inference_mode()
    def __call__(self, latent):
        result = np.empty_like(latent, dtype=np.float32)
        for start in range(0, len(latent), 256):
            band = latent[start:start+256].clip(-1, 1)
            value = torch.from_numpy(band).to(self.engine.device).permute(2, 0, 1)[None]
            result[start:start+256] = self.model(value)[0].permute(1, 2, 0).cpu().numpy()
        return result


def blend_delta(image, residual, strength=STRENGTH):
    value = image.astype(np.float32) / 255.
    return np.rint(np.clip(value + strength * residual, 0, 1) * 255).astype(np.uint8)


def rebase(image, anchor, response, post):
    return blend_delta(image, post(anchor + response) - post(anchor))


def controls(post):
    amount = np.arange(31, 225, dtype=np.uint8)[None, :, None]
    colors = np.repeat(amount, 3, axis=2)
    normalized = colors.astype(np.float32) / 255
    anchor = post.inverse(normalized)
    back = post(anchor)
    within = np.stack([(normalized[..., c] >= curve[0]) & (normalized[..., c] <= curve[-1])
                       for c, curve in enumerate(post.curves)], axis=-1)
    maximum = float(np.abs(back - normalized)[within].max())
    if maximum > 2e-6:
        raise AssertionError("Post guide round-trip is out of tolerance")
    identity = rebase(colors, anchor, np.zeros_like(anchor), post)
    np.testing.assert_array_equal(identity, colors)
    value = np.full((1, 1, 3), .90, np.float32)
    change = np.full_like(value, .25)
    linear = lambda points: (points.clip(-1, 1) + 1) / 2
    gray = np.full((1, 1, 3), 128, np.uint8)
    post_diff = blend_delta(gray, linear(value + change) - linear(value))
    preclip_diff = rebase(gray, np.zeros_like(value), change, linear)
    assert post_diff[0, 0, 0] == 138 and preclip_diff[0, 0, 0] == 154
    return {"inverse_max_error": maximum, "synthetic_postclip": int(post_diff[0, 0, 0]),
            "synthetic_preclip": int(preclip_diff[0, 0, 0]), "identity": True}


def export_case(engine, post, name, case, index, output):
    original = checked_rgb(case.target, case.target_sha)
    loaded = [load_grid(case, index, phase) for phase in ("off", "on")]
    dark, bright = preclip(engine, original, [row[0] for row in loaded])
    decoded = checked_old(case)
    floats = [post(value) for value in (dark, bright)]
    reproduce = {}
    for phase, values in zip(("off", "on"), floats, strict=True):
        old_rgb8 = np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8)
        error = np.abs(np.subtract(finish_spatial(original, old_rgb8, STRENGTH), decoded[phase], dtype=np.int16))
        reproduce[phase] = {"max": int(error.max()), "mae": float(error.mean())}
        if error.max() > 1 or error.mean() > .001:
            raise AssertionError(f"Failed to reconstruct normal app output for {name}/{phase}")
    rgb8 = np.subtract(decoded["on"], decoded["off"], dtype=np.int16) / np.float32(255)
    anchor = post.inverse(original.astype(np.float32) / 255)
    null = rebase(original, anchor, np.zeros_like(dark), post)
    np.testing.assert_array_equal(null, original)
    frames = {"png_delta": blend_delta(original, rgb8, strength=1.),
              "float_delta": blend_delta(original, floats[1] - floats[0]),
              "preclip_delta": rebase(original, anchor, bright - dark, post)}
    hashes = {arm: save(output / f"{name}-{arm}.png", frame) for arm, frame in frames.items()}
    return {"files": hashes, "grid_off": loaded[0][1], "grid_on": loaded[1][1], "negative_identity": True,
            "reconstruction": reproduce,
            "off_clip_fraction": float(np.mean((dark < -1) | (dark > 1))),
            "on_clip_fraction": float(np.mean((bright < -1) | (bright > 1)))}


def checked_old(case):
    return {phase: checked_rgb(case.old / filename, checksum)
            for phase, (filename, checksum) in case.outputs.items()}


def zones(case, original):
    if "bounds" in case.areas:
        return areas_for(original, case.areas["bounds"])
    result = {}
    for name, checksum in case.areas["masks"].items():
        path = case.areas["folder"] / f"region-{name}.png"
        if digest(path) != checksum:
            raise ValueError(f"Frozen mask changed: {name}")
        with Image.open(path) as image:
            result[name] = np.asarray(image.convert("L")) > 0
    return result


def score_case(name, case, files, output):
    original = checked_rgb(case.target, case.target_sha)
    expected = checked_rgb(case.expected, case.expected_sha)
    regions = zones(case, original)
    frames = {arm: checked_rgb(output / f"{name}-{arm}.png", checksum) for arm, checksum in files.items()}
    old = checked_old(case)
    scores = {arm: {key: measure(frame, original, expected, area) for key, area in regions.items()}
              for arm, frame in {**frames, "13": old["on"], "13_half": finish_spatial(original, old["on"], .5)}.items()}
    passed = {arm: all(detail["available"] and detail["mae"] <= 3 and (
        detail["projection"] is None or .75 <= detail["projection"] <= 1.25
    ) for detail in entries.values()) for arm, entries in scores.items()}
    wins = all(scores["preclip_delta"][zone]["mae"] <= scores[peer][zone]["mae"] - .50
               for zone in ("skin", "light_material") for peer in ARMS[:2]) if name.startswith("warm-") else False
    boards = {"13": old["on"], **frames, "expected": expected}
    return {"scores": scores, "passes": passed, "warm_local_improvement": wins}, boards


def run(base, output, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    engine = SpatialEngine("multiref-v1")
    post = PostGuide(engine)
    technical = controls(post)
    sources = dict((*warm_cases(base), *gros_cases(base)))
    by_store = {folder: cache_index(folder) for folder in {case.source_store for case in sources.values()}}
    output.mkdir()
    names = sorted(sources, reverse=reverse)
    receipts = {name: export_case(engine, post, name, sources[name], by_store[sources[name].source_store], output)
                for name in names}
    json_to(output / "exports.json", dict(sorted(receipts.items())))
    outcomes, boards = {}, {}
    for name in names:
        outcomes[name], boards[name] = score_case(name, sources[name], receipts[name]["files"], output)
        print(name, outcomes[name]["passes"], outcomes[name]["warm_local_improvement"], flush=True)
    board = panel(output / "compare.png", dict(sorted(boards.items())))
    if monotonic() - started > 180.:
        raise TimeoutError("Rebase experiment exceeded its machine budget")
    json_to(output / "results.json", {"protocol": digest(PROTOCOL), "model": engine.checkpoint_sha,
                                      "controls": technical, "outcomes": dict(sorted(outcomes.items())),
                                      "comparison": board, "exports_sha256": digest(output / "exports.json")})
    print(f"Elapsed {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.output, args.reverse)
