"""Compare equal-budget continuous grade learning with real capture coverage."""

from argparse import ArgumentParser
from itertools import product
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch
from torch import nn

from probe_fuji_classic_chrome import areas
from probe_lutbench_shared_look_coverage import measure
from probe_pixls_creator_gold200 import REGIONS
from probe_rawmakase_warm_portraits import areas_for, imported_exports
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, read_export
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("real-capture-continuous-grade-protocol.md")
SOURCE_SHA = "d77f64acc54aaca27852ea61fdf1d61a1c388dba049dcbc364ea39042eebc6e5"
WALL_SHA = "e050a7f9b95283f3149fe58060ca3fd49f0548d849d41ee434c0521657f587af"
GOLD_SHA = "2cc0b4b5aa60d877ac43b0e15eb708e7a978cc479beccad1a8adf8ccd1a885ca"
FAMILIES = ("ambient", "gros", "mit", "uw")
LIGHTS = ("base", "captured")
ARMS = ("one_capture", "real_switch")
TRAIN_GRADES = tuple(product((-.8, 0., .8), repeat=3))
TEST_GRADES = {"off": (0., 0., 0.), "warm": (.65, -.55, .50), "cool": (-.65, .55, -.50)}
LUMA = np.array([.2126, .7152, .0722], dtype=np.float32)
COLOR = np.array([.065, 0., -.065], dtype=np.float32)
SEED = 20261204
UPDATES = 160


def apply_grade(rgb, params):
    warmth, saturation, contrast = np.asarray(params, dtype=np.float32)
    signal = rgb.astype(np.float32) / 255
    y = signal @ LUMA
    output = .5 + (y[..., None] - .5) * (1 + .24 * contrast)
    output = output + (signal - y[..., None]) * (1 + .35 * saturation) + COLOR * warmth
    return np.rint(output.clip(0, 1) * 255).astype(np.uint8)


def compact(rgb):
    return np.asarray(Image.fromarray(rgb).resize((64, 64), Image.Resampling.BOX))


def model():
    torch.manual_seed(SEED)
    return nn.Sequential(nn.Conv2d(3, 12, 5, stride=2, padding=2), nn.GELU(),
                         nn.Conv2d(12, 24, 3, stride=2, padding=1), nn.GELU(),
                         nn.Conv2d(24, 32, 3, stride=2, padding=1), nn.GELU(),
                         nn.AdaptiveAvgPool2d((2, 2)), nn.Flatten(), nn.Linear(128, 3), nn.Tanh())


def get_tensor(photos):
    return torch.from_numpy(np.stack(photos)).permute(0, 3, 1, 2).float().div_(255)


def sources(base):
    archive = base / "warm-codec-training-input"
    manifest = checked_json(archive / "inputs.json", SOURCE_SHA)
    photos, identity = {}, {}
    for group, row in sorted(manifest["references"].items()):
        shots = row["states"]["png"]
        photos[group] = {light: checked_rgb(archive / shots[f"{light}-off"]["file"],
                                            shots[f"{light}-off"]["sha256"]) for light in LIGHTS}
        identity[group] = {light: shots[f"{light}-off"]["sha256"] for light in LIGHTS}
    targets = {"portrait": Picture(archive / manifest["target_file"], manifest["target"])}
    wall = base / "target-lamp-crossed-look-a"
    wall_record = checked_json(wall / "inputs.json", WALL_SHA)["mit"]["target"]["target-base"]
    targets["room"] = Picture(wall / "input/mit/target-base.png", wall_record["png"])
    if len(photos) != 7 or {name.split("-")[0] for name in photos} != set(FAMILIES):
        raise ValueError("Unexpected capture groups")
    return photos, identity, targets


