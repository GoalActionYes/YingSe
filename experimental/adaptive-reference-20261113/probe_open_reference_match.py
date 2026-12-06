"""Render the public reference-matching coefficients for fixed development inputs."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from probe_commons_authored_portrait_replay import measure, regions
from probe_jianying_course_paired import digest
from probe_jianying_portrait_strength import REFERENCES, SIZE, cheek_warmth, measure_responses, sample
from probe_target_mirror_chroma import panel
from segment import Segmenter


CHANNELS = "rgb"
LEVELS = range(0, 101, 10)
AUTHOR_DIRECTIONS = (("1831", "0804"), ("0804", "1831"))
AUTHOR_ZONES = ("whole", "face", "pale")
UPSTREAM = r"""
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [dependencies, output] = process.argv.slice(1);
const { computeMatchToReference, measureMeanStd } =
    await import(pathToFileURL(path.join(dependencies, 'match-to-reference.mjs')));
const clips = JSON.parse(fs.readFileSync(0, 'utf8'));
const { grades, skipped } = await computeMatchToReference(clips, { outDir: output });
const result = Object.fromEntries(grades.map(({ drxPath, ...grade }) => [grade.id, grade]));
for (const { id, reference } of clips) {
    if (result[id]) result[id].referenceSkinFraction = (await measureMeanStd(reference)).skinFrac;
}
process.stdout.write(JSON.stringify({ grades: result, skipped }));
"""


def read_pixels(path):
    with Image.open(path) as source:
        return np.asarray(source.convert("RGB"))


def render(pixels, grade, strength):
    gain = np.array([grade["gain"][channel] for channel in CHANNELS])
    offset = np.array([grade["offset"][channel] for channel in CHANNELS]) * 255
    full = np.clip(pixels * gain + offset, 0, 255)
    return np.rint((1 - strength) * pixels + strength * full).astype(np.uint8)


def save(path, pixels):
    Image.fromarray(pixels).save(path)
    return digest(path)


def run(base, dependencies, output, reverse):
    base = base.resolve()
    native = base / "jianying-native-cross-scene-20261207"
    latest = base / "jianying-course-cicp-20261207"
    author = base / "repid-replay-c"
    portrait = latest / "portrait"
    chart = latest / "chart"
    target = portrait / "cyan-0.png"
    cases = {
        **{f"portrait-{state}": (target, native / name) for state, name in REFERENCES.items()},
        "portrait-identity": (target, target),
        "chart-identity": (chart / "source-1s.png", chart / "source-1s.png"),
        "chart-warm": (chart / "source-1s.png", chart / "reference.png"),
    }
    for donor, subject in AUTHOR_DIRECTIONS:
        for state, suffix in (("off", "original"), ("on", "plus25")):
            cases[f"author-{subject}-{state}"] = (
                author / "inputs" / f"{subject}-original.png",
                author / "inputs" / f"{donor}-{suffix}.png",
            )
    input_hashes = {name: {"target": digest(pair[0]), "reference": digest(pair[1])}
                    for name, pair in cases.items()}
    clips = [{"id": name, "png": str(pair[0]), "reference": str(pair[1])} for name, pair in cases.items()]
    if reverse:
        clips.reverse()

    output.mkdir(parents=True, exist_ok=False)
    result = json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", UPSTREAM, str(dependencies.resolve()), str(output / "dry-run")],
        input=json.dumps(clips), text=True, encoding="utf-8", timeout=40,
    ))
    grades = result["grades"]
    hashes = {}
    for name, pair in cases.items():
        if name not in grades:
            continue
        pixels = read_pixels(pair[0])
        strengths = LEVELS if name in ("portrait-cyan", "portrait-warm") else (80,) if name.startswith("author-") else (100,)
        for level in strengths:
            path = output / f"{name}-{level}.png"
            hashes[path.name] = save(path, render(pixels, grades[name], level / 100))
    report = {"inputs_sha256": input_hashes, "outputs_sha256": hashes, **result}
    if result["skipped"]:
        report["passes"] = False
    else:
        score(report, portrait, chart, author, target, output)
    (output / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print("Skipped:", result["skipped"], "Passes:", report["passes"])


def score(report, portrait, chart, author, target, output):
    native = json.loads((portrait / "results.json").read_text(encoding="utf-8"))
    original = sample(target.read_bytes(), SIZE)
    responses = {
        level: measure_responses(original, *(sample((output / f"portrait-{state}-{level}.png").read_bytes(), SIZE)
                                             for state in REFERENCES))
        for level in LEVELS
    }
    native_response = native["native_responses"]
    expected_warmth = cheek_warmth(native_response)
    nearest = min(responses, key=lambda level: (abs(cheek_warmth(responses[level]) - expected_warmth), level))
    matched = [level for level, result in responses.items() if abs(cheek_warmth(result) - expected_warmth) <= 2]
    acceptable = [
        level for level in matched if all(
            abs(region["red_minus_blue"]) <= abs(native_response["cyan_vs_bypass"][key]["red_minus_blue"]) + 2
            for key, region in responses[level]["cyan_vs_bypass"].items()
        )
    ]
    report["portrait"] = {
        "responses": responses, "native": native_response, "course_100": native["course_measurements"]["100"],
        "closest_level": nearest, "warmth_matched_levels": matched, "passes": bool(acceptable),
    }
    report["identity"] = {
        "portrait": bool(np.array_equal(read_pixels(target), read_pixels(output / "portrait-identity-100.png"))),
        "chart": bool(np.array_equal(read_pixels(chart / "source-1s.png"), read_pixels(output / "chart-identity-100.png"))),
    }
    chart_truth = read_pixels(chart / "reference.png").astype(np.float64)
    report["chart_mae"] = {
        name: float(np.abs(read_pixels(path) - chart_truth).mean())
        for name, path in (("course", chart / "yingse-100-1s.png"), ("jianying", chart / "jianying-100-1s.png"),
                           ("open", output / "chart-warm-100.png"))
    }
    report["author"] = {}
    boards = {
        f"Gros {state}": {"original": read_pixels(target), "course 100": read_pixels(portrait / f"{state}-100.png"),
                          f"open {nearest}": read_pixels(output / f"portrait-{state}-{nearest}.png"),
                          "open 100": read_pixels(output / f"portrait-{state}-100.png")}
        for state in REFERENCES
    }
    segmenter = Segmenter()
    try:
        for _, subject in AUTHOR_DIRECTIONS:
            original = read_pixels(author / subject / "original.png")
            truth = read_pixels(author / subject / "desired.png")
            candidate = read_pixels(output / f"author-{subject}-on-80.png")
            candidate_off = read_pixels(output / f"author-{subject}-off-80.png")
            course = read_pixels(author / subject / "13-on.png")
            masks = regions(segmenter, original)
            scores = {zone: measure(candidate, original, truth, masks[zone]) for zone in AUTHOR_ZONES}
            report["author"][subject] = {
                "open": scores,
                "open_switch": {zone: measure(candidate, original, truth, masks[zone], before=candidate_off)
                                for zone in AUTHOR_ZONES},
                "course": {zone: measure(course, original, truth, masks[zone]) for zone in AUTHOR_ZONES},
                "passes": all(row["available"] and row["mae"] <= 3
                              and (row["projection"] is None or .75 <= row["projection"] <= 1.25)
                              for row in scores.values()),
            }
            boards[f"REPID {subject}"] = {"original": original, "author": truth, "13": course, "open 80": candidate}
    finally:
        segmenter.close()
    report["board_sha256"] = panel(output / "comparison.png", boards)
    chart_scores = report["chart_mae"]
    report["passes"] = (report["portrait"]["passes"] and all(report["identity"].values())
                        and chart_scores["open"] <= chart_scores["course"] + 2
                        and all(row["passes"] for row in report["author"].values()))


if __name__ == "__main__":
    args = ArgumentParser(description=__doc__)
    for key in ("base", "dependencies", "output"):
        args.add_argument(key, type=Path)
    args.add_argument("--reverse", action="store_true")
    options = args.parse_args()
    run(options.base, options.dependencies, options.output, options.reverse)
