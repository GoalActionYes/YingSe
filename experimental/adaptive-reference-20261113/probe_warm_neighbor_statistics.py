"""Test neighboring RGB co-occurrence as a cue for one known reference edit."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_warm_codec_training import (
    ENCODINGS, FAMILIES, LOOK, ROLES, apply_table, areas, checked_rgb, digest,
    finish_spatial, measure, panel, read_export, read_tables, render, save,
    scalar_checks, write_json,
)

PROTOCOL = Path(__file__).with_name("warm-neighbor-statistics-protocol.md")
INPUT_SHA = "d77f64acc54aaca27852ea61fdf1d61a1c388dba049dcbc364ea39042eebc6e5"
EXPORT_SHA = "7c1425cebee66721ccf57b53891df7a2fb750ec26dcfb3a406207284c040eed8"
METHODS = ("marginal", "neighbor")
BASELINES = ("1.3", "13", "half")
STATES = ("off", "on")
BINS = 32


def descriptors(rgb):
    quantized = (rgb >> 3).astype(np.uint16)
    pairs = (
        (quantized[:, :-1], quantized[:, 1:]),
        (quantized[:-1], quantized[1:]),
        (quantized[:-1, :-1], quantized[1:, 1:]),
        (quantized[:-1, 1:], quantized[1:, :-1]),
    )
    values = {method: [] for method in METHODS}
    for first, second in pairs:
        for channel in range(3):
            indices = first[..., channel] * BINS + second[..., channel]
            counts = np.bincount(indices.ravel(), minlength=BINS * BINS).reshape(BINS, BINS)
            joint = (counts + counts.T) / (2 * counts.sum())
            marginal = joint.sum(axis=1)
            values["marginal"].append(np.sqrt(np.outer(marginal, marginal)))
            values["neighbor"].append(np.sqrt(joint))
    return {name: np.stack(data).ravel() for name, data in values.items()}


def fit(features, families, held, method):
    pooled = {state: [] for state in STATES}
    for family in FAMILIES:
        if family == held:
            continue
        cases = [name for name in sorted(features) if families[name] == family and name.endswith("/png")]
        for state in STATES:
            examples = [features[case][role][method] for case in cases for role in ROLES if role.endswith(state)]
            pooled[state].append(np.mean(examples, axis=0))
    return {state: np.mean(pooled[state], axis=0) for state in STATES}


def run(base, out, reverse):
    start = monotonic()
    frozen = base / "warm-codec-training-input"
    input_receipt, export_receipt = frozen / "inputs.json", frozen / "exports.json"
    if (digest(input_receipt), digest(export_receipt)) != (INPUT_SHA, EXPORT_SHA):
        raise ValueError("Source or baseline identity changed")
    manifest = json.loads(input_receipt.read_bytes())
    baselines = json.loads(export_receipt.read_bytes())
    original = checked_rgb(frozen / manifest["target_file"], manifest["target"])
    tables, ids, _ = read_tables(base / "openstill-look-intake-source")
    if ids[LOOK] != manifest["look"]:
        raise ValueError("Frozen look changed")
    preferred = apply_table(original, tables[LOOK])

    entries = {f"{group}/{ext}": (value["family"], value["states"][ext])
               for group, value in manifest["references"].items() for ext in ENCODINGS}
    families = {name: family for name, (family, _) in entries.items()}
    features = {
        case: {role: descriptors(checked_rgb(frozen / refs[role]["file"], refs[role]["sha256"])) for role in ROLES}
        for case, (_, refs) in sorted(entries.items(), reverse=reverse)
    }
    centers = {family: {method: fit(features, families, family, method) for method in METHODS}
               for family in (*FAMILIES, "uw")}
    decisions = {}
    for case, refs in features.items():
        decisions[case] = {method: {} for method in METHODS}
        for method, collection in decisions[case].items():
            for role, feature in refs.items():
                current = centers[families[case]][method]
                distances = {state: float(np.square(feature[method] - current[state]).sum()) for state in STATES}
                picked = min(STATES, key=distances.__getitem__)
                collection[role] = {"distance": distances, "picked": picked, "correct": role.endswith(picked)}
    out.mkdir()
    write_json(out / "decisions.json", decisions)

    same = render(original, original, preferred, "on", original)
    np.testing.assert_array_equal(same, original)
    hashes = {"same": save(out / "same.png", same), "outputs": {}}
    for case, (_, refs) in sorted(entries.items(), reverse=reverse):
        folder = out / case
        folder.mkdir(parents=True)
        photos = {role: checked_rgb(frozen / row["file"], row["sha256"]) for role, row in refs.items()}
        hashes["outputs"][case] = {
            method: {role: save(folder / f"{method}-{role}.png",
                                render(photo, original, preferred, decisions[case][method][role]["picked"], original))
                     for role, photo in photos.items()}
            for method in METHODS
        }
    write_json(out / "renders.json", hashes)

    masks = areas(original, "portrait")
    if min(int(mask.sum()) for mask in masks.values()) < 128:
        raise ValueError("Missing held target measurements")
    results = {}
    for case, (family, refs) in sorted(entries.items()):
        old = {}
        for name, baseline in baselines.items():
            prior = baseline["outputs"][case]
            if baseline["targets"][case] != manifest["target"] or any(
                prior[role]["reference"] != refs[role]["sha256"] for role in ROLES
            ):
                raise ValueError(f"Baseline identities differ in {case}/{name}")
            old[name] = {role: read_export(frozen / name / "cases" / case / f"{role}.png", prior[role]["output"],
                                           original.shape) for role in ROLES}
        old["half"] = {role: finish_spatial(original, image, .5) for role, image in old["13"].items()}
        actual = {method: {role: read_export(out / case / f"{method}-{role}.png", sha, original.shape)
                           for role, sha in records.items()}
                  for method, records in hashes["outputs"][case].items()}
        scores = {name: measure(original, preferred, sequence, masks) for name, sequence in {**old, **actual}.items()}
        previous = scalar_checks(scores["13"])
        losses = {method: sorted(key for key, ok in scalar_checks(scores[method]).items() if previous[key] and not ok)
                  for method in METHODS}
        tiles = {role: {"reference": checked_rgb(frozen / refs[role]["file"], refs[role]["sha256"]),
                        "13": old["13"][role], **{name: record[role] for name, record in actual.items()}} for role in ROLES}
        boards = panel(out / case / "compare.png", {"target": {"original": original, "warm": preferred}, **tiles})
        results[case] = {"family": family, "scores": scores, "lost": losses, "panel_sha256": boards}
        if monotonic() - start > 180:
            raise TimeoutError("Fixed experiment budget exceeded")

    by_family = {}
    for family in (*FAMILIES, "uw"):
        by_family[family] = {}
        for ext in ENCODINGS:
            members = [case for case, value in families.items() if value == family and case.endswith("/" + ext)]
            by_family[family][ext] = {
                method: {state: [sum(decisions[case][method][role]["correct"] for case in members
                                     for role in ROLES if role.endswith(state)), 2 * len(members)]
                         for state in STATES}
                for method in METHODS
            }
    totals = {
        ext: {method: sum(sum(hits for hits, _ in family[ext][method].values()) for family in by_family.values())
              for method in METHODS}
        for ext in ENCODINGS
    }
    complete = {arm: sum(row["scores"][arm]["exact_gate"] for row in results.values()) for arm in (*BASELINES, *METHODS)}
    lost_png = sorted(f"{case}/{role}" for case, row in decisions.items() if case.endswith("/png") for role in ROLES
                      if row["marginal"][role]["correct"] and not row["neighbor"][role]["correct"])
    no_loss = all(not row["lost"]["neighbor"] for row in results.values())
    enough = all(4 * hits >= 3 * count for family in by_family.values()
                 for hits, count in family["jpeg"]["neighbor"].values())
    advance = (no_loss and enough and not lost_png and complete["neighbor"] == len(results)
               and totals["jpeg"]["neighbor"] - totals["jpeg"]["marginal"] >= 4)
    write_json(out / "results.json", {"script": digest(Path(__file__)), "protocol": digest(PROTOCOL),
                                     "inputs": INPUT_SHA, "baseline": EXPORT_SHA, "by_family": by_family,
                                     "totals": totals, "complete": complete, "lost_png": lost_png,
                                     "advance": advance, "results": results})
    print(totals, complete, "advance", advance, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
