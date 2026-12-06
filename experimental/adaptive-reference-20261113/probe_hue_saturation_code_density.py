"""Screen reference-only RGB8 code density for a fixed orange edit family."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_canon_authored_cross_scene import reference_pairs
from probe_orange_saturation_relative import PHASES, REGIONS, REGION_PATH, prepare
from probe_paired_hue_saturation import ARCHIVE, ARCHIVE_SHA, apply, read_reference
from probe_rawmakase_warm_portraits import areas_for
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH, read_export
from spatial_render import finish_spatial


CODECS = ("png", "jpeg95")
MODELS = ("density", "support")
AMOUNTS = (-50, 50)
SMOOTHING = .125


def rgb_keys(rgb):
    red, green, blue = np.moveaxis(rgb.astype(np.int32), -1, 0)
    return red * 65536 + green * 256 + blue


def enumerated_counts(amount):
    result = np.zeros(256 ** 3, dtype=np.int32)
    levels = np.arange(256, dtype=np.uint8)
    for start in range(0, 256, 8):
        grid = np.empty((8, 256, 256, 3), dtype=np.uint8)
        grid[..., 0] = levels[start:start + 8, None, None]
        grid[..., 1] = levels[None, :, None]
        grid[..., 2] = levels[None, None, :]
        edited = apply(grid.reshape(-1, 256, 3), "orange", amount)
        words, count = np.unique(rgb_keys(edited), return_counts=True)
        result[words] += count
    if int(result.sum()) != 256 ** 3:
        raise RuntimeError("RGB enumeration did not cover the complete cube")
    return result


def coarse_totals(counts):
    return counts.reshape(64, 4, 64, 4, 64, 4).sum(axis=(1, 3, 5)).ravel()


def observation(reference):
    pixels = np.unique(rgb_keys(reference))
    red, green, blue = pixels >> 16, (pixels >> 8) & 255, pixels & 255
    chroma = red - blue
    # In the red-to-yellow sector hue is 60 * (green - blue) / (red - blue).
    use = (chroma >= 24) & (6 * (green - blue) >= chroma) & (6 * (green - blue) <= 5 * chroma)
    used = pixels[use]
    coarse = (red[use] // 4 * 64 + green[use] // 4) * 64 + blue[use] // 4
    return used, coarse


def classify(reference, tables, totals):
    keys, coarse = observation(reference)
    outcomes = {}
    for model in MODELS:
        scores = {}
        for amount in AMOUNTS:
            numerator = tables[model][amount][keys].astype(np.float64)
            denominator = totals[model][amount][coarse]
            likelihood = 64 * (numerator + SMOOTHING) / (denominator + 64 * SMOOTHING)
            scores[amount] = float(np.log(likelihood).mean()) if len(keys) else None
        selected = 0
        if len(keys) >= 256:
            winner = max(AMOUNTS, key=scores.__getitem__)
            if scores[winner] >= .10 and scores[winner] - scores[-winner] >= .10:
                selected = winner
        outcomes[model] = {"amount": selected, "log_likelihood": scores, "unique_colors": len(keys)}
    return outcomes


def encode(reference, codec):
    if codec == "png":
        return reference
    buffer = BytesIO()
    Image.fromarray(reference).save(buffer, format="JPEG", quality=95, subsampling=0)
    buffer.seek(0)
    with Image.open(buffer) as image:
        return np.array(image.convert("RGB"))


def classify_inputs(base, archive, names, tables):
    totals = {model: {a: coarse_totals(table) for a, table in maps.items()} for model, maps in tables.items()}
    choices = {
        codec: {name: {phase: classify(encode(read_reference(archive, name, phase), codec), tables, totals)
                       for phase in PHASES} for name in names}
        for codec in CODECS
    }
    controls = {
        name: {codec: classify(encode(pair["authored"], codec), tables, totals) for codec in CODECS}
        for name, pair in reference_pairs(base)
    }
    return choices, controls


def replay(out, archive, choices, names):
    renders = {}
    for target in names:
        original = read_reference(archive, target, "off")
        cached = {0: original}
        for codec, photos in choices.items():
            for donor in names:
                if target == donor:
                    continue
                for phase, methods in photos[donor].items():
                    for model, decision in methods.items():
                        amount = decision["amount"]
                        if amount not in cached:
                            edited = apply(original, "orange", amount)
                            cached[amount] = finish_spatial(original, edited, STRENGTH)
                        key = f"{codec}-{target}-from-{donor}-{phase}-{model}"
                        renders[key] = save(out / f"{key}.png", cached[amount])
    return renders


def evaluate(out, archive, renders, true_frames, exports):
    bounds = checked_json(REGION_PATH, REGIONS)
    cases, boards = {}, {}
    for target, phases in sorted(true_frames.items()):
        original = phases["off"]
        areas = areas_for(original, bounds[target])
        expected = {phase: finish_spatial(original, img, STRENGTH) for phase, img in phases.items()}
        for donor in sorted(set(true_frames) - {target}):
            label = f"{target}-from-{donor}"
            for codec in CODECS:
                group = cases.setdefault(codec, {})
                group[label] = {}
                stored = {}
                for model in MODELS:
                    outputs = {}
                    for phase in PHASES:
                        key = f"{codec}-{label}-{phase}-{model}"
                        outputs[phase] = checked_rgb(out / f"{key}.png", renders[key])
                    measures, response = {}, {}
                    for phase, output in outputs.items():
                        truth = expected[phase]
                        measures[phase] = {area: measure(output, original, truth, mask)
                                           for area, mask in areas.items()}
                        if phase != "off":
                            response[phase] = measure(output, original, truth, areas["skin"], outputs["off"])
                            stored.setdefault(phase, {})[model] = output
                    group[label][model] = {
                        "joint": all(passed_image(regions) for regions in measures.values()),
                        "active_skin": all((row.get("expected_change") or 0.) >= 1 for row in response.values()),
                        "skin_joint": all(passed_image({"skin": value}) for value in response.values()) and all(
                            passed_image({"skin": value["skin"]}) for value in measures.values()),
                        "absolute": measures, "skin_response": response,
                    }
                if target != "brick":
                    for phase, outputs in stored.items():
                        ref = f"{donor}-{phase}"
                        record = exports["13"]["outputs"][target][ref]["output"]
                        thirteen = read_export(archive / "13/cases" / target / f"{ref}.png", record, original.shape)
                        boards[f"{codec} {label}-{phase}"] = {
                            "13 PNG": thirteen, **outputs, "desired": expected[phase],
                        }
    board_hashes = {
        codec: panel(out / f"compare-{codec}.png", {k: v for k, v in boards.items() if k.startswith(codec)})
        for codec in CODECS
    }
    return cases, board_hashes


def run(base, out, reverse):
    started = monotonic()
    archive = base / ARCHIVE
    previous = checked_json(archive / "evidence.json", ARCHIVE_SHA)
    names = sorted(previous["cases"], reverse=reverse)
    out.mkdir()
    density = {amount: enumerated_counts(amount) for amount in sorted(AMOUNTS, reverse=reverse)}
    support = {amount: table > 0 for amount, table in density.items()}
    print(f"RGB enumeration completed in {monotonic() - started:.2f} seconds", flush=True)
    selected, authored = classify_inputs(base, archive, names, {"density": density, "support": support})
    renders = replay(out, archive, selected, names)
    image_counts = {amount: {"reachable": int(table.sum()), "max_preimages": int(density[amount].max())}
                    for amount, table in support.items()}
    json_to(out / "predictions.json", {"references": selected, "authored": authored, "renders": renders,
                                      "rgb8": image_counts})
    _, truth = prepare(base, archive, reverse, reuse=True)
    exports = json.loads((archive / "exports.json").read_bytes())
    results, boards = evaluate(out, archive, renders, truth, exports)
    json_to(out / "evidence.json", {"cases": results, "board_sha256": boards, "regions_sha256": REGIONS,
                                   "source_evidence_sha256": ARCHIVE_SHA})
    for codec, pairs in results.items():
        for method in MODELS:
            rows = [case[method] for case in pairs.values()]
            print(codec, method, "full", sum(row["joint"] for row in rows),
                  "visible skin both ways", sum(row["active_skin"] and row["skin_joint"] for row in rows), flush=True)
    print(f"Completed in {monotonic() - started:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
