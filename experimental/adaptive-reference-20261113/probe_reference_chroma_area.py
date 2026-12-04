"""Replay seven frozen development contexts with reduced reference chroma area weight."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_gros_local_editor_channel import serving
from probe_shared_warm_look_shading_bend import measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    CHECKPOINT, Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from region_histogram import weighted_histogram
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial
from spatial_workbench import make_spatial_workbench
from training_checks import finite_output


PROTOCOL = Path(__file__).with_name("reference-chroma-area-protocol.md")
SWATCH_SHA = "c47962a60439498e93047fc89a26fb8d0bfb8f0ca66f7a78d2c46ca25468f683"
CAPTURE_SHA = "163d283146e5a4241600a3f2cb04a4833159a0807f1f515416ff30c9f7390b76"
INPUT_SHA = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"


def area_weights(reference):
    luma = (reference[0, 0] * 8).floor().clamp(0, 7).long()
    cb, cr = ((reference[0, 1:] + .5) * 16).floor().clamp(0, 15).long()
    groups = (luma * 256 + cb * 16 + cr).flatten()
    luma_index = luma.flatten()
    counts = torch.bincount(groups, minlength=8 * 256).float()
    mass = torch.bincount(luma_index, minlength=8).float()
    compressed_mass = counts.sqrt().reshape(8, 256).sum(1)
    weights = counts[groups].rsqrt() * (mass / compressed_mass.clamp_min(1))[luma_index]
    # A single global normalization keeps the existing histogram weight contract.
    return (weights / weights.max()).reshape(1, 1, *luma.shape)


def reference_bins(reference, original):
    reweighted = weighted_histogram(reference, area_weights(reference))
    return torch.cat((original[:, :1], reweighted[:, 1:]), dim=1)


def controls(histogram):
    example = torch.tensor([[[[.25] * 10 + [.75] * 5], [[.1] * 9 + [-.1] * 6], [[0.] * 15]]])
    weights = area_weights(example).flatten()
    torch.testing.assert_close(weights[:9].sum() / weights[9], torch.tensor(3.))
    torch.testing.assert_close(weights[:10].sum() / weights[10:].sum(), torch.tensor(2.))
    original = histogram(example)
    torch.testing.assert_close(reference_bins(example, original)[:, :1], original[:, :1], rtol=0, atol=0)
    flat = torch.tensor([.5, .125, 0.]).reshape(1, 3, 1, 1).expand(1, 3, 4, 4)
    torch.testing.assert_close(reference_bins(flat, histogram(flat)), histogram(flat), rtol=0, atol=0)


class AreaEngine(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        if np.array_equal(target, reference):
            return super().prepare(target, reference)
        began = monotonic()
        content, guide = self.analysis(target), self.analysis(reference)
        convert = self.api["srgb_to_ycbcr"]
        histogram = self.api["batch_histogram_1D"]
        reference_color = convert(guide)
        target_histogram = histogram(convert(content))
        normal_reference = histogram(reference_color)
        compressed = reference_bins(reference_color.cpu(), normal_reference.cpu()).to(self.device)
        low = self.api["TF"].resize(content, (64, 64), antialias=True)
        condition = torch.cat((target_histogram, compressed), dim=1)
        grid = self.api["lowpass"](self.model.apply_grid(low, condition))
        finite_output(grid, (1, 13, 8, 16, 16))
        change = (compressed - normal_reference).abs().sum((0, 2)).tolist()
        return PreparedSpatial(self, grid.detach().clone(), dict(
            analysis_seconds=monotonic() - began, analysis_size=[256, 256],
            original_dimensions=list(target.shape[1::-1]), checkpoint_sha256=self.checkpoint_sha,
            reference_histogram_l1=change,
        ))


def area_workbench(root, engine):
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    identity = f"{server.store.engine_tag}:{digest(Path(__file__))}"
    server.store.engine_tag = sha256(identity.encode()).hexdigest()
    return server


def material(base):
    swatches = base / "equal-white-spectrum-contrast-20261205-a"
    captures = base / "shared-warm-look-shading-bend-a"
    swatch_data = checked_json(swatches / "results.json", SWATCH_SHA)
    real_data = checked_json(captures / "results.json", CAPTURE_SHA)
    real_inputs = checked_json(captures / "inputs.json", INPUT_SHA)
    fixtures = {}
    labels = np.repeat(("skin", "cqs", "neutral"), (64, 8, 8))
    for subject, donor in (("253", "282"), ("282", "253")):
        ordering = np.random.default_rng(int(subject)).permutation(80)
        tile_labels = labels[ordering].reshape(8, 10).repeat(32, axis=0).repeat(32, axis=1)
        masks = {name: tile_labels == name for name in ("skin", "cqs", "neutral")}
        masks["whole"] = np.ones(tile_labels.shape, dtype=bool)
        original = Picture(swatches / "inputs" / subject / "D65-off.png",
                           swatch_data["exports"]["13"]["targets"][f"{subject}/FL7"])
        expected_path = swatches / "inputs" / subject / "D65-on.png"
        opposite = "FL7"
        known_style = swatch_data["exports"]["13"]["outputs"][f"{donor}/{opposite}"]["base-on"]["reference"]
        for lamp in ("FL7", "LED-B5"):
            name = f"{subject}/{lamp}"
            old = swatch_data["exports"]["13"]["outputs"][name]
            photos = {}
            for role in ROLES:
                option, state = role.split("-")
                key = "D65" if option == "base" else lamp
                photos[role] = Picture(swatches / "inputs" / donor / f"{key}-{state}.png", old[role]["reference"])
            fixtures[f"swatches/{name}"] = (Case(original, photos, {}), Picture(expected_path, known_style), masks,
                                            swatches / "13/cases" / name, old)
    for family, (_, _, _, masks, _) in cohorts(base).items():
        row = real_data["cases"][family]["png"]
        folder = captures / "inputs" / family
        photos = {role: Picture(folder / "png" / f"{role}.png", row["reference"][role]["reference"]) for role in ROLES}
        original = Picture(folder / "target.png", real_inputs[family]["target"]["input"])
        expected = Picture(captures / "comparisons" / family / "png/expected.png", row["expected"])
        fixtures[f"capture/{family}"] = (Case(original, photos, {}), expected, masks,
                                         captures / "13/cases" / family / "png", row["reference"])
    return fixtures


def score_outputs(out, fixtures, exports):
    results = {}
    for name, (case, truth, masks, archived, old) in sorted(fixtures.items()):
        target, expected = [checked_rgb(p.path, p.sha256) for p in (case.target, truth)]
        frames = {}
        for arm, receipt in exports.items():
            original = receipt["targets"][name]
            identity = read_export(out / arm / f"identity-{original}.png", receipt["identities"][original], target.shape)
            np.testing.assert_array_equal(identity, target)
            frames[arm] = {role: read_export(out / arm / "cases" / name / f"{role}.png", row["output"], target.shape)
                           for role, row in receipt["outputs"][name].items()}
        for role, picture in frames["13"].items():
            np.testing.assert_array_equal(picture, read_export(archived / f"{role}.png", old[role]["output"], target.shape))
        frames["13-half"] = {role: finish_spatial(target, rgb, .5) for role, rgb in frames["13"].items()}
        output_folder = out / "comparisons" / name
        output_folder.mkdir(parents=True)
        half_outputs = {role: save(output_folder / f"half-{role}.png", rgb) for role, rgb in frames["13-half"].items()}
        scores = {key: measure(target, expected, images, masks) for key, images in frames.items()}
        inputs = {role: checked_rgb(item.path, item.sha256) for role, item in case.references.items()}
        board = panel(output_folder / "compare.png", {"expected": {"off": target, "on": expected},
                                                      "reference": inputs, **frames})
        results[name] = dict(scores=scores, half=half_outputs, board=board, expected=truth.sha256)
    return results


def run(base, out, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    engine = AreaEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Unexpected 13-series checkpoint")
    controls(engine.api["batch_histogram_1D"])
    fixtures = material(base)
    cases = {name: fixtures[name][0] for name in sorted(fixtures, reverse=reverse)}
    if len(cases) != 7:
        raise ValueError("Changed development cohort")
    out.mkdir()
    exports = {}
    factories = {"1.3": stable, "13": research13, "area": lambda root: area_workbench(root, engine)}
    for name, factory in factories.items():
        with serving(factory(out / f"workbench-{name}")) as server:
            exports[name] = export_cases(server, out / name, cases)
            record_routes(server.store.root, exports[name])
    results = score_outputs(out, fixtures, exports)
    elapsed = monotonic() - started
    if elapsed > 1080:
        raise TimeoutError("Exceeded frozen total replay budget")
    counts = {arm: sum(row["scores"][arm]["exact_gate"] for row in results.values())
              for arm in (*factories, "13-half")}
    json_to(out / "results.json", dict(checkpoint=CHECKPOINT, source=dict(swatches=SWATCH_SHA, capture=CAPTURE_SHA),
                                      script=digest(Path(__file__)), passing=counts, cases=results, exports=exports,
                                      protocol=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest()))
    print(f"Joint gates: {counts}; {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
