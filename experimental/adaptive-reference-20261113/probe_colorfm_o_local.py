"""Measure a local ColorFM-O fixture with the installed SegFormer B0 model."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace

import numpy as np
from PIL import Image
import torch
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

from probe_colour_density_ratio import STATES, evaluate, sources
from probe_target_mirror_chroma import checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


REVISION = "64c84c228cb505425c18546b886d3c80906f5e27"
BLOBS = {
    "LICENSE": "f49a4e16e68b128803cc2dcea614603632b04eac",
    "configs/colorfm_o.yaml": "859eddbc62a7d2be55bf6655b93a08307632fa8f",
    "datasets/color_pairs.py": "91796594f5f889115eb6f1cca2795ac56d7282f5",
    "models/velocity_mlp.py": "2ebe0922dff36658538375a588bd47021f8a7d0c",
    "solvers/colorfm_o_solver.py": "531fd0a4954cbc99deb0607aef7e981db814551b",
}
SEGMENTATION = {
    "config.json": "209caa9091e4632f7c8883c11170cd08ad29af68b23c09590aa4a5befb1a2a7f",
    "preprocessor_config.json": "8039d1d210abaa7117ad78e58cdfd6141a2ec72c03dae891b3cd76737e422c6c",
    "model.safetensors": "6ae39addd01de6b1b8bde2cf677d43a5cd733424b8d186de3f95d1c51fee23f9",
    "UPSTREAM-LICENSE": "f549820c06519e3105e5174a2fd7285224ffd2268a7f879a843b1a255fd04a61",
}
PROTOCOL = Path(__file__).with_name("colorfm-o-local-protocol.md")
FIT_STEPS = 700
SOLVER_STEPS = 5
BATCH_SIZE = 4096
SEED = 2025
BUDGET_SECONDS = 300


def author_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pin_sources(upstream, segmenter):
    for name, stamp in BLOBS.items():
        data = (upstream / name).read_bytes()
        header = f"blob {len(data)}\0".encode("ascii")
        if sha1(header + data).hexdigest() != stamp:
            raise ValueError(f"Changed ColorFM source {name}")
    for name, stamp in SEGMENTATION.items():
        if digest(segmenter / name) != stamp:
            raise ValueError(f"Changed SegFormer file {name}")


def midpoint(model, pixels):
    step = 1. / SOLVER_STEPS
    for index in range(SOLVER_STEPS):
        t = torch.full((), index * step, dtype=pixels.dtype, device=pixels.device)
        midpoint_pixels = pixels + .5 * step * model(pixels, t)
        pixels = pixels + step * model(midpoint_pixels, t + .5 * step)
    return pixels


def controls():
    row = torch.tensor([[.30, .50, .70], [.20, .40, .70]])
    shift = torch.tensor([.1, 0., -.1])
    torch.testing.assert_close(midpoint(lambda x, _: torch.zeros_like(x), row), row, atol=0, rtol=0)
    torch.testing.assert_close(midpoint(lambda x, _: shift.expand_as(x), row), row + shift)
    return {"zero_flow_identity": True, "constant_flow_maps_expected_rgb": True}


def fit(model_class, pairs, device):
    pairs = pairs.to(device)
    model = model_class(SimpleNamespace(input_dim=3, hidden_num=512)).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=5e-4, betas=(.9, .999))
    batches = iter(())
    first_loss = None
    for _ in range(FIT_STEPS):
        index = next(batches, None)
        if index is None:
            permutation = torch.randperm(len(pairs), device=device)
            complete_batches = len(pairs) // BATCH_SIZE
            batches = iter(permutation[:complete_batches * BATCH_SIZE].view(complete_batches, BATCH_SIZE))
            index = next(batches)
        a, b = pairs[index].unbind(dim=1)
        t = torch.rand(len(a), dtype=a.dtype, device=device)
        change = b - a
        proposal = model((1 - t[:, None]) * a + t[:, None] * b, t)
        loss = ((proposal - change).square().sum(dim=1) / (1e-4 + change.norm(dim=1))).mean()
        if first_loss is None:
            first_loss = float(loss.detach())
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
    final_loss = float(loss.detach())
    if not np.isfinite([first_loss, final_loss]).all():
        raise ValueError("Flow loss is not finite")
    return model.eval(), {"pairs": len(pairs), "first_loss": first_loss, "last_loss": final_loss}


class LocalColorFlow:
    def __init__(self, upstream, segmenter):
        pin_sources(upstream, segmenter)
        self.dataset = author_module(upstream / "datasets/color_pairs.py", "colorfm_input_pairs").FlowDataset
        self.model = author_module(upstream / "models/velocity_mlp.py", "colorfm_velocity").MLP
        self.device = torch.device("cuda")
        self.segmenter = SegformerForSemanticSegmentation.from_pretrained(
            segmenter, local_files_only=True, use_safetensors=True).to(self.device).eval()
        self.processor = SegformerImageProcessor.from_pretrained(segmenter, local_files_only=True)

    def predict(self, target, reference):
        if np.array_equal(target, reference):
            return target.copy(), {"same_image": True}
        torch.manual_seed(SEED)
        with TemporaryDirectory(prefix="yingse-flow-") as working:
            source, style = Path(working) / "target.png", Path(working) / "reference.png"
            Image.fromarray(target).save(source)
            Image.fromarray(reference).save(style)
            cfg = SimpleNamespace(x_0=str(source), x_1=str(style), path="inference")
            paired = self.dataset(cfg, self.device, self.segmenter, self.processor, full=True, seg_mode=True)

        model, note = fit(self.model, paired.pairs, self.device)
        rgb = torch.from_numpy(target.reshape(-1, 3).astype(np.float32) / 255)
        with torch.inference_mode():
            solved = torch.cat([midpoint(model, part.to(self.device)).clamp(0., 1.).cpu()
                                for part in rgb.split(32768)])
        raw = np.rint(solved.numpy().reshape(target.shape) * 255).astype(np.uint8)
        return finish_spatial(target, raw, STRENGTH), note


def permitted_region(value):
    return (value["available"] and value["mae"] <= 3 and
            (value["projection"] is None or .75 <= value["projection"] <= 1.25))


def regressions(prior, current):
    issues = {}
    for state, regions in prior["regions"].items():
        for area, original in regions.items():
            updated = current["regions"][state][area]
            passed_before = permitted_region(original)
            lost = passed_before and not permitted_region(updated)
            protected = any(word in area for word in ("skin", "wall", "screen", "cheek", "face", "pale", "material"))
            worsened = (protected and state in ("off", "on") and original["available"]
                        and updated["available"] and updated["mae"] - original["mae"] > 1)
            if lost or worsened:
                issues[f"{state}/{area}"] = {"lost_pass": lost, "worsened_by_over_1": worsened,
                                             "before": original["mae"], "after": updated["mae"]}
    return issues


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def run(base, upstream, segmenter, out, reverse):
    started = monotonic()
    test = controls()
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("high")
    torch.use_deterministic_algorithms(True)
    engine = LocalColorFlow(upstream, segmenter)
    cases = list(sources(base))
    if reverse:
        cases.reverse()
    out.mkdir()
    predicted = {}
    for name, original, _, references, _, _ in cases:
        predicted[name] = {}
        for phase in sorted(STATES, reverse=reverse):
            reference = references[phase]
            result, note = engine.predict(original, reference)
            note["png"] = save(out / f"{name}-{phase}.png", result)
            predicted[name][phase] = note
            print(name, phase, note["pairs"], note["last_loss"], round(monotonic() - started, 2), flush=True)
            if monotonic() - started >= BUDGET_SECONDS:
                raise TimeoutError("The fixed fit and frame budget has elapsed")
        identity, _ = engine.predict(original, original)
        np.testing.assert_array_equal(identity, original)
        predicted[name]["same_image"] = True
    write_json(out / "predictions.json", predicted)

    scores, boards = {}, {}
    for name, original, edited, references, baseline, regions in cases:
        expected = finish_spatial(original, edited, STRENGTH)
        candidate = {state: checked_rgb(out / f"{name}-{state}.png", predicted[name][state]["png"])
                     for state in STATES}
        half = {state: finish_spatial(original, baseline[state], .5) for state in STATES}
        methods = {"13": baseline, "13-half": half, "colorfm-o-b0": candidate}
        scores[name] = {variant: evaluate(name, original, expected, frames, regions)
                        for variant, frames in methods.items()}
        scores[name]["regressions"] = regressions(scores[name]["13"], scores[name]["colorfm-o-b0"])
        for state in STATES:
            boards[f"{name} / {state}"] = {
                "target": original, "reference": references[state], "13": baseline[state],
                "ColorFM-O B0": candidate[state], "expected": expected if state == "authored" else original,
            }
    passed = [name for name, row in scores.items() if row["colorfm-o-b0"]["both_states_pass"]]
    groups = sorted({name.split("-")[0] for name in passed})
    regressed = sum(len(row["regressions"]) for row in scores.values())
    write_json(out / "results.json", dict(
        revision=REVISION, sources=BLOBS, segmentation=SEGMENTATION, baseline=CHECKPOINT, strength=STRENGTH,
        launches=predicted, tests=test, protocol=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        source=digest(Path(__file__)), settings={"fit_steps": FIT_STEPS, "solver_steps": SOLVER_STEPS, "seed": SEED},
        cases=scores, passes=sorted(passed), passing_sources=groups, regression_count=regressed,
        gate=len(passed) >= 2 and len(groups) >= 2 and regressed == 0,
        board_sha256=panel(out / "compare.png", dict(sorted(boards.items()))),
    ))
    print(f"{len(passed)}/6 joint passes, {regressed} region regressions, {monotonic()-started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "upstream", "segmenter", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
