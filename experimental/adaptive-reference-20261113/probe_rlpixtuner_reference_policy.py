"""Evaluate the fixed, noncommercial RLPixTuner styling policy on development photos.

The author's code is used locally under its CC BY-NC 4.0 license:
https://github.com/OpenImagingLab/RLPixTuner/blob/4085dddee8c6fe82e50c3221684550ff04e3753b/LICENSE.txt
"""
from argparse import ArgumentParser
from contextlib import chdir
from io import BytesIO
from json import loads
from pathlib import Path
import os
import random
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import sys
from time import monotonic, perf_counter
from zipfile import ZipFile

import numpy as np
from PIL import Image
import torch

from probe_target_mirror_chroma import checked_rgb, digest, json_to
from spatial_render import finish_spatial
from verify_real_reference_regression import STRENGTH, fixtures, score


REVISION = "4085dddee8c6fe82e50c3221684550ff04e3753b"
POLICY = "envs/checkpoints/best_model_style.zip"
WEIGHTS = {
    POLICY: "9c129806bd51b2d1797d8ed6905898b23ca4f7946113db2929af755fcc368fad",
    "envs/checkpoints/vgg_normalised.pth": "804ca2835ecf7539f0cd2a7ac3c18ce81e6f8468969ae7117ac0c148d286bb4a",
}
PROTOCOL = Path(__file__).resolve().with_name("rlpixtuner-reference-policy-protocol.md")
MAX_SECONDS = 360


def verify_author(source):
    receipt = loads((source / "source-receipt.json").read_bytes())
    if receipt["revision"] != REVISION or len(receipt["files"]) != 186:
        raise ValueError("Unexpected RLPixTuner source receipt")
    for path, row in receipt["files"].items():
        local = (source / path).resolve()
        if not local.is_relative_to(source) or digest(local) != row["sha256"]:
            raise ValueError(f"RLPixTuner source changed: {path}")
    for path, sha in WEIGHTS.items():
        if digest(source / path) != sha:
            raise ValueError(f"RLPixTuner checkpoint changed: {path}")


def no_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise RuntimeError("External requests are disabled during local model evaluation")