def learn(photos, out, reverse):
    batches = {}
    for group, rows in sorted(photos.items()):
        compact_views = {lamp: compact(rgb) for lamp, rgb in rows.items()}
        batches[group] = {lamp: get_tensor([apply_grade(rgb, grade) for grade in TRAIN_GRADES])
                          for lamp, rgb in compact_views.items()}
    ground = torch.tensor(TRAIN_GRADES, dtype=torch.float32)
    fits, evidence = {}, {}
    for family in FAMILIES[::-1] if reverse else FAMILIES:
        used = [name for name in sorted(photos) if name.split("-")[0] != family]
        train_truth = ground.repeat(2 * len(used), 1)
        order = np.random.default_rng(SEED).integers(0, len(train_truth), (UPDATES, 32))
        fits[family], evidence[family] = {}, {}
        for arm, second in zip(ARMS, LIGHTS, strict=True):
            bank = torch.cat([batches[name][light] for name in used for light in ("base", second)])
            engine = model()
            optimizer = torch.optim.AdamW(engine.parameters(), lr=.002)
            for index in order:
                prediction = engine(bank[index])
                loss = nn.functional.smooth_l1_loss(prediction, train_truth[index])
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            engine.eval()
            with torch.inference_mode():
                error = (engine(bank) - train_truth).abs().mean().item()
            weight = out / f"{family}-{arm}.pt"
            torch.save(engine.state_dict(), weight)
            fits[family][arm] = engine
            evidence[family][arm] = {"updates": UPDATES, "samples": len(train_truth), "mean_error": error,
                                     "training_groups": used, "weight_sha256": digest(weight)}
        print(f"trained holdout: {family}", flush=True)
    return fits, evidence


def evaluate_params(fits, rgb):
    with torch.inference_mode():
        return tuple(float(value) for value in fits(get_tensor([compact(rgb)]))[0].tolist())


def assemble(photos, targets, output, reverse):
    cases, rgb_refs = {}, {}
    for group in sorted(photos, reverse=reverse):
        family = group.split("-")[0]
        if family in cases:
            continue
        # Freeze the same first capture for both orders of the cases.
        first = min(key for key in photos if key.split("-")[0] == family)
        target = targets["portrait" if family in ("ambient", "mit") else "room"]
        refs = {}
        folder = output / "references" / family
        folder.mkdir(parents=True)
        for lamp in LIGHTS[::-1] if reverse else LIGHTS:
            for state in reversed(TEST_GRADES) if reverse else TEST_GRADES:
                name = f"{lamp}-{state}"
                rgb = apply_grade(photos[first][lamp], TEST_GRADES[state])
                path = folder / f"{name}.png"
                refs[name] = Picture(path, save(path, rgb))
                rgb_refs[(family, name)] = rgb
        cases[family] = Case(target, refs, {})
    return cases, rgb_refs


def ratings(frame, original, truth, masks, start=None):
    return {zone: measure(frame, original, truth, mask, start) for zone, mask in masks.items()}


def score_fields(fitted, refs, family, original, out):
    parameters, images = {}, {}
    for arm, engine in fitted.items():
        parameters[arm], images[arm] = {}, {}
        for role, reference in refs.items():
            value = evaluate_params(engine, reference)
            frame = finish_spatial(original, apply_grade(original, value), STRENGTH)
            trial = out / family / arm
            trial.mkdir(parents=True, exist_ok=True)
            parameters[arm][role] = {"value": value, "sha256": save(trial / f"{role}.png", frame)}
            images[arm][role] = frame
    return parameters, images


def compare(cases, rgb_refs, fits, receipt, output):
    rows, boards = {}, {}
    for family, case in cases.items():
        original = checked_rgb(case.target.path, case.target.sha256)
        fields = {name: rgb_refs[(family, name)] for name in case.references}
        predictions, images = score_fields(fits[family], fields, family, original, output)
        for name, manifest in receipt.items():
            same = manifest["identities"][case.target.sha256]
            np.testing.assert_array_equal(read_export(output / name / f"identity-{case.target.sha256}.png",
                                                      same, original.shape), original)
            images[name] = {role: read_export(output / name / "cases" / family / f"{role}.png",
                                               row["output"], original.shape)
                            for role, row in manifest["outputs"][family].items()}
        images["half"] = {role: finish_spatial(original, frame, .5) for role, frame in images["13"].items()}
        masks = areas(original, "portrait" if family in ("ambient", "mit") else "room")
        folder = output / family
        mask_ids = {zone: save(folder / f"mask-{zone}.png", mask.astype(np.uint8) * 255)
                    for zone, mask in masks.items()}
        ratings_by_arm, expected_ids = {}, {}
        for state, params in TEST_GRADES.items():
            expected = finish_spatial(original, apply_grade(original, params), STRENGTH)
            expected_ids[state] = save(folder / f"expected-{state}.png", expected)
            for arm, rendered in images.items():
                for lamp in LIGHTS:
                    role = f"{lamp}-{state}"
                    frame = rendered[role]
                    metrics = {"absolute": ratings(frame, original, expected, masks)}
                    if state != "off":
                        metrics["response"] = ratings(frame, original, expected, masks, rendered[f"{lamp}-off"])
                    ratings_by_arm.setdefault(arm, {})[role] = {"passed": all(passed_image(v) for v in metrics.values()),
                                                                "metrics": metrics}
        for lamp in LIGHTS:
            for state in TEST_GRADES:
                role = f"{lamp}-{state}"
                truth = checked_rgb(folder / f"expected-{state}.png", expected_ids[state])
                boards[f"{family} / {role}"] = {"reference": fields[role], "13": images["13"][role],
                                               "single": images["one_capture"][role], "cross": images["real_switch"][role],
                                               "expected": truth}
        rows[family] = {"target": case.target.sha256, "masks": mask_ids, "expected": expected_ids,
                        "predictions": predictions, "scores": ratings_by_arm}
    return rows, panel(output / "compare.png", dict(sorted(boards.items())))


