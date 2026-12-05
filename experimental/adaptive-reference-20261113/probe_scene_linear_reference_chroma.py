"""Compare full and luminance-anchored CIE XYZ estimates on real reference grades."""

from argparse import ArgumentParser
from hashlib import sha1
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import cv2
import numpy as np
import torch

import probe_many_edit_base_reconstruction as evaluation


HERE = Path(__file__).parent
PROTOCOL = HERE / "scene-linear-reference-chroma-protocol.md"
UPSTREAM = "5a845f673edfdf92de18dcfc20d204f79f1ba38b"
FILES = {"linearization.py": "f48f1aaa4084d170f6179a6521ae78f0ae0bbf8c",
         "cie_xyz_net.pth": "137ff7d6a2e9ff88d1fcf8261f9e51a17534a940",
         "LICENSE.md": "7cdbe0b482f604a06a0988dad8877ae8d9257f7d"}
XYZ_TO_SRGB = np.array([[3.1338561, -1.6168667, -0.4906146],
                       [-0.9787684, 1.9161415, 0.0334540],
                       [0.0719453, -0.2289914, 1.4052427]], dtype=np.float32)
LUMA = np.array([.2126, .7152, .0722], dtype=np.float32)
ARMS = ("full-xyz", "anchored-chroma")


def load_models(upstream, out, reverse):
    for name, expected in FILES.items():
        data = (upstream / name).read_bytes()
        if sha1(f"blob {len(data)}".encode() + b"\0" + data).hexdigest() != expected:
            raise ValueError(f"Upstream identity mismatch: {name}")
    spec = spec_from_file_location("upstream_scene_linearizer", upstream / "linearization.py")
    implementation = module_from_spec(spec)
    spec.loader.exec_module(implementation)
    model = implementation.CIEXYZNet().eval()
    weights = torch.load(upstream / "cie_xyz_net.pth", map_location="cpu", weights_only=True)
    model.load_state_dict(weights, strict=True)
    model.to("cuda")
    evidence = {"source": UPSTREAM, "blobs": FILES, "weights_sha256": evaluation.digest(upstream / "cie_xyz_net.pth"),
                "parameters": sum(value.numel() for value in model.parameters())}
    return {arm: (model, arm == "anchored-chroma") for arm in (ARMS[::-1] if reverse else ARMS)}, evidence


def srgb_to_linear(value):
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def linear_to_srgb(value):
    safe = value.clip(0., 1.)
    return np.where(safe <= .0031308, 12.92 * safe, 1.055 * safe ** (1. / 2.4) - .055)


def anchor_brightness(rgb, original_rgb):
    measured = rgb @ LUMA
    desired = original_rgb @ LUMA
    supported = measured > 1e-6
    gain = np.divide(desired, measured, out=np.zeros_like(desired), where=supported)
    return np.where(supported[..., None], rgb * gain[..., None], original_rgb)


@torch.inference_mode()
def predict(settings, image):
    model, anchored = settings
    pixels = image.astype(np.float32) / 255.
    tensor = torch.as_tensor(pixels * .85, device="cuda").permute(2, 0, 1).contiguous()[None]
    xyz = model(tensor)[0].permute(1, 2, 0).cpu().numpy() * .7
    rgb = np.maximum(xyz @ XYZ_TO_SRGB.T, 0.)
    if not np.isfinite(rgb).all():
        raise ValueError("Nonfinite inferred linear colours")
    if anchored:
        rgb = anchor_brightness(rgb, srgb_to_linear(pixels))
    return np.rint(linear_to_srgb(rgb) * 255.).astype(np.uint8)


def controls():
    grey = np.arange(256, dtype=np.uint8).astype(np.float32) / 255.
    np.testing.assert_array_equal(np.rint(linear_to_srgb(srgb_to_linear(grey)) * 255.), np.arange(256))
    intended = np.array([[.12, .18, .28], [.26, .55, .24]], dtype=np.float32)
    inferred = np.array([[.36, .29, .18], [0., 0., 0.]], dtype=np.float32)
    result = anchor_brightness(inferred, intended)
    np.testing.assert_allclose(result @ LUMA, intended @ LUMA, atol=1e-7)
    np.testing.assert_array_equal(result[1], intended[1])


if __name__ == "__main__":
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    controls()
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "upstream", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    evaluation.run(args.base, args.upstream, args.out, args.reverse,
                   trainer=load_models, predictor=predict, protocol=PROTOCOL)
