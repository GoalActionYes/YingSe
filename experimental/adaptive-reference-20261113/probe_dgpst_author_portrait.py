"""Single-pass offline adapter for the fixed author DGPST pipeline."""
from argparse import ArgumentParser
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import shutil
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
import torch

from data.base_dataset import get_transform
import ip_adapter.ip_adapter_control as author_adapter
from models import DGPST_model as author
from torchvision.transforms import ToPILImage


SOURCE_REVISION = "aada535bde5b87f9ece9a4af1c0628a93f46a342"
EXPECTED_SIZE = {
    "author-checkpoint.pth": 2762388917,
    "controlnet.safetensors": 1445160576,
    "clip-image-encoder.safetensors": 2528373448,
    "ip-adapter-full-face_sd15.safetensors": 43592352,
}
IP_SHA = {
    "clip-image-encoder.safetensors": "6ca9667da1ca9e0b0f75e46bb030f7e011f44f86cbfb8d5a36590fcd7507b030",
    "ip-adapter-full-face_sd15.safetensors": "f4a17fb643bf876235a45a0e87a49da2855be6584b28ca04c62a97ab5ff1c6f3",
}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class CPUVisionEncoder(torch.nn.Module):
    """Retain the author's image encoder and dtype while keeping its weights in CPU RAM."""
    native_type = author_adapter.CLIPVisionModelWithProjection

    @classmethod
    def from_pretrained(cls, path):
        native = cls.native_type.from_pretrained(path, local_files_only=True, use_safetensors=True)
        return cls(native)

    def __init__(self, model):
        super().__init__()
        self.model = model.float().eval()
        self.config = model.config

    def to(self, *args, **kwargs):
        # The upstream adapter explicitly requests CUDA on initialization.
        return self

    def forward(self, pixels, **kwargs):
        features = self.model(pixels.to(device="cpu", dtype=torch.float32), **kwargs)
        hidden = list(features.hidden_states)
        hidden[-2] = hidden[-2].to(pixels.device)
        return SimpleNamespace(hidden_states=tuple(hidden))


class CudaAuthorPipeline(author.DGPSTPipeline):
    @property
    def _execution_device(self):
        return torch.device("cuda:0")


def park(component, operations):
    """Keep dormant weights on CPU between calls, with the same CUDA operations."""
    component.to("cpu")

    def bridge(method):
        @wraps(method)
        def on_cuda(*args, **kwargs):
            component.to("cuda:0")
            try:
                return method(*args, **kwargs)
            finally:
                component.to("cpu")

        return on_cuda

    for name in operations:
        setattr(component, name, bridge(getattr(component, name)))


def bundles(assets, dest):
    identities = {}
    for name, size in EXPECTED_SIZE.items():
        file = assets / name
        if file.stat().st_size != size:
            raise ValueError(f"Unexpected weight size: {name}")
        identities[name] = digest(file)
        if name in IP_SHA and identities[name] != IP_SHA[name]:
            raise ValueError(f"Published weight hash mismatch: {name}")
    for name, config, weights, leaf in (
        ("controlnet", "controlnet-config.json", "controlnet.safetensors", "diffusion_pytorch_model.safetensors"),
        ("clip", "clip-config.json", "clip-image-encoder.safetensors", "model.safetensors"),
    ):
        folder = dest / name
        folder.mkdir()
        cfg = assets / "configs" / config
        identities[config] = digest(cfg)
        shutil.copyfile(cfg, folder / "config.json")
        os.link(assets / weights, folder / leaf)
    return identities


def options():
    return SimpleNamespace(num_gpus=1, isTrain=False, preprocess="scale_shortside", load_size=512,
                           crop_size=256, dataroot="", no_flip=True, up_ft_index=2, auto_mask=False,
                           region_style=False, gamma_interpolate=1, post_process=False,
                           prompt_content="a photo of a portrait", prompt_style="a photo of a portrait",
                           prompt_output="a photo of a portrait")


