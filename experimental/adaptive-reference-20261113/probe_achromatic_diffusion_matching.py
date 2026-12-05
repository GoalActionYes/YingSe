"""Compare RGB and grayscale correspondence before rendering RGB-only local edits."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import numpy as np
from PIL import Image
import torch
from torch.nn import functional as F

from dense_anchors import match_anchors, color_from_anchors
from probe_ordinary_local_response import (
    GALLERY, GALLERY_RESULTS_SHA, GROUPS, MANIFEST_SHA, PRESERVATION, REPID, REPID_MASKS,
    STRENGTH, admit, checked_json, checked_record, checked_rgb, digest, finish_spatial,
    inputs, json_to, measure, panel, passed_image, regions, save, scored,
)
from segment import Segmenter

PROTOCOL = Path(__file__).with_name("achromatic-diffusion-matching-protocol.md")
GRID = (24, 24)
METHODS = ("rgb_matching", "gray_matching")
SIZE = 384


class Correspondences:
    def __init__(self, source):
        from diffusers import DDIMScheduler, StableDiffusionPipeline

        model = StableDiffusionPipeline.from_pretrained(
            source, torch_dtype=torch.float16, use_safetensors=True, local_files_only=True,
            safety_checker=None, feature_extractor=None, requires_safety_checker=False,
        ).to("cuda")
        self.unet, self.vae = model.unet.eval(), model.vae.eval()
        tokens = model.tokenizer("", padding="max_length", max_length=model.tokenizer.model_max_length,
                                 return_tensors="pt")
        self.text = model.text_encoder(tokens.input_ids.to("cuda"))[0]
        self.scheduler = DDIMScheduler.from_pretrained(source, subfolder="scheduler", local_files_only=True)
        self.step = torch.tensor([261], device="cuda")
        self.cache = {}

    def get(self, rgb, identity):
        if identity in self.cache:
            return self.cache[identity]
        from hashlib import sha256

        photo = Image.fromarray(rgb).resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        grayscale = photo.convert("L").convert("RGB")
        seed = int.from_bytes(sha256(grayscale.tobytes()).digest()[:8], "little")
        rng = torch.Generator(device="cuda").manual_seed(seed)
        reps = {}
        for method, image in zip(METHODS, (photo, grayscale), strict=True):
            frame = torch.from_numpy(np.array(image)).permute(2, 0, 1)[None].to("cuda", dtype=torch.float16) / 127.5 - 1
            latent = self.vae.encode(frame).latent_dist.mode() * self.vae.config.scaling_factor
            rng.manual_seed(seed)
            feats = []
            for _ in range(2):
                noise = torch.randn(latent.shape, generator=rng, device="cuda", dtype=latent.dtype)
                noisy = self.scheduler.add_noise(latent, noise, self.step)
                captured = []
                hook = self.unet.up_blocks[1].register_forward_hook(
                    lambda module, arguments, result: captured.append(result.float())
                )
                try:
                    self.unet(noisy, self.step, encoder_hidden_states=self.text)
                finally:
                    hook.remove()
                feats.append(captured[0])
            feature = torch.stack(feats).mean(dim=0)
            if feature.shape[-2:] != GRID or not torch.isfinite(feature).all():
                raise ValueError("Unexpected diffusion features")
            reps[method] = feature[0].flatten(1).T.contiguous()
        colors = F.avg_pool2d(torch.from_numpy(np.array(photo)).permute(2, 0, 1)[None].to("cuda").float() / 255, 16)
        self.cache[identity] = (reps, colors[0].flatten(1).T.contiguous())
        return self.cache[identity]

    def render(self, original, reference, original_id, ref_id):
        if np.array_equal(original, reference):
            return {method: original.copy() for method in METHODS}, {"identity": True}
        first, _ = self.get(original, original_id)
        second, palette = self.get(reference, ref_id)
        source = torch.from_numpy(original.copy()).permute(2, 0, 1)[None].to("cuda").float() / 255
        result, notes = {}, {}
        for method in METHODS:
            anchors, confidence = match_anchors(first[method], second[method], palette)
            output, diagnostics = color_from_anchors(source, anchors.T.reshape(1, 3, *GRID),
                                                    confidence.reshape(1, 1, *GRID), spatial=True, strength=STRENGTH)
            result[method] = np.rint(output[0].permute(1, 2, 0).cpu().numpy() * 255).astype(np.uint8)
            notes[method] = diagnostics
        return result, notes


def evaluate(base, out, records):
    source = base / "sage-gallery-source-20261205"
    files = {row["file"]: row["sha256"] for row in checked_json(source / "manifest.json", MANIFEST_SHA)}
    archive = checked_json(base / GALLERY / "results.json", GALLERY_RESULTS_SHA)
    repid = checked_record(base, "repid_report")
    segmenter = Segmenter()
    findings, figures = {}, {}
    try:
        for key, record in sorted(records.items()):
            group, token = key.split("/", 1)
            path = out / key
            original = checked_rgb(path / "original.png", record["original"])
            prediction = {arm: checked_rgb(path / f"{arm}.png", sha) for arm, sha in record["outputs"].items()}
            pictures = {"original": original, **prediction}
            if group == "gallery":
                name = f"{token}_result.jpg"
                authored = checked_rgb(source / name, files[name])
                _, aligned = admit(original, authored)
                if aligned != archive["cases"][token]["aligned"]:
                    raise ValueError("Archived gallery geometry changed")
                if not aligned:
                    findings[key] = {"scored": False}
                    figures[key] = pictures
                    continue
                desired = finish_spatial(original, authored, STRENGTH)
                masks = {zone: mask for zone, mask in regions(segmenter, original).items()
                         if zone in ("whole", "face", "pale")}
                scores = {arm: scored(frame, original, desired, masks) for arm, frame in prediction.items()}
                for arm in ("stable", "13"):
                    if scores[arm] != archive["cases"][token]["metrics"][arm]:
                        raise ValueError(f"Archived score changed in {key} {arm}")
            else:
                person, phase = token.split("/")
                folder = base / REPID / person
                desired = original if phase == "original" else checked_rgb(folder / "desired.png",
                                                                          repid["pairs"][person]["files"]["desired"])
                masks_path = folder / "areas.npz"
                if digest(masks_path) != REPID_MASKS[person]:
                    raise ValueError(f"Archived areas changed in {key}")
                with np.load(masks_path, allow_pickle=False) as stored:
                    masks = dict(stored)
                scores = {}
                for arm, frame in prediction.items():
                    values = {zone: measure(frame, original, desired, area) for zone, area in masks.items()}
                    available = {zone: row for zone, row in values.items() if row["available"]}
                    scores[arm] = {"regions": values, "joint": bool(available) and passed_image(available)}
            base_zones = scores["13"]["regions"]
            gray_zones = scores["gray_matching"]["regions"]
            lost = sorted(zone for zone, old in base_zones.items()
                          if passed_image({zone: old}) and not passed_image({zone: gray_zones[zone]}))
            losses = {zone: gray_zones[zone]["mae"] - base_zones[zone]["mae"] for zone in PRESERVATION & base_zones.keys()
                      if base_zones[zone]["available"] and gray_zones[zone]["mae"] >= base_zones[zone]["mae"] + 1}
            findings[key] = {"scored": True, "scores": scores, "lost": lost, "critical_regressions": losses}
            figures[key] = {**pictures, "authored": desired}
    finally:
        segmenter.close()
    charts = {group: panel(out / f"{group}-compare.png", {key: row for key, row in figures.items()
                                                          if key.startswith(group + "/")}) for group in GROUPS}
    return findings, charts


@torch.inference_mode()
def run(base, model, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    identities = {name: digest(model / name) for name in ("model_index.json", "unet/diffusion_pytorch_model.safetensors",
                                                          "vae/diffusion_pytorch_model.safetensors",
                                                          "text_encoder/model.safetensors", "scheduler/scheduler_config.json")}
    engine = Correspondences(model)
    order = sorted(f"{group}/{token}" for group, group_cases in GROUPS.items() for token in group_cases)
    sources = base / "sage-gallery-source-20261205"
    repid = base / REPID / "inputs"
    out.mkdir()
    records = {}
    for key, original, baselines, known in inputs(base, order[::-1] if reverse else order):
        group, token = key.split("/", 1)
        if group == "gallery":
            path = sources / f"{token}_reference.jpg"
        else:
            person, phase = token.split("/")
            donor = "0804" if person == "1831" else "1831"
            path = repid / f"{donor}-{phase}.png"
        reference = checked_rgb(path, known["reference"])
        target_identity = known["original"]
        outputs, notes = engine.render(original, reference, target_identity, known["reference"])
        same, _ = engine.render(original, original, target_identity, target_identity)
        for frame in same.values():
            np.testing.assert_array_equal(frame, original)
        dest = out / key
        dest.mkdir(parents=True)
        frames = {**{arm: images["on"] for arm, images in baselines.items()}, **outputs}
        records[key] = {"original": save(dest / "original.png", original),
                        "outputs": {arm: save(dest / f"{arm}.png", frame) for arm, frame in frames.items()},
                        "notes": notes, "inputs": known}
        if monotonic() - start > 300:
            raise TimeoutError("Exceeded fixed inference budget")
        print(key, flush=True)
    json_to(out / "predictions.json", dict(sorted(records.items())))
    del engine
    found, charts = evaluate(base, out, records)
    tally = {arm: sum(case["scores"][arm]["joint"] for case in found.values() if case["scored"])
             for arm in ("stable", "13", *METHODS)}
    new = [name for name, row in found.items() if row["scored"] and row["scores"]["gray_matching"]["joint"]
           and not row["scores"]["rgb_matching"]["joint"] and not row["scores"]["13"]["joint"]]
    losses = [name for name, row in found.items() if row["scored"] and (row["lost"] or row["critical_regressions"])]
    advance = not losses and set(name.split("/")[0] for name in new) == set(GROUPS)
    elapsed = monotonic() - start
    if elapsed > 300:
        raise TimeoutError("Exceeded fixed run budget")
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)),
                                  "asset_sha256": identities, "predictions": digest(out / "predictions.json"),
                                  "counts": tally, "new": new, "losses": losses, "advance": advance, "cases": found,
                                  "charts": charts})
    print(tally, new, losses, "advance", advance, round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "model", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
