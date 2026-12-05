"""Measure reference person/background chroma interaction through the 13 workbench."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_reference_class_ablation import (
    CHANNELS, CHECKPOINT, LUMA, MODEL_MANIFEST, actual_png, build_segmenter, captures,
    checked_json, checked_rgb, digest, evaluate, json_to, mask_at, panel, read_manifest,
    research13, save, score, serving, suite_checks, upload,
)

STATES = ("11", "10", "01", "00")
ARMS = ("13", "subtract_standalone", "subtract_total")
SECONDS = 360
MIN_SUPPORT = .015


def target_weight(rgb, segment, person, wall):
    labels, confidence = segment(rgb)
    _, person_weight = mask_at(labels, confidence, person, rgb.shape[:2])
    _, wall_weight = mask_at(labels, confidence, wall, rgb.shape[:2])
    neutral_wall = np.ptp(rgb, axis=2) <= 32
    return np.maximum(person_weight, wall_weight * neutral_wall)


def variants(rgb, subject):
    gray = np.rint(rgb @ LUMA).astype(np.uint8)
    gray = np.repeat(gray[..., None], 3, axis=2)
    return {
        "10": np.where(subject[..., None], rgb, gray),
        "01": np.where(subject[..., None], gray, rgb),
        "00": gray,
    }


def chroma(delta):
    return delta - (delta @ LUMA)[..., None]


def subtract(full, delta, weight):
    # Shorten the correction as a vector when it would leave RGB gamut.
    step = -chroma(delta) * weight[..., None]
    room = np.where(step >= 0, 255 - full, full)
    limits = np.divide(room, np.abs(step), out=np.full_like(step, np.inf), where=step != 0)
    scale = np.minimum(1, limits.min(axis=2, keepdims=True))
    candidate = np.rint(full + step * scale).clip(0, 255).astype(np.uint8)
    np.testing.assert_array_equal(candidate[weight == 0], full[weight == 0])
    luma_error = float(np.abs((candidate.astype(float) - full) @ LUMA).max())
    if luma_error > .500001:
        raise ValueError("Correction exceeded the 8-bit luma quantization allowance")
    return candidate


def combine(states, weight):
    full, person, background, gray = (states[key].astype(float) for key in STATES)
    standalone = background - gray
    total = full - person
    interaction = total - standalone
    selected = weight > 0
    measurements = {
        name: float(np.abs(chroma(delta)[selected]).mean())
        for name, delta in (("standalone", standalone), ("total", total), ("interaction", interaction))
    }
    return {
        "subtract_standalone": subtract(full, standalone, weight),
        "subtract_total": subtract(full, total, weight),
    }, measurements


def generate(server, output, cases, segment, person, wall, reverse, started):
    records = {}
    for tag, (target, references, prior) in sorted(cases.items(), reverse=reverse):
        if monotonic() - started > SECONDS:
            break
        folder = output / tag
        folder.mkdir(parents=True)
        original = checked_rgb(target.path, target.sha256)
        target_id = upload(server, original)
        same, same_hash = actual_png(server, target_id, target_id, folder / "same.png")
        np.testing.assert_array_equal(same, original)
        weight = target_weight(original, segment, person, wall)
        weight_path = folder / "target-weight.npy"
        np.save(weight_path, weight, allow_pickle=False)
        records[tag] = dict(target=target.sha256, same=same_hash, weight=digest(weight_path), states={})
        for role, reference in sorted(references.items(), reverse=reverse):
            if monotonic() - started > SECONDS:
                break
            case = folder / role
            case.mkdir()
            ref = checked_rgb(reference.path, reference.sha256)
            full, full_hash = actual_png(server, target_id, upload(server, ref), case / "13.png")
            np.testing.assert_array_equal(full, checked_rgb(prior[role].path, prior[role].sha256))
            labels, confidence = segment(ref)
            subject, _ = mask_at(labels, confidence, person, ref.shape[:2])
            support = float(subject.mean())
            states = {"11": full}
            source_hashes = {"11": reference.sha256}
            response_hashes = {"11": full_hash}
            outputs = {"subtract_standalone": full, "subtract_total": full}
            coverage = float(np.mean(weight > 0))
            eligible = coverage > 0 and MIN_SUPPORT <= support <= 1 - MIN_SUPPORT
            if eligible:
                for key, changed in variants(ref, subject).items():
                    source_hashes[key] = save(case / f"reference-{key}.png", changed)
                    states[key], response_hashes[key] = actual_png(
                        server, target_id, upload(server, changed), case / f"output-{key}.png",
                    )
                outputs, measures = combine(states, weight)
            else:
                measures = None
            result_hashes = {"13": full_hash}
            result_hashes.update({arm: save(case / f"{arm}.png", rgb) for arm, rgb in outputs.items()})
            records[tag]["states"][role] = dict(
                source=source_hashes, exports=response_hashes, candidate=result_hashes,
                reference_person=support, target_covered=coverage, eligible=eligible, chroma=measures,
            )
            json_to(output / "receipt.json", records)
        print(tag, sum(row["eligible"] for row in records[tag]["states"].values()), flush=True)
    return records


def protective_errors(suite, values):
    if suite == "public":
        return values["protected_mae"]
    errors = {}
    for zone, row in values.items():
        if suite == "neg":
            errors.update({f"{zone}/{key}": value["mae"] for key, value in row["absolute"].items()})
        elif suite == "wall":
            errors.update({f"{zone}/{key}": value for key, value in row["errors"].items()})
        else:
            errors.update({f"{zone}/{role}/off": value["off_matches_original_mae"]
                           for role, value in row["response"].items()})
            errors.update({f"{zone}/{role}/lamp": value for role, value in row["lamp_spill"].items()})
    return errors


def measure(base, output, cases, records, archives, manifest):
    scores = {}
    for tag, (target, references, _) in sorted(cases.items()):
        original = checked_rgb(target.path, target.sha256)
        roles = records.get(tag, {}).get("states", {})
        if roles.keys() != references.keys():
            scores[tag] = {"missing_states": sorted(references.keys() - roles.keys())}
            continue
        folder = output / tag
        images = {
            arm: {role: checked_rgb(folder / role / f"{arm}.png", row["candidate"][arm])
                  for role, row in sorted(roles.items())}
            for arm in ARMS
        }
        weight_path = folder / "target-weight.npy"
        if digest(weight_path) != records[tag]["weight"]:
            raise ValueError("Changed target weight artifact")
        weight = np.load(weight_path, allow_pickle=False)
        for role, row in roles.items():
            if row["eligible"]:
                parts = {key: checked_rgb(folder / role / f"output-{key}.png", row["exports"][key])
                         for key in STATES[1:]}
                parts["11"] = images["13"][role]
                replay, measurements = combine(parts, weight)
                if measurements != row["chroma"]:
                    raise ValueError("Could not reconstruct the measured chroma changes")
                for arm, candidate in replay.items():
                    np.testing.assert_array_equal(candidate, images[arm][role])
            else:
                for arm in ARMS[1:]:
                    np.testing.assert_array_equal(images[arm][role], images["13"][role])
        suite, key = tag.split("/")
        if suite == "public":
            stats = {arm: score(key, original, roles["match"]) for arm, roles in images.items()}
            gates = {arm: {name: values[name] for name in ("effect", "preservation")}
                     for arm, values in stats.items()}
            expected = {}
        else:
            stats, wanted = evaluate(tag, base, original, images, manifest, archives)
            gates = {arm: {**suite_checks(suite, rows),
                           **{f"{zone}/joint": value["passed"] for zone, value in rows.items()}}
                     for arm, rows in stats.items()}
            expected = {"expected": wanted}
        before = protective_errors(suite, stats["13"])
        regressions = {}
        lost = {}
        for arm in ARMS[1:]:
            after = protective_errors(suite, stats[arm])
            regressions[arm] = {key: after[key] - old for key, old in before.items()
                                if after[key] - old > 1}
            lost[arm] = sorted(key for key, ok in gates["13"].items() if ok and not gates[arm][key])
        figures = {"input": {"original": original, **expected}, **images}
        scores[tag] = dict(scores=stats, passed={arm: all(row.values()) for arm, row in gates.items()},
                           lost=lost, protection_regressions=regressions,
                           comparison=panel(folder / "comparison.png", figures))
    return scores


def run(base, output, reverse):
    started = monotonic()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", sha))
                for name, (folder, sha) in CHANNELS.items()}
    manifest = read_manifest()
    cases = captures(base, archives, manifest)
    output.mkdir()
    torch.set_num_threads(4)
    segment, labels = build_segmenter()
    person = next(key for key, label in labels.items() if label == "person")
    wall = next(key for key, label in labels.items() if label == "wall")
    with serving(research13(output / "session")) as server:
        records = generate(server, output, cases, segment, person, wall, reverse, started)
    scores = measure(base, output, cases, records, archives, manifest)
    json_to(output / "results.json", dict(
        checkpoint=CHECKPOINT, segmenter=MODEL_MANIFEST, source=digest(Path(__file__)),
        protocol=digest(Path(__file__).with_name("reference-person-background-interaction-protocol.md")),
        receipt=digest(output / "receipt.json"), cases=scores,
    ))
    print(f"Completed in {monotonic() - started:.2f} s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