@torch.no_grad()
def open_model(base, assets, out, opt, park_inactive, park_controlnet):
    device = torch.device("cuda:0")
    native = author.DGPSTModel(opt)
    unet = author.MyUNet2DConditionModel.from_pretrained(base, subfolder="unet", local_files_only=True,
                                                        use_safetensors=True)
    control = author.ControlNetModel.from_pretrained(out / "controlnet", local_files_only=True, use_safetensors=True)
    pipeline_type = CudaAuthorPipeline if park_inactive else author.DGPSTPipeline
    pipe = pipeline_type.from_pretrained(base, controlnet=control, unet=unet, local_files_only=True,
                                               safety_checker=None, feature_extractor=None, requires_safety_checker=False,
                                               use_safetensors=True)
    pipe.scheduler = author.MyDDIMScheduler.from_config(pipe.scheduler.config)
    pipe.cfg = author.RunConfig(model_type=author.Model_Type.SD15, num_inference_steps=50, num_inversion_steps=50,
                                num_renoise_steps=1, scheduler_type=author.Scheduler_Type.DDIM,
                                perform_noise_correction=False, seed=7865)
    with patch.object(author_adapter, "CLIPVisionModelWithProjection", CPUVisionEncoder):
        native.ip_model = author.IPAdapter2(pipe, str(out / "clip"),
                                            str(assets / "ip-adapter-full-face_sd15.safetensors"), device)
    # Author initializes LPIPS and SegFormer for the training and optional auto-mask paths.
    # Neither module is consulted by generate() with the default mask-free options.
    state = torch.load(assets / "author-checkpoint.pth", map_location="cpu", weights_only=True, mmap=True)
    own = native.state_dict()
    assigned = {}
    for key, tensor in own.items():
        # The published checkpoint includes the image encoder. Map the CPU
        # wrapper name back to the upstream name rather than keeping base CLIP.
        upstream = key.replace("ip_model.image_encoder.model.", "ip_model.image_encoder.", 1)
        if upstream not in state or state[upstream].shape != tensor.shape:
            raise ValueError(f"Missing or mismatched generator key: {upstream}")
        assigned[key] = state[upstream]
    native.load_state_dict(assigned, strict=True)
    if park_inactive:
        park(pipe.vae, ("encode", "decode"))
        park(pipe.text_encoder, ("forward",))
    if park_controlnet:
        park(pipe.controlnet, ("forward",))
    if park_inactive or park_controlnet:
        torch.cuda.empty_cache()
    native.wav, native.wavunpool = author.WavePool(3).to(device), author.WaveUnpool(3).to(device)
    native.wav4, native.wavunpool4 = author.WavePool(4).to(device), author.WaveUnpool(4).to(device)
    print(f"Loaded {len(assigned)} checkpoint tensors.", flush=True)
    # Preserve the module training flags set by the author's inference initializer.
    return native, len(assigned), len(state)


@torch.no_grad()
def run(assets, base, target, reference, out, park_inactive, park_controlnet):
    if park_controlnet and not park_inactive:
        raise ValueError("ControlNet parking needs the parked pipeline device")
    torch.set_num_threads(8)
    torch.manual_seed(0)
    torch.cuda.manual_seed_all(0)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    out.mkdir()
    start = monotonic()
    frozen = bundles(assets, out)
    opt = options()
    model, loaded, available = open_model(base, assets, out, opt, park_inactive, park_controlnet)
    load_seconds = monotonic() - start
    conversion = get_transform(opt)
    with Image.open(target) as image:
        structure = conversion(image.convert("RGB")).unsqueeze(0).cuda()
    with Image.open(reference) as image:
        style = conversion(image.convert("RGB")).unsqueeze(0).cuda()
    print(f"Structure {tuple(structure.shape)}, reference {tuple(style.shape)}", flush=True)
    torch.cuda.synchronize()
    before = monotonic()
    output, _ = model.generate(style, structure, None, None, seed=0)
    torch.cuda.synchronize()
    if output.shape != structure.shape or not torch.isfinite(output).all():
        raise ValueError(f"Unexpected output shape or pixels: {tuple(output.shape)}")
    elapsed = monotonic() - before
    raw = out / "native.png"
    ToPILImage()(((output[0].clamp(-1, 1) + 1) * .5).cpu()).save(raw)
    result = {"source_revision": SOURCE_REVISION, "asset_sha256": frozen, "target_sha256": digest(target),
              "reference_sha256": digest(reference), "native_sha256": digest(raw), "load_seconds": load_seconds,
              "generation_seconds": elapsed, "peak_cuda_bytes": torch.cuda.max_memory_allocated(),
              "park_inactive": park_inactive, "park_controlnet": park_controlnet, "loaded_keys": loaded, "available_keys": available, "native_shape": list(output.shape)}
    (out / "smoke.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(result, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("assets", "base", "target", "reference", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--park-inactive", action="store_true")
    parser.add_argument("--park-controlnet", action="store_true")
    run(**vars(parser.parse_args()))
