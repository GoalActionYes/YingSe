"""Screen the official Deep Preset temperature output on frozen mixed-light inputs."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image
import torch

from probe_deep_preset_two_image import load_model
from probe_warm_codec_training import (
    ENCODINGS, FAMILIES, LOOK, ROLES, apply_table, areas, checked_rgb, digest, finish_spatial,
    measure, panel, read_export, read_tables, render, save, scalar_checks, write_json,
)


PROTOCOL = Path(__file__).with_name("deep-preset-control-readout-protocol.md")
INPUT_ID = "d77f64acc54aaca27852ea61fdf1d61a1c388dba049dcbc364ea39042eebc6e5"
EXPORT_ID = "7c1425cebee66721ccf57b53891df7a2fb750ec26dcfb3a406207284c040eed8"
TEMPERATURE = "IncrementalTemperature"


def load_head(base, assets):
    model, encoder_id = load_model(base / "deep-preset-image-assets-v1")
    receipt = json.loads((assets / "parameter-weights.json").read_bytes())
    model_receipt = json.loads((base / "deep-preset-image-assets-v1/manifest.json").read_bytes())
    if (receipt["prefix_sha256"], receipt["revision"]) != (model_receipt["prefix_sha256"], model_receipt["revision"]):
        raise ValueError("The parameter head is from a different release")
    expected = {k: v for k, v in model.state_dict().items() if k.startswith("llayer_")}
    if set(expected) != set(receipt["layout"]):
        raise ValueError("The parameter layers are incomplete")
    weights = {}
    for name, entry in receipt["layout"].items():
        shape = tuple(entry["shape"])
        if tuple(expected[name].shape) != shape:
            raise ValueError(f"Unexpected parameter shape {name}")
        weight = torch.empty(entry["count"], dtype=torch.float32, device="cuda")
        offset = 0
        for i, (file, start, end) in enumerate(entry["ranges"]):
            block = (assets / file).read_bytes()
            if len(block) != end - start or sha256(block).hexdigest() != receipt["range_sha256"][file]:
                raise ValueError(f"Parameter range mismatch {file}")
            if i == 0 and struct.unpack_from("<q", block)[0] != entry["count"]:
                raise ValueError(f"Parameter storage length mismatch {name}")
            data = np.frombuffer(block, dtype="<f4", offset=0 if i else 8).copy()
            if not np.isfinite(data).all():
                raise ValueError(f"Nonfinite parameter in {name}")
            weight[offset:offset + data.size].copy_(torch.from_numpy(data))
            offset += data.size
        if offset != weight.numel():
            raise ValueError(f"Incomplete parameter {name}")
        weights[name] = weight.reshape(shape)
    missing, extra = model.load_state_dict(weights, strict=False, assign=True)
    if extra or set(missing) != set(model.state_dict()) - set(expected):
        raise ValueError("Parameter checkpoint failed to load")
    schema_path = assets / "base_presets.json"
    if digest(schema_path) != receipt["schema_sha256"]:
        raise ValueError("Preset schema changed")
    schema = json.loads(schema_path.read_bytes())
    if len(schema["keys"]) != 69 or TEMPERATURE not in schema["keys"]:
        raise ValueError("The author's 69-control schema is required")
    return model, schema, {"encoder_sha256": encoder_id, "head_receipt_sha256": digest(assets / "parameter-weights.json")}


def photo_tensor(rgb):
    image = Image.fromarray(rgb).resize((352, 352), Image.Resampling.BICUBIC)
    value = np.array(image) / 255.0
    value = ((value - 0.5) / 0.5).astype(np.float32)
    return torch.from_numpy(value.transpose(2, 0, 1)[None]).cuda()


@torch.inference_mode()
def read_controls(model, schema, target, reference):
    image, vector, features = model.stylize(target, photo_tensor(reference), True, preset_only=True)
    result = vector.cpu().numpy()[0]
    keys = schema["keys"]
    if image is not None or features.shape != (1, 1024) or result.shape != (69,) or not np.isfinite(result).all():
        raise ValueError("Unexpected official preset output")
    low = np.array([schema["min"][name] for name in keys])
    high = np.array([schema["max"][name] for name in keys])
    # Follow the author's normalized-to-editor mapping and rounding.
    values = np.rint((result + 1) / 2 * (high - low) + low).astype(np.int16)
    return {name: int(value) for name, value in zip(keys, values, strict=True)}


def fit_temperature_cuts(raw, families):
    mean = {}
    for family in FAMILIES:
        groups = sorted(case for case, origin in families.items() if origin == family and case.endswith("/png"))
        mean[family] = {
            state: float(np.mean([raw[case][role][TEMPERATURE] for case in groups
                                  for role in ROLES if role.endswith("-" + state)]))
            for state in ("off", "on")
        }
    return {
        family: {"training_sources": sorted(k for k in mean if k != family),
                 "temperature": float(np.mean([v for k, endpoints in mean.items() if k != family
                                               for v in endpoints.values()]))}
        for family in (*FAMILIES, "uw")
    }, mean


def run(base, assets, out, reverse):
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    frozen = base / "warm-codec-training-input"
    if (digest(frozen / "inputs.json"), digest(frozen / "exports.json")) != (INPUT_ID, EXPORT_ID):
        raise ValueError("The frozen source cases or baseline renders changed")
    manifest = json.loads((frozen / "inputs.json").read_bytes())
    baselines = json.loads((frozen / "exports.json").read_bytes())
    original = checked_rgb(frozen / manifest["target_file"], manifest["target"])
    model, schema, identity = load_head(base, assets)
    target = photo_tensor(original)
    same_prediction = read_controls(model, schema, target, original)
    entries = manifest["references"]
    cases = {f"{group}/{encoding}": (row["family"], row["states"][encoding])
             for group, row in entries.items() for encoding in ENCODINGS}
    families = {name: family for name, (family, _) in cases.items()}
    controls = {}
    for case, (_, rows) in sorted(cases.items(), reverse=reverse):
        controls[case] = {
            role: read_controls(model, schema, target, checked_rgb(frozen / row["file"], row["sha256"]))
            for role, row in sorted(rows.items(), reverse=reverse)
        }
    cuts, training_means = fit_temperature_cuts(controls, families)
    decisions = {
        case: {role: "on" if row[TEMPERATURE] > cuts[families[case]]["temperature"] else "off"
               for role, row in groups.items()}
        for case, groups in controls.items()
    }
    out.mkdir(exist_ok=False)
    write_json(out / "predictions.json", {"identity": identity, "controls": controls, "same": same_prediction,
                                        "thresholds": cuts, "training_means": training_means, "decisions": decisions})

    tables, ids, _ = read_tables(base / "openstill-look-intake-source")
    if ids[LOOK] != manifest["look"]:
        raise ValueError("The predeclared warming operation changed")
    warmer = apply_table(original, tables[LOOK])
    same = render(original, original, warmer, "on", original)
    np.testing.assert_array_equal(same, original)
    same_sha = save(out / "same.png", same)
    paths = {}
    for case, (_, rows) in sorted(cases.items(), reverse=reverse):
        folder = out / case
        folder.mkdir(parents=True)
        paths[case] = {}
        for role, row in sorted(rows.items(), reverse=reverse):
            reference = checked_rgb(frozen / row["file"], row["sha256"])
            result = render(reference, original, warmer, decisions[case][role], original)
            paths[case][role] = save(folder / f"{role}.png", result)
    write_json(out / "renders.json", {"outputs": paths, "same": same_sha})

    # Apply pre-existing masks and read diagnostic answers only during scoring.
    masks = areas(original, "portrait")
    results = {}
    for case, (family, rows) in sorted(cases.items()):
        old = {}
        for mode, baseline in baselines.items():
            records = baseline["outputs"][case]
            if any(records[role]["reference"] != rows[role]["sha256"] for role in ROLES):
                raise ValueError(f"Baseline reference differs for {case}")
            old[mode] = {role: read_export(frozen / mode / "cases" / case / f"{role}.png",
                                           records[role]["output"], original.shape) for role in ROLES}
        old["half"] = {role: finish_spatial(original, frame, .5) for role, frame in old["13"].items()}
        frames = {role: read_export(out / case / f"{role}.png", paths[case][role], original.shape) for role in ROLES}
        scores = {name: measure(original, warmer, frameset, masks) for name, frameset in {**old, "preset": frames}.items()}
        previous = scalar_checks(scores["13"])
        loss = [k for k, passing in scalar_checks(scores["preset"]).items() if previous[k] and not passing]
        board = panel(out / case / "compare.png", {
            "expected": {"original": original, "warm": warmer},
            **{role: {"reference": checked_rgb(frozen / row["file"], row["sha256"]),
                      "13": old["13"][role], "preset": frames[role]} for role, row in rows.items()}
        })
        results[case] = {"family": family, "scores": scores, "losses": loss, "board_sha256": board}
    grouped = {}
    for family in (*FAMILIES, "uw"):
        grouped[family] = {}
        for encoding in ENCODINGS:
            by_case = [key for key, name in families.items() if name == family and key.endswith("/" + encoding)]
            grouped[family][encoding] = {
                "total_per_state": 2 * len(by_case),
                "off_correct": sum(decisions[key][r] == "off" for key in by_case for r in ROLES if r.endswith("-off")),
                "on_correct": sum(decisions[key][r] == "on" for key in by_case for r in ROLES if r.endswith("-on")),
                "complete": sum(results[key]["scores"]["preset"]["exact_gate"] for key in by_case),
            }
    losses = sum(len(x["losses"]) for x in results.values())
    advance = not losses and all(x["jpeg"]["complete"] >= 1 and all(
        4 * x["jpeg"][f"{state}_correct"] >= 3 * x["jpeg"]["total_per_state"] for state in ("off", "on")
    ) for x in grouped.values())
    totals = {mode: sum(row["scores"][mode]["exact_gate"] for row in results.values())
              for mode in ("1.3", "13", "half", "preset")}
    write_json(out / "results.json", {"protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
                                     "by_family": grouped, "through_gate": totals, "lost_13_checks": losses,
                                     "advance": advance, "cases": results})
    print(json.dumps({"by_family": grouped, "through_gate": totals, "lost_13_checks": losses,
                      "advance": advance}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.assets, args.out, args.reverse)
