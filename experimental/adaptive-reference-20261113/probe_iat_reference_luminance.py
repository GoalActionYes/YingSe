"""Use a frozen, audited exposure estimator for reference luminance in a research workbench."""
from argparse import ArgumentParser
import ast
from functools import partial
from hashlib import sha256
from pathlib import Path
import time

import numpy as np
from PIL import Image
import torch
from torch.nn.modules.utils import _pair
from torchvision.ops import StochasticDepth

from probe_gros_local_editor_channel import serving
from probe_portrait_published_edits import ROLES, source_areas, stats
from probe_global_warm_light_look_overlap import cohorts
from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export
from spatial_render import PreparedSpatial, ROOT, SpatialEngine
from spatial_workbench import make_spatial_workbench
from training_checks import finite_output


PROTOCOL = Path(__file__).with_name("iat-reference-luminance-protocol.md")
BUNDLE = "iat-official-exposure-20261204"
SHA = {
    "blocks.py": "ecd6e1718b7a5fee0e2d1389a9dbf0825d1a999e784e46a334a6dc3d39adb0f3",
    "global_net.py": "7dab3d12e90c6a43eb511f624d26be18842573efcf033142ea9125d11ce7cbba",
    "IAT_main.py": "633b84d70542d1a789292804470ec9d3822908a2a8ef76e81bb4dad54ca078d4",
    "best_Epoch_exposure.pth": "15a9494582f028bef996d4af7145860eaa5d67799d2b0625ed93ff8c546ea3ee",
    "exposure_demo.JPG": "c296de3ce7172ad0a592308613e1e0846c1b12f7adf9c03f0d27a425553731f5",
}
REUSED_IMPORTS = {"timm.models.vision_transformer", "timm.models.registry", "timm.models.layers",
                  "model.blocks", "model.global_net"}
TONAL_ARCHIVE = "d756aaf356d7ccd57cd724419061b2739f3f1f3e30e5e84beb1013d5ebb54a73"


def verified_file(root, filename):
    path = root / filename
    if digest(path) != SHA[filename]:
        raise ValueError(f"Changed IAT asset: {filename}")
    return path


def load_exposure(root, device):
    # The verified files only use timm's evaluation DropPath, tuple and initializer helpers.
    namespace = {"__name__": "local_verified_iat", "DropPath": partial(StochasticDepth, mode="row"),
                 "to_2tuple": _pair, "trunc_normal_": torch.nn.init.trunc_normal_}
    for name in ("blocks.py", "global_net.py", "IAT_main.py"):
        path = verified_file(root, name)
        module = ast.parse(path.read_text(encoding="utf-8"))
        module.body = [
            node for node in module.body
            if not (isinstance(node, ast.ImportFrom) and node.module in REUSED_IMPORTS)
            and not (isinstance(node, ast.Import) and [alias.name for alias in node.names] == ["imp"])
        ]
        exec(compile(module, str(path), "exec"), namespace)
    weights = torch.load(verified_file(root, "best_Epoch_exposure.pth"), map_location="cpu", weights_only=True)
    if not all(isinstance(value, torch.Tensor) and torch.isfinite(value).all() for value in weights.values()):
        raise ValueError("Invalid exposure checkpoint")
    model = namespace["IAT"](type="exp")
    model.load_state_dict(weights, strict=True)
    return model.eval().requires_grad_(False).to(device)


class ReferenceLumaEngine(SpatialEngine):
    @torch.inference_mode()
    def prepare(self, target, reference):
        start = time.perf_counter()
        content, guide = self.analysis(target), self.analysis(reference)
        convert, histogram = (self.api[key] for key in ("srgb_to_ycbcr", "batch_histogram_1D"))
        _, _, enhanced = self.exposure(guide)
        adjusted = convert(finite_output(enhanced, guide.shape))
        reference_ycbcr = convert(guide)
        original = histogram(reference_ycbcr)
        reference_hist = torch.cat((histogram(adjusted)[:, :1], original[:, 1:]), dim=1)
        low = self.api["TF"].resize(content, (64, 64), antialias=True)
        grid = self.api["lowpass"](self.model.apply_grid(low, torch.cat((histogram(convert(content)), reference_hist), dim=1)))
        finite_output(grid, (1, 13, 8, 16, 16))
        torch.cuda.synchronize(self.device)
        return PreparedSpatial(self, grid.detach().clone(), {
            "analysis_seconds": time.perf_counter() - start, "analysis_size": [256, 256],
            "original_dimensions": [target.shape[1], target.shape[0]], "checkpoint_sha256": self.checkpoint_sha,
            "exposure_weights": SHA["best_Epoch_exposure.pth"],
            "reference_luma8_before": float(reference_ycbcr[:, :1].median()) * 255,
            "reference_luma8_adjusted": float(adjusted[:, :1].median()) * 255,
        })


def iat_workbench(root):
    engine = ReferenceLumaEngine("multiref-v1")
    engine.exposure = load_exposure(ROOT / "outputs/adaptive-reference-20261113" / BUNDLE, engine.device)
    server = make_spatial_workbench(root, engine=engine, enhanced=True)
    fingerprint = (server.store.engine_tag + digest(Path(__file__)) + "".join(SHA.values())).encode("ascii")
    server.store.engine_tag = sha256(fingerprint).hexdigest()
    return server


def tonal_control(base, output, reverse):
    archive = base / "portrait-author-tonal-a"
    old = checked_json(archive / "results.json", TONAL_ARCHIVE)["exports"]["13"]
    refs = {role: Picture(archive / "inputs" / f"{role}.png", row["reference"])
            for role, row in old["outputs"]["gros"].items()}
    cases = {name: Case(Picture(archive / "inputs" / f"{name}.png", old["targets"][name]), refs, {})
             for name in sorted(old["targets"], reverse=reverse)}
    output.mkdir()
    with serving(iat_workbench(output / "session")) as server:
        torch.set_num_threads(2)
        exports = export_cases(server, output, cases)
    json_to(output / "exports.json", exports)
    _, _, _, gros_mask, _ = cohorts(base)["gros"]
    scores = {}
    for name, case in sorted(cases.items()):
        with Image.open(case.target.path) as image:
            target = np.asarray(image)
        area = gros_mask if name == "gros" else source_areas(target)
        identity = read_export(output / f"identity-{case.target.sha256}.png", exports["identities"][case.target.sha256], target.shape)
        np.testing.assert_array_equal(identity, target)
        arms = {}
        for arm, folder, receipt in (("13", archive / "13", old), ("iat-luma", output, exports)):
            arms[arm] = {role: read_export(folder / "cases" / name / f"{role}.png",
                                           receipt["outputs"][name][role]["output"], target.shape) for role in ROLES}
        rows = {arm: stats(frames["first"], frames["second"], area) for arm, frames in arms.items()}
        luma = {zone: {arm: row[zone]["luma_delta"] for arm, row in rows.items()} for zone in area}
        board = panel(output / f"{name}.png", {"target": {"original": target}, **arms})
        scores[name] = {"luma": luma, "board": board}
    json_to(output / "tonal.json", {"cases": scores, "protocol": digest(PROTOCOL)})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    tonal_control(**vars(parser.parse_args()))