def authors(base, fits, output):
    source = base / "pixls-creator-gold200-prepared-a"
    old = checked_json(base / "pixls-creator-gold200-run-a" / "results.json", GOLD_SHA)
    bounds = checked_json(REGIONS, old["region_sha256"])
    photos = old["source"]["photos"]
    result, boards = {}, {}
    folder = output / "author"
    folder.mkdir()
    for name, donor in (("home", "statue"), ("statue", "home")):
        original = checked_rgb(source / "a" / f"{name}-off.png", photos[name]["pngs"]["a"]["off"])
        original_ref = checked_rgb(source / "a" / f"{donor}-off.png", photos[donor]["pngs"]["a"]["off"])
        reference = checked_rgb(source / "a" / f"{donor}-on.png", photos[donor]["pngs"]["a"]["on"])
        modes = {}
        for arm in ARMS:
            values = {state: np.mean([evaluate_params(fits[group][arm], picture) for group in sorted(fits)], axis=0).tolist()
                      for state, picture in (("off", original_ref), ("on", reference))}
            frames = {state: finish_spatial(original, apply_grade(original, value), STRENGTH)
                      for state, value in values.items()}
            pngs = {state: save(folder / f"{name}-{arm}-{state}.png", frame) for state, frame in frames.items()}
            modes[arm] = (values, frames, pngs)
        target = checked_rgb(source / "a" / f"{name}-on.png", photos[name]["pngs"]["a"]["on"])
        expected = finish_spatial(original, target, STRENGTH)
        masks = areas_for(original, bounds[name])
        save(folder / f"{name}-expected.png", expected)
        result[name] = {}
        for arm, (values, frames, pngs) in modes.items():
            scores = {"off": ratings(frames["off"], original, original, masks),
                      "on": ratings(frames["on"], original, expected, masks),
                      "response": ratings(frames["on"], original, expected, masks, frames["off"])}
            result[name][arm] = {"scores": scores, "passed": all(passed_image(v) for v in scores.values()),
                                 "parameters": values, "pngs": pngs}
        boards[name] = {"original": original, "reference": reference, "single": modes["one_capture"][1]["on"],
                        "cross": modes["real_switch"][1]["on"], "expected": expected}
    return result, panel(folder / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    photos, input_ids, targets = sources(base)
    fits, training = learn(photos, out, reverse)
    cases, refs = assemble(photos, targets, out, reverse)
    receipts = imported_exports(out, cases)
    json_to(out / "exports.json", receipts)
    measures, controlled_board = compare(cases, refs, fits, receipts, out)
    editor, author_board = authors(base, fits, out)
    json_to(out / "results.json", {"protocol": digest(PROTOCOL), "sources": input_ids, "training": training,
                                   "controlled": measures, "authors": editor, "contrast_board": controlled_board,
                                   "author_board": author_board})
    for family, case in sorted(measures.items()):
        print(family, {arm: sum(r["passed"] for r in score.values()) for arm, score in case["scores"].items()},
              flush=True)
    elapsed = monotonic() - start
    print(f"wall seconds: {elapsed:.2f}", flush=True)
    if elapsed > 480:
        raise TimeoutError("Exceeded the recorded eight-minute budget")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.output, args.reverse)
