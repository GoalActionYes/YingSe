"""Test if author's PhaSR relighting preserves a deliberate warm edit signal in single references."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageDraw
import torch
from torch.nn import functional as F

from probe_intrinsic_prior import to_linear
from probe_intrinsic_warm_edit_separation import ENCODINGS, GROUPS, SOURCE_HASH, STATES, calibrate, log_rb, read_reference


CODE_BLOBS = "44dded06aee408b34da6fa198339e1085290bfeC3ae7d47159600d278dd1c88f".lower()
DEPTH_HASH = "a7ea19fa0ed99244e67b624c72b8580b7e9553043245905be58796a608eb9345"
DINO_HASH = "d5383ea8f4877b2472eb973e0fd72d557c7da5d3611bd527ceeb1d7162cbf428"
WEIGHT_HASH = "b172c6493b032883979d4b27192acdc83d16c389ab8c5822daad39ef02d916ba"
DINO_REV = "7764ea0f912e53c92e82eb78a2a1631e92725fc8"
PROTOCOL = Path(__file__).with_name("phasr-capture-edit-protocol.md")
METHODS = ("rgb", "restored")


def digest(path):
    with path.open("rb") as data:
        result = sha256()
        for block in iter(lambda: data.read(4 << 20), b""):
            result.update(block)
        return result.hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Frozen file mismatch: {path}")


def verify_source(intake, depth_dir):
    manifest = intake / "source-blobs.json"
    verify(manifest, CODE_BLOBS)
    for row in json.loads(manifest.read_bytes()):
        data = (intake / "source" / row["path"]).read_bytes()
        blob = sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
        if len(data) != row["size"] or blob != row["sha"]:
            raise ValueError(f"Upstream source mismatch: {row['path']}")
    depth_manifest = depth_dir.parents[2] / "depth-source-manifest.json"
    for row in json.loads(depth_manifest.read_bytes())["files"]:
        verify(depth_dir / row["path"], row["sha256"])


def load_state(path, expected):
    verify(path, expected)
    return torch.load(path, map_location="cpu", weights_only=True)


def geometry(entries, config, output):
    from calculate_depth_normal import calculate_normal_map, get_model_config
    from depth_anything_v2.dpt import DepthAnythingV2

    depth = DepthAnythingV2(**get_model_config("vitl"))
    depth.load_state_dict(load_state(config / "ckpts" / "depth_anything_v2_vitl.pth", DEPTH_HASH), strict=True)
    depth.cuda().eval()
    for group, encoding, state, pixels, _ in entries:
        dest = output / group / encoding / state
        dest.mkdir(parents=True)
        values = depth.infer_image(cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR))
        if not np.isfinite(values).all() or values.max() <= values.min():
            raise ValueError(f"Invalid geometry: {group} {state}")
        scaled = ((values - values.min()) / (values.max() - values.min()) * 255).astype(np.uint8)
        np.save(dest / "depth.npy", scaled, allow_pickle=False)
        np.save(dest / "normal.npy", calculate_normal_map(dest / "depth.npy"), allow_pickle=False)
    del depth
    torch.cuda.empty_cache()


def load_predictor(intake, dino_dir):
    from model import PhaSR

    dino = torch.hub.load(str(dino_dir), "dinov2_vitl14", source="local", pretrained=False)
    dino.load_state_dict(load_state(intake / "dinov2_vitl14_pretrain.pth", DINO_HASH), strict=True)
    dino.cuda().eval()
    model = PhaSR(img_size=256, embed_dim=32, win_size=8, token_projection="linear", token_mlp="leff")
    checkpoint = load_state(intake / "Ambient6K_model_best.pth", WEIGHT_HASH)
    model.load_state_dict({name.removeprefix("module."): value for name, value in checkpoint["state_dict"].items()}, strict=True)
    model.cuda().eval()
    return model, dino


def restored(model, dino, pixels, folder):
    from utils import depthToPoint, load_depth, load_normal, process_normal

    point = depthToPoint(60, load_depth(folder / "depth.npy"))
    point /= 2 * point[..., 2].mean()
    normal = process_normal(load_normal(folder / "normal.npy"))
    height, width = pixels.shape[:2]
    pad = (0, 64 - width % 64, 0, 64 - height % 64)
    image, xyz, norms = [F.pad(torch.from_numpy(x.astype(np.float32)).permute(2, 0, 1).unsqueeze(0).cuda(),
                              pad, mode="reflect") for x in (pixels / 255., point, normal)]
    with torch.amp.autocast("cuda", dtype=torch.bfloat16):
        large = F.interpolate(image, size=(image.shape[2] * 14 // 8, image.shape[3] * 14 // 8),
                              mode="bilinear", align_corners=False)
        output = model(image, dino.get_intermediate_layers(large, 4, True), xyz, norms)
    result = output.float().clamp(0, 1)[0, :, :height, :width].permute(1, 2, 0).cpu().numpy()
    if result.shape != pixels.shape or not np.isfinite(result).all():
        raise ValueError(f"Invalid PhaSR restoration: {folder}")
    return result


def scores(photo, prediction):
    valid = ((photo >= 16) & (photo <= 239)).all(axis=-1)
    retained = valid & ((prediction >= 16 / 255) & (prediction <= 239 / 255)).all(axis=-1)
    base, kept = int(valid.sum()), int(retained.sum())
    fraction = kept / base if base else 0.
    raw = float(np.median(log_rb(to_linear(photo[valid] / 255.)))) if base >= 256 else None
    treated = float(np.median(log_rb(to_linear(prediction[retained])))) if kept >= 256 and fraction >= .5 else None
    return {"scores": {"rgb": raw, "restored": treated}, "valid_pixels": base, "retained_pixels": kept,
            "coverage": fraction, "average_abs_change_rgb8": float(np.abs(prediction * 255 - photo).mean())}


def classify(rows):
    result = {}
    for method in METHODS:
        split = {}
        for held, other in zip(GROUPS, GROUPS[::-1], strict=True):
            setup = calibrate(rows[other]["png"], method)
            threshold = setup["threshold"]
            looked_at = {}
            for encoding in ENCODINGS:
                looked_at[encoding] = {}
                for state, record in rows[held][encoding].items():
                    value = record["scores"][method]
                    pred = value >= threshold if value is not None and threshold is not None else None
                    looked_at[encoding][state] = {"predicted_edit": pred, "correct": pred == state.endswith("-on")}
            split[held] = {**setup, "evaluation": looked_at}
        outcomes = [row for trial in split.values() for encoding in trial["evaluation"].values() for row in encoding.values()]
        result[method] = {"tested": len(outcomes), "correct": sum(row["correct"] for row in outcomes),
                          "classified": sum(row["predicted_edit"] is not None for row in outcomes), "split": split}
    return result


def panel(output, group, entries):
    image = Image.new("RGB", (540, 4 * 286), "#20252e")
    pen = ImageDraw.Draw(image)
    for index, state in enumerate(STATES):
        row = entries[group]["png"][state]
        for col, role in enumerate(("source", "restored")):
            x, y = col * 270, index * 286
            pen.text((x + 6, y + 5), f"{state} / {role}", fill="white")
            path = output / group / "png" / state / row[f"{role}_png"]
            with Image.open(path) as tile:
                image.paste(tile, (x + (270 - tile.width) // 2, y + 22 + (256 - tile.height) // 2))
    path = output / f"{group}-comparison.png"
    image.save(path)
    return digest(path)


@torch.inference_mode()
def run(source, intake, depth_dir, output, reverse):
    start = monotonic()
    torch.manual_seed(5)
    torch.backends.cudnn.benchmark = False
    verify_source(intake, depth_dir)
    dino_dir = intake.parent / "dinolight-intake-v1" / f"dinov2-{DINO_REV}"
    if not dino_dir.is_dir():
        raise FileNotFoundError(dino_dir)
    sys.path[:0] = [str(intake / "source"), str(depth_dir)]
    verify(source / "inputs.json", SOURCE_HASH)
    manifest = json.loads((source / "inputs.json").read_bytes())
    rows = {g: {e: {} for e in ENCODINGS} for g in GROUPS}
    entries = [(group, encoding, state, *read_reference(source, manifest, group, encoding, state))
               for group in GROUPS for encoding in ENCODINGS for state in STATES]
    if reverse:
        entries.reverse()
    output.mkdir()
    geometry(entries, depth_dir, output)
    print("Depth and normal maps ready", flush=True)
    model, dino = load_predictor(intake, dino_dir)
    for group, encoding, state, photo, identity in entries:
        folder = output / group / encoding / state
        prediction = restored(model, dino, photo, folder)
        np.save(folder / "restored.npy", prediction, allow_pickle=False)
        Image.fromarray(photo).save(folder / "source.png")
        Image.fromarray(np.rint(255 * prediction).astype(np.uint8)).save(folder / "restored.png")
        rows[group][encoding][state] = {**scores(photo, prediction), "input_sha256": identity,
                                        "source_png": "source.png", "restored_png": "restored.png",
                                        "sha256": {path.name: digest(path) for path in sorted(folder.iterdir())}}
        if monotonic() - start > 180:
            raise TimeoutError("Fixed inference time budget exceeded")
        print(f"{group} {encoding} {state}", flush=True)
    tables = classify(rows)
    report = {"protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "source_sha256": SOURCE_HASH, "depth_sha256": DEPTH_HASH, "dino_sha256": DINO_HASH, "weight_sha256": WEIGHT_HASH,
              "pinned_source_receipt": CODE_BLOBS, "outputs": rows, "classification": tables,
              "passed": tables["restored"]["correct"] == 16 and tables["rgb"]["correct"] < 16,
              "panels": {group: panel(output, group, rows) for group in GROUPS}}
    (output / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{monotonic()-start:.2f}s / peak CUDA allocated {torch.cuda.max_memory_allocated()/2**20:.0f} MiB", flush=True)
    print({name: data["correct"] for name, data in tables.items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("source", "intake", "depth_dir", "output"):
        parser.add_argument(name, type=lambda value: Path(value).resolve())
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
