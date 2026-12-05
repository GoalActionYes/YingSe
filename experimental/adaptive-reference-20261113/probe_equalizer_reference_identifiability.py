"""Check whether two different real edit states can present the same reference pixels."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, __version__ as PILLOW, features
import torch

from prepare_equalizer_matched_lighting import HOLDOUT, LIGHTS, TRAIN
from probe_darktable_author_color_equalizer import REGION_FILE
from probe_equalizer_crossed_capture import COHORT
from probe_equalizer_embedded_delta import HOME_ARCHIVE, HOME_RECEIPT, SOURCES
from probe_equalizer_repeat_response import SYNCLIGHT_ROOT, SYNCLIGHT_SHA
from probe_equalizer_single_reference_recognition import CLASSES, ROLES, sample
from probe_gros_local_editor_channel import serving
from probe_rawmakase_warm_portraits import areas_for
from probe_reference_palette_ambiguity import resized
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, Case, Picture, STRENGTH, export_cases, read_export, research13
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("equalizer-reference-identifiability-protocol.md")
QUALITIES = (85, 70)
STATE_PAIRS = tuple(combinations(CLASSES, 2))


def record_json(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_archive(base):
    kinds = {family: (base / folder, checked_json(base / folder / "native-results.json", sha))
             for family, (folder, sha) in SOURCES.items()}
    synclight = base / SYNCLIGHT_ROOT
    manifest = checked_json(synclight / "manifest.json", SYNCLIGHT_SHA)
    author = base / HOME_ARCHIVE
    accepted = checked_json(author / "results.json", HOME_RECEIPT)
    states, groups = {}, {}
    for name in COHORT:
        states[name] = {label: sample(kinds, name, label) for label in CLASSES}
        groups[name] = name.split("-", 1)[0]
    for name in (*TRAIN, *HOLDOUT):
        for light in LIGHTS:
            key = f"{name}-{light}"
            labels = {label: f"{key}-{label}" for label in CLASSES}
            states[key] = {
                label: checked_rgb(synclight / f"{role}.png", manifest["outputs"][role]["sha256"])
                for label, role in labels.items()
            }
            groups[key] = name
    for name, labels in ROLES.items():
        states[name] = {label: checked_rgb(author / "native" / f"{role}.png", accepted["native"][role]["sha256"])
                        for label, role in labels.items()}
        groups[name] = name
    return states, groups


def jpeg(frame, quality):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, format="JPEG", quality=quality, subsampling=2)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return np.asarray(decoded.convert("RGB"))


def archive_references(states, order):
    decoded, measurements = {}, {}
    for name in order:
        images = states[name]
        for size, scale in (("native", lambda frame: frame), ("512", resized)):
            variants = {label: scale(frame) for label, frame in images.items()}
            modes = {"rgb": variants}
            modes.update({f"jpeg{q}": {label: jpeg(frame, q) for label, frame in variants.items()}
                          for q in QUALITIES})
            for mode, frames in modes.items():
                identifier = f"{name}-{size}-{mode}"
                if identifier in decoded:
                    raise ValueError("Duplicated reference treatment")
                decoded[identifier] = frames
                rows = {}
                for first, second in STATE_PAIRS:
                    delta = np.abs(np.subtract(frames[first], frames[second], dtype=np.int16))
                    rows[f"{first}-{second}"] = {
                        "max": int(delta.max()), "mae": float(delta.mean()),
                        "changed_pixels": int(np.count_nonzero(delta.any(axis=2))),
                        "exact": bool(delta.max() == 0),
                        "bounded": mode == "rgb" and bool(delta.max() <= 4),
                    }
                measurements[identifier] = {
                    "name": name, "size": size, "mode": mode, "pairs": rows,
                    "decoded": {label: sha256(frame.tobytes()).hexdigest() for label, frame in frames.items()},
                }
    return decoded, measurements


def distances(original, reference, expected, named):
    diff = np.abs(np.subtract(reference, expected, dtype=np.int16)).mean(axis=2)
    masks = areas_for(original, named)
    masks["style"] = diff >= 3
    return {area: {"pixels": int(mask.sum()), "mae": float(diff[mask].mean()) if mask.sum() >= 64 else None}
            for area, mask in masks.items()}


def goals_by_target(states, order):
    chosen = json.loads(REGION_FILE.read_bytes())["home"]
    goals, metrics = {}, {}
    for name in order:
        original = states[name]["off"]
        goals[name] = {key: finish_spatial(original, array, STRENGTH) for key, array in states[name].items()}
        metrics[name] = {
            f"{first}-{second}": distances(original, goals[name][first], goals[name][second],
                                           chosen if name == "home" else {})
            for first, second in STATE_PAIRS
        }
    return goals, metrics


def candidate_pairs(references, targets, groups):
    winners, counts, nearest = {}, {}, None
    for identifier, reference in sorted(references.items()):
        for edits, finding in reference["pairs"].items():
            kinds = ["exact-" + reference["mode"]] if finding["exact"] else []
            if finding["bounded"] and not finding["exact"]:
                kinds.append("bounded")
            for target, distances_for_target in sorted(targets.items()):
                if groups[reference["name"]] == groups[target]:
                    continue
                areas = distances_for_target[edits]
                measurable = {key: m["mae"] for key, m in areas.items() if m["mae"] is not None}
                style_gap = measurable.get("style", 0.)
                protected_gap = max((value for key, value in measurable.items() if key != "style"), default=0.)
                selection = (identifier, target, edits)
                close_rank = (finding["mae"], -max(style_gap, protected_gap), selection)
                if reference["size"] == "512" and reference["mode"] == "jpeg85":
                    nearest = min(nearest, (close_rank, selection)) if nearest else (close_rank, selection)
                for kind in kinds:
                    record = counts.setdefault(kind, {"comparisons": 0, "conflicts": 0, "protected_conflicts": 0})
                    record["comparisons"] += 1
                    if max(style_gap, protected_gap) <= 6:
                        continue
                    record["conflicts"] += 1
                    record["protected_conflicts"] += protected_gap > 6
                    rank = (-int(protected_gap > 6), -protected_gap if protected_gap > 6 else -style_gap, selection)
                    winners[kind] = min(winners[kind], (rank, selection)) if kind in winners else (rank, selection)
    selected = {kind: information[1] for kind, information in winners.items()}
    if not selected and nearest:
        selected["nearest-control"] = nearest[1]
    return selected, counts


def show_cases(out, selected, decoded, goals, target_metrics, states):
    cases, labels, picture_sets = {}, {}, {}
    for kind, (identifier, target, edits) in sorted(selected.items()):
        first, second = edits.split("-")
        photos = decoded[identifier]
        frames = {"reference-a": photos[first], "reference-b": photos[second]}
        if kind.startswith("exact-"):
            np.testing.assert_array_equal(*frames.values())
            frames = {"common-reference": photos[first]}
        elif kind == "bounded":
            midpoint = ((photos[first].astype(np.int16) + photos[second] + 1) // 2).astype(np.uint8)
            for image in frames.values():
                if np.abs(np.subtract(midpoint, image, dtype=np.int16)).max() > 2:
                    raise ValueError("Common midpoint exceeded the fixed RGB8 radius")
            frames = {"common-reference": midpoint}
        target_image = states[target]["off"]
        target_path = out / f"{kind}-target.png"
        refs = {}
        for key, image in frames.items():
            path = out / f"{kind}-{key}.png"
            refs[key] = Picture(path, save(path, image))
        cases[kind] = Case(Picture(target_path, save(target_path, target_image)), refs, {})
        labels[kind] = (first, second)
        picture_sets[kind] = {**frames, "target": target_image}
    if not cases:
        return {}, None
    root = out / "13"
    with serving(research13(root / "session")) as server:
        receipt = export_cases(server, root, cases)
    boards, scores = {}, {}
    for kind, (identifier, target, edits) in sorted(selected.items()):
        first, second = labels[kind]
        original = states[target]["off"]
        target_sha = cases[kind].target.sha256
        np.testing.assert_array_equal(read_export(root / f"identity-{target_sha}.png",
                                                  receipt["identities"][target_sha], original.shape), original)
        expected_a, expected_b = goals[target][first], goals[target][second]
        pictures = picture_sets[kind]
        pictures.update({"expected-a": expected_a, "expected-b": expected_b})
        hashes = {role: save(out / f"{kind}-{role}.png", frame)
                  for role, frame in (("expected-a", expected_a), ("expected-b", expected_b))}
        mask_diff = np.abs(np.subtract(expected_a, expected_b, dtype=np.int16)).mean(axis=2)
        measurements = {}
        for ref_role, outcome in receipt["outputs"][kind].items():
            frame = read_export(root / "cases" / kind / f"{ref_role}.png", outcome["output"], original.shape)
            pictures[f"13 / {ref_role}"] = frame
            measurements[ref_role] = {
                label: {"whole": float(np.abs(np.subtract(frame, answer, dtype=np.int16)).mean()),
                        "style": float(np.abs(np.subtract(frame, answer, dtype=np.int16))[mask_diff >= 3].mean())
                                 if (mask_diff >= 3).sum() >= 64 else None}
                for label, answer in ((first, expected_a), (second, expected_b))
            }
        scores[kind] = {"reference": identifier, "target": target, "edits": edits, "expectations": hashes,
                        "target_gaps": target_metrics[target][edits], "actual_errors": measurements,
                        "outputs": receipt["outputs"][kind], "target_shape": list(original.shape)}
        boards[kind] = pictures
    return scores, panel(out / "compare.png", dict(sorted(boards.items())))


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    states, groups = load_archive(base)
    order = sorted(states, reverse=reverse)
    decoded, references = archive_references(states, order)
    screen = out / "reference-screen.json"
    record_json(screen, references)
    # Read the locked screen before scoring the two target expectations.
    goals, target_metrics = goals_by_target(states, order)
    selected, counts = candidate_pairs(json.loads(screen.read_bytes()), target_metrics, groups)
    print("Qualified target comparisons:", counts, "selected:", selected, flush=True)
    scores, board = show_cases(out, selected, decoded, goals, target_metrics, states)
    report = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "screen_sha256": digest(screen),
              "pillow": PILLOW, "jpeg": features.version_codec("jpg"), "examples": len(states),
              "content_groups": groups, "target_metrics": target_metrics, "counts": counts, "scores": scores,
              "board": board, "checkpoint": CHECKPOINT, "strength": STRENGTH}
    record_json(out / "results.json", report)
    duration = monotonic() - start
    print(f"Probe took {duration:.2f}s", flush=True)
    if duration > 240:
        raise TimeoutError("Screen exceeded fixed machine budget")


if __name__ == "__main__":
    torch.set_num_threads(4)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
