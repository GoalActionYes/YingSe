"""Run D-LUT's published per-reference fit and score existing real edited portraits."""

from argparse import ArgumentParser, Namespace
import ast
from hashlib import sha1, sha256
from pathlib import Path
import sys
from time import monotonic

import numpy as np
from PIL import Image
import torch
from torch.utils.data import DataLoader, TensorDataset

from probe_authored_portrait_axis_limits import (
    GOLD_INPUTS, REPID, checked_record, cohort,
)
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate as measure, STATES
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial

AUTHORS = "d-lut-author-source-20261206"
MANIFEST = "dd3c05bfa6c47b869c46de1678cc56fb1afdda9ca04ff4190ac5372faf497c76"
PROTOCOL = Path(__file__).with_name("d-lut-author-joint-density-protocol.md")
CASES = ("gold-home", "repid-0804")
SEED = 12213
DEVICE = "cuda"
DEADLINE_PER_REFERENCE = 165
BUDGET = 660


class Clock:
    def __init__(self, start):
        self.deadline = start + DEADLINE_PER_REFERENCE

    def info(self, line):
        print(line, flush=True)
        self.check()

    def check(self):
        if monotonic() > self.deadline:
            raise TimeoutError("The frozen reference-fit budget expired")


def author_modules(source):
    files = checked_json(source / "source-manifest.json", MANIFEST)
    for filename, required in files.items():
        raw = (source / filename).read_bytes()
        header = f"blob {len(raw)}".encode() + bytes([0])
        if sha256(raw).hexdigest() != required["sha256"] or sha1(header + raw).hexdigest() != required["git_blob"]:
            raise ValueError(f"Changed author source: {filename}")
    sys.path.insert(0, str(source.resolve()))
    from codebase.models.toy_models import EnergyScore, ToyMLP
    from codebase.runner import BasicRunner

    # Only the two numeric functions are needed from LUT.py. Its visualization imports
    # are optional for this run; execute the unchanged function bodies from the fixed blob.
    lut_file = source / "codebase" / "LUT.py"
    parsed = ast.parse(lut_file.read_text(encoding="utf8"))
    names = {"identity3d_tensor", "trilinear"}
    functions = [node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in functions} != names:
        raise ValueError("Expected both native LUT functions")
    lut = {"np": np, "torch": torch, "F": torch.nn.functional}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(lut_file), "exec"), lut)
    return BasicRunner, EnergyScore, ToyMLP, lut["identity3d_tensor"], lut["trilinear"]


def fit(author, reference):
    runner, energy, mlp, identity, _ = author
    begin = monotonic()
    clock = Clock(begin)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    np.random.seed(SEED)
    rgb = np.array(Image.fromarray(reference).resize((400, 300))).reshape(-1, 3).astype(float) / 255
    dataset = TensorDataset(torch.tensor(rgb, dtype=torch.float32, device=DEVICE))
    batches = DataLoader(dataset, batch_size=128, shuffle=True)
    settings = Namespace(device=DEVICE, train_epochs=15, learning_rate=.001, save_epoch=16)
    score = energy(mlp(3, 3, swish=True)).to(DEVICE)
    runner.train(settings, score, batches, sigma=.005, logger=clock)
    torch.cuda.synchronize()
    trained = monotonic()
    score.eval()
    grid = identity(15).unsqueeze(0).expand(50, -1, -1, -1, -1).permute(0, 2, 3, 4, 1).to(DEVICE)
    sample = runner.langevin_dynamics(score, grid, L_steps=40, eps=.0002)
    table = sample.mean(dim=0).permute(3, 0, 1, 2).detach().cpu().numpy()
    clock.check()
    if table.shape != (3, 15, 15, 15) or not np.isfinite(table).all():
        raise ValueError("Author sampling did not produce a valid finite RGB table")
    return table, {"fit_seconds": trained - begin, "sampling_seconds": monotonic() - trained}


def apply(author, original, table):
    _, _, _, _, interpolate = author
    rgb = torch.from_numpy(original.copy()).to(device=DEVICE, dtype=torch.float32) / 255
    lut = torch.from_numpy(table.copy()).to(device=DEVICE)
    out = interpolate((rgb - .5)[None] * 2, lut[None])[0].permute(1, 2, 0)
    image = (out * 255 + .5).clamp(0, 255).to(torch.uint8).cpu().numpy()
    return finish_spatial(original, image, STRENGTH)


def original_inputs(base):
    gold = checked_record(base, "gold_inputs")
    repid = checked_record(base, "repid_exports")
    target_home = (base / GOLD_INPUTS / "a" / "home-off.png", gold["photos"]["home"]["pngs"]["a"]["off"])
    target_0804 = (base / REPID / "inputs" / "0804-original.png", repid["input"]["0804"]["original"]["png"])
    return {"gold-home": checked_rgb(*target_home), "repid-0804": checked_rgb(*target_0804)}