class PhotoPair:
    def reset(self, target, reference):
        from torchvision.transforms import Resize, ToTensor

        height, width = target.shape[:2]
        resize = Resize((height // 4, width // 4))
        to_tensor = ToTensor()
        self.target = to_tensor(resize(Image.fromarray(target)))
        self.reference = to_tensor(resize(Image.fromarray(reference)))

    def get_next_batch_det(self, batch_size):
        if batch_size != 1:
            raise ValueError("Each reference pair must be analyzed separately")
        return [self.target], [self.reference], ["9001-Input.png"], [self.target.shape], True


def set_seed():
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    torch.cuda.manual_seed_all(42)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def unused_author_dataset(*args, **kwargs):
    raise RuntimeError("Development evaluation supplies an explicit photo pair")


def author_policy(pair, workdir):
    from config import cfg
    from envs.custom_style_torch_layers import CombinedExtractor
    from isp.filters import ContrastFilter, ExposureFilter, ImprovedWhiteBalanceFilter, SaturationFilter
    from isp_blocks import ISPBlocks
    from stable_baselines3.td3.policies import Actor

    set_seed()
    # The author's provided-dataset branch never uses its optional training data loader.
    loader = ModuleType("dataset")
    loader.LoadImagesAndLabelsRAWReplay_target = unused_author_dataset
    with patch.dict(sys.modules, {"dataset": loader}):
        from envs.isp_style_env import ISPStyleEnv
    cfg.custom_isp = [ExposureFilter, ImprovedWhiteBalanceFilter, SaturationFilter, ContrastFilter]
    cfg.exposure_range = .8
    cfg.filter_param_noise_std = .02
    cfg.use_param_noise_schedule = False
    cfg.use_exposure_cnn = True
    cfg.change_param_dist_cfg["ImprovedWhiteBalanceFilter"] = 1
    blocks = ISPBlocks(cfg, is_blackbox=True)
    blocks.init_filters(cfg.custom_isp)
    env = ISPStyleEnv(cfg, SimpleNamespace(save_path=str(workdir)),
                      is_train=False, image_size=512, isp_blocks=blocks,
                      specified_dataset=pair, max_step=10, joint_obs=False,
                      truncate_param=True, truncate_retouch_mean=True,
                      isp_inp_original=False, loss_type_content="vgg",
                      loss_type_style="gram", loss_type_cont_target="first",
                      loss_type_hist="yuv", highres_eval=True, eval_use_best_img=False)
    with ZipFile(POLICY) as bundle:
        data = loads(bundle.read("data"))
        state = torch.load(BytesIO(bundle.read("policy.pth")), map_location="cpu", weights_only=True)
    if data["policy_kwargs"]["net_arch"] != [256, 256, 256]:
        raise ValueError("Unexpected RLPixTuner actor architecture")
    extractor = CombinedExtractor(env.observation_space, cnn_output_dim=256, normalized_image=True)
    actor = Actor(env.observation_space, env.action_space, [256, 256, 256],
                  extractor, extractor.features_dim)
    parts = {name.removeprefix("actor."): value for name, value in state.items() if name.startswith("actor.")}
    if len(parts) != 18 or any(not torch.isfinite(value).all() for value in parts.values()):
        raise ValueError("Unexpected RLPixTuner actor state")
    actor.load_state_dict(parts, strict=True)
    return env, actor.to("cuda").eval()


def photo_tensor(rgb):
    return torch.from_numpy(rgb.copy()).permute(2, 0, 1)[None].to("cuda", torch.float32) / 255


def rollout(env, actor, pair, target, reference):
    start = perf_counter()
    set_seed()
    pair.reset(target, reference)
    obs, _ = env.reset()
    if obs["image"].shape != (12, 64, 64) or obs["vector"].shape != (8,):
        raise ValueError("Unexpected RLPixTuner observation")
    for _ in range(env.max_step):
        action, _ = actor.predict(obs, deterministic=True)
        obs, _, terminated, truncated, _ = env.step(action)
        if terminated or truncated:
            break
    if not env.score_steps or not np.isfinite(env.score_steps).all():
        raise ValueError("RLPixTuner did not produce finite trajectory scores")
    chosen = int(np.argmin(env.score_steps))
    analyzed = env.original_images
    original = photo_tensor(target)
    for params in env.params_steps[:chosen + 1]:
        analyzed = env.isp_blocks.run(analyzed, params)
        original = env.isp_blocks.run(original, params)
    torch.testing.assert_close(analyzed[0], env.image_steps[chosen], atol=0, rtol=0)
    if not torch.isfinite(original).all():
        raise ValueError("RLPixTuner original-size render is nonfinite")
    full = (original[0].permute(1, 2, 0).clamp(0, 1) * 255).round().to(torch.uint8).cpu().numpy()
    return finish_spatial(target, full, STRENGTH), {
        "steps": env.steps, "selected_step": chosen + 1,
        "scores": env.score_steps.copy(), "early_stop": env.steps < env.max_step,
        "elapsed_seconds": perf_counter() - start,
    }


def render(selected, source, out, reverse):
    verify_author(source)
    out.mkdir()
    if not torch.cuda.is_available():
        raise RuntimeError("RLPixTuner author model requires CUDA")
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    source_paths = [str(source), str(source / "envs"), str(source / "yolov3")]
    sys.path[:0] = source_paths
    os.environ["WANDB_MODE"] = "disabled"
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["YOLOv5_AUTOINSTALL"] = "false"
    sys.addaudithook(no_network)
    receipt = {"factory": "RLPixTuner", "engine": {"revision": REVISION, "checkpoint_sha256": WEIGHTS[POLICY]},
               "protocol_sha256": digest(PROTOCOL), "outputs": {}, "targets": {}, "identities": {}}
    traces = {}
    deadline = monotonic() + MAX_SECONDS

    with chdir(source), torch.inference_mode():
        pair = PhotoPair()
        env, actor = author_policy(pair, out / "diagnostics")
        for case in reversed(selected) if reverse else selected:
            target_id = case.case.target.sha256
            target = checked_rgb(case.case.target.path, target_id)
            if target_id not in receipt["identities"]:
                identity = out / f"identity-{target_id}.png"
                Image.fromarray(finish_spatial(target, target, STRENGTH)).save(identity)
                receipt["identities"][target_id] = digest(identity)
            folder = out / "cases" / case.name
            folder.mkdir(parents=True)
            receipt["targets"][case.name] = target_id
            receipt["outputs"][case.name] = {}
            for role, photo in case.case.references.items():
                if monotonic() > deadline:
                    raise TimeoutError("RLPixTuner exceeded its development budget")
                rgb = checked_rgb(photo.path, photo.sha256)
                image, trace = rollout(env, actor, pair, target, rgb)
                path = folder / f"{role}.png"
                Image.fromarray(image).save(path)
                receipt["outputs"][case.name][role] = {"reference": photo.sha256, "output": digest(path), "shape": list(image.shape)}
                traces[f"{case.name}/{role}"] = trace
            print(out.name, case.name, flush=True)
    json_to(out / "rollout.json", traces)
    json_to(out / "exports.json", receipt)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--phase", choices=("render", "score"), required=True)
    args = parser.parse_args()
    base = args.base.resolve(strict=True)
    out = args.out.resolve()
    selected = tuple(fixtures(base))
    if args.phase == "render":
        render(selected, args.source.resolve(strict=True), out, args.reverse)
    else:
        score(base, out, selected)


if __name__ == "__main__":
    main()
