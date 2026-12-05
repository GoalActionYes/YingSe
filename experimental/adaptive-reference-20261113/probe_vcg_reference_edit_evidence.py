"""Compare two frozen VCG feature sources using the same real-photo render test."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from safetensors import safe_open
import torch

import probe_reference_patch_layout as layout
from probe_vcg_first_grade import EXPECTED_SHA, MODEL_FP, SIZE, activate, prepare_models, unload


PROTOCOL = Path(__file__).with_name("vcg-reference-edit-evidence-protocol.md")
AUTHOR = "vcg-author-9d58052bd70eb68ed684003619e62795825f346d"
ARMS = ("clip", "referencenet")


def project(vector, center, direction):
    return float(np.dot(vector - center, direction) / np.dot(direction, direction))


def decide(score):
    if score <= .25:
        return "off"
    if score >= .75:
        return "on"
    return "fallback"


def calibrate(features):
    labels = {role: role.rsplit("-", 1)[1] for role in features}
    off, on = (np.mean([value for key, value in features.items() if labels[key] == state], axis=0)
               for state in ("off", "on"))
    direction = on - off
    if np.linalg.norm(direction) <= 1e-8:
        return None, {}
    fitted = {role: project(value, off, direction) for role, value in features.items()}
    valid = all(decide(score) == labels[role] for role, score in fitted.items())
    return (off, direction) if valid else None, fitted


@torch.inference_mode()
def extract(base, images):
    source = base / "vcg-source-intake-v1"
    checkpoint = source / "vcg_combined_fp16.safetensors"
    models, aliases, processor, _, hooks, _ = prepare_models(source, base / AUTHOR, checkpoint)
    anchor = Image.new("RGB", (SIZE, SIZE), (128, 128, 128))
    resized = {"anchor": anchor, **{key: Image.fromarray(image).resize((SIZE, SIZE))
                                    for key, image in images.items()}}
    pooled, latents, result = {}, {}, {}
    with safe_open(checkpoint, framework="pt", device="cpu") as weights:
        clip = models["clip_vision"]
        activate(weights, clip, "clip_vision", aliases["clip_vision"], torch.float32)
        for key, image in resized.items():
            tensor = processor(images=image, return_tensors="pt").pixel_values.to("cuda")
            pooled[key] = clip.vision_model(pixel_values=tensor).pooler_output[:, None].cpu()
        unload(clip)

        vae = models["vae"]
        activate(weights, vae, "vae", aliases["vae"], MODEL_FP)
        for key, image in resized.items():
            tensor = torch.from_numpy(np.array(image)).to(device="cuda", dtype=MODEL_FP)
            tensor = tensor.permute(2, 0, 1)[None] / 127.5 - 1
            latents[key] = (vae.encode(tensor).latent_dist.mean * .18215).cpu()
        unload(vae)

        model = models["referencenet"]
        writer, _ = hooks
        activate(weights, model, "referencenet", aliases["referencenet"], MODEL_FP)
        timestep = torch.zeros((), device="cuda", dtype=torch.long)
        blocks = [module for module in model.modules() if hasattr(module, "bank")]
        for key in resized:
            pair = torch.cat((latents[key], latents["anchor"])).to("cuda")
            conditioning = torch.cat((pooled[key], pooled["anchor"])).to("cuda", dtype=MODEL_FP)
            model(pair, timestep, encoder_hidden_states=conditioning, return_dict=False)
            means = [bank.float().mean(dim=1).ravel() / np.sqrt(bank.shape[-1])
                     for module in blocks for bank in module.bank]
            result[key] = {"clip": (pooled[key] - pooled["anchor"]).numpy().ravel().astype(np.float64),
                           "referencenet": torch.cat(means).cpu().numpy().astype(np.float64)}
            writer.clear()
        unload(model)
    assert all(np.array_equal(values, np.zeros_like(values)) for values in result.pop("anchor").values())
    return result, len(blocks)


def run(base, out, reverse):
    started = monotonic()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = layout.checked_json(archive / "inputs.json", layout.INPUTS)
    exports = layout.checked_json(archive / "exports.json", layout.EXPORTS)
    king = base / "mit-complete-lamp-20261205-a"
    kingston = layout.KINGSTON
    king_exports = layout.checked_json(king / "exports.json", layout.KINGSTON_EXPORTS)
    captures = layout.cohorts(base)
    lut = layout.read_tables(base / "openstill-look-intake-source")[0]["golden-hour"]
    groups = {}
    for name in sorted(exports["outputs"], reverse=reverse):
        family, fmt = name.split("/")
        paths = {role: archive / "inputs" / name / f"{role}.{fmt}" for role in layout.ROLES}
        records = exports["outputs"][name]
        if any(inputs[family][fmt][role]["input"] != records[role]["reference"] for role in paths):
            raise ValueError("Reference and archived export input differ")
        groups[name] = (paths, archive / "13", records, family, exports)
    king_paths = {role: king / "source" / kingston / f"{role}.png" for role in layout.ROLES}
    for family in ("mit", "gros"):
        name = f"{family}/{kingston}"
        groups[name] = (king_paths, king / "normal", king_exports["outputs"][name], family, king_exports)

    images = {}
    for name, (paths, _, records, _, _) in groups.items():
        for role in sorted(paths, reverse=reverse):
            key = "kingston" if name.endswith(kingston) else name
            images[f"{key}/{role}"] = layout.checked_rgb(paths[role], records[role]["reference"])
    features, blocks = extract(base, images)
    out.mkdir()
    # Record all judgments before reading the held-out target scoring images.
    report = {"checkpoint": EXPECTED_SHA, "attention_blocks": blocks,
              "protocol": sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "feature_sha256": {name: {arm: sha256(value.astype("<f8").tobytes()).hexdigest()
                                        for arm, value in values.items()} for name, values in features.items()},
              "arms": {}}
    for arm in ARMS:
        calibration = {family: calibrate({role: features[f"{family}/png/{role}"][arm] for role in layout.ROLES})
                       for family in layout.MATCHED}
        decisions, scores = {}, {}
        for name, (_, _, _, family, _) in groups.items():
            pressure = name.endswith(kingston) or family not in layout.MATCHED
            sources = list(calibration) if pressure else [layout.MATCHED[family]]
            key = "kingston" if name.endswith(kingston) else name
            decisions[name], scores[name] = {}, {}
            for role in layout.ROLES:
                vector = features[f"{key}/{role}"][arm]
                values = {donor: (project(vector, *calibration[donor][0]) if calibration[donor][0] is not None
                                  else None) for donor in sources}
                votes = {decide(value) if value is not None else "fallback" for value in values.values()}
                scores[name][role] = values
                decisions[name][role] = votes.pop() if len(votes) == 1 else "fallback"

        report["arms"][arm] = dict(calibration={name: {"valid": model is not None, "scores": scores}
                                              for name, (model, scores) in calibration.items()},
                                   decisions=decisions, scores=scores)
    (out / "decisions.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                        encoding="utf-8")
    for arm, evidence in report["arms"].items():
        results = {}
        for name, (paths, archive13, records, family, archive_exports) in groups.items():
            target, regions = captures[family][2:4]
            identity = archive_exports["targets"][name]
            same = layout.checked_rgb(archive13 / f"identity-{identity}.png", archive_exports["identities"][identity])
            np.testing.assert_array_equal(same, target)

            def files(role):
                return paths[role], archive13 / "cases" / name / f"{role}.png"

            results[name] = layout.evaluate(name, out / arm, files, records, evidence["decisions"][name],
                                            target, regions, lut)
            if monotonic() - started > 240:
                raise TimeoutError("Fixed development budget exhausted")
        primary = [f"{family}/{fmt}" for family in layout.MATCHED for fmt in layout.FORMATS]
        correct = sum(evidence["decisions"][name][role] == role.rsplit("-", 1)[1]
                      for name in primary for role in layout.ROLES)
        exact = sum(results[name]["candidate"]["exact_gate"] for name in primary)
        pressure = all(all(row["pressure"].values()) for name, row in results.items() if name not in primary)
        evidence.update(results=results, summary=dict(correct=correct, exact=exact, pressure=pressure))
        print(arm, evidence["summary"], flush=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Wall time {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