def generate(base, out, author, targets, reverse):
    begin = monotonic()
    records = {}
    references = dict(reference_pairs(base))
    for name in sorted(CASES, reverse=reverse):
        original = targets[name]
        directory = out / name
        directory.mkdir()
        native_zero = apply(author, original, author[3](15).numpy())
        records[name] = {"same": save(directory / "same.png", original),
                         "native_step0": save(directory / "native-step0.png", native_zero),
                         "native_step0_mae": float(np.abs(native_zero.astype(np.int16) - original).mean()),
                         "states": {}}
        for role in sorted(STATES, reverse=reverse):
            if monotonic() - begin >= BUDGET:
                break
            reference = references[name][role]
            print(f"{name} / {role}", flush=True)
            try:
                table, time = fit(author, reference)
            except (TimeoutError, torch.OutOfMemoryError) as error:
                records[name]["states"][role] = {"status": type(error).__name__}
                break
            output = apply(author, original, table)
            path = directory / f"{role}-lut.npy"
            np.save(path, table, allow_pickle=False)
            records[name]["states"][role] = {
                "status": "done", "reference_rgb_sha256": sha256(reference.tobytes()).hexdigest(),
                "table": digest(path), "timing": time,
                "png": save(directory / f"{role}.png", output),
            }
            json_to(out / "predictions.json", records)
    json_to(out / "predictions.json", records)
    return records


def evaluate(base, out, author, targets, records):
    results, figures = {}, {}
    for tag, original, edited, baseline, regions, known in cohort(base):
        if tag not in CASES:
            continue
        np.testing.assert_array_equal(original, targets[tag])
        directory = out / tag
        record = records[tag]
        np.testing.assert_array_equal(checked_rgb(directory / "same.png", record["same"]), original)
        if not all(record["states"].get(role, {}).get("status") == "done" for role in STATES):
            results[tag] = {"incomplete": record["states"]}
            continue
        expected = finish_spatial(original, edited, STRENGTH)
        images = {}
        for role in STATES:
            saved = record["states"][role]
            table_path = directory / f"{role}-lut.npy"
            if digest(table_path) != saved["table"]:
                raise ValueError("Changed trained color table")
            table = np.load(table_path, allow_pickle=False)
            actual = checked_rgb(directory / f"{role}.png", saved["png"])
            np.testing.assert_array_equal(apply(author, original, table), actual)
            images[role] = actual
        arms = {
            "13": baseline,
            "13_half": {key: finish_spatial(original, frame, .5) for key, frame in baseline.items()},
            "d_lut": images,
            "known_pair": {"unchanged": original, "authored": known},
        }
        scores = {arm: measure(tag, original, expected, outputs, regions) for arm, outputs in arms.items()}
        gates = {}
        for arm, values in scores.items():
            gates[arm] = {phase: passed_image(rows) for phase, rows in values["regions"].items()}
        lost, regressed = [], {}
        for role, rows in scores["13"]["regions"].items():
            for zone, before in rows.items():
                after = scores["d_lut"]["regions"][role][zone]
                if passed_image({zone: before}) and not passed_image({zone: after}):
                    lost.append(f"{role}/{zone}")
                if before["available"] and after["available"] and after["mae"] - before["mae"] > 1:
                    regressed[f"{role}/{zone}"] = after["mae"] - before["mae"]
        results[tag] = {"scores": scores, "passed": gates, "lost": sorted(lost), "regressed": regressed}
        for state in STATES:
            figures[f"{tag}/{state}"] = {
                "target": original, "13": baseline[state], "D-LUT": images[state],
                "paired replay": arms["known_pair"][state],
                "expected": expected if state == "authored" else original,
            }
    board = panel(out / "compare.png", figures) if figures else None
    advance = (any(all(row.get("passed", {}).get("d_lut", {"missing": False}).values())
                   for row in results.values()) and
               all(not row.get("lost") and not row.get("regressed") and "incomplete" not in row
                   for row in results.values()))
    return results, board, advance


def run(base, out, reverse):
    started = monotonic()
    author = author_modules(base / AUTHORS)
    targets = original_inputs(base)
    out.mkdir()
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    records = generate(base, out, author, targets, reverse)
    result, board, advance = evaluate(base, out, author, targets, records)
    json_to(out / "results.json", {
        "model_source": MANIFEST, "baseline": CHECKPOINT, "protocol": digest(PROTOCOL), "driver": digest(Path(__file__)),
        "predictions": digest(out / "predictions.json"), "board": board, "cases": result, "advance": advance,
        "elapsed_seconds": monotonic() - started,
    })
    for case, rows in result.items():
        print(case, rows.get("passed"), rows.get("lost"), flush=True)
    print("advance", advance, f"{monotonic() - started:.2f} s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
