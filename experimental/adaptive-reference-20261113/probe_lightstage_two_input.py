"""Run the frozen ordinary-input grader on matched light and digital references."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_lightstage_face_intake import SAMPLES, display, measurement, member
from probe_signature_portrait_opposed_grades import measure, passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial


PARENT = "07b7620d6b87fa5ec03141e4f0ddf76a6bc7a3df892538fddbddeec434a75db0"
TAGS = ("white", "light-a", "digital-a", "light-b", "digital-b")
STRENGTH = .8
PROTOCOL = Path(__file__).with_name("lightstage-two-input-protocol.md")


def render(engine, target, reference, strength):
    if np.array_equal(target, reference):
        return target.copy()
    return finish_spatial(target, engine.prepare(target, reference).apply(target), strength)


def predict(out, suite, fingerprints, reverse):
    torch.set_num_threads(2)
    engine = SpatialEngine("multiref-v1")
    inputs = {name: {tag: checked_rgb(suite / f"{name}-{tag}.png", fingerprints[name][tag])
                     for tag in TAGS} for name in SAMPLES}
    versions = {}
    for name in sorted(SAMPLES, reverse=reverse):
        other, = set(SAMPLES) - {name}
        target = inputs[name]["white"]
        same = render(engine, target, target, STRENGTH)
        np.testing.assert_array_equal(same, target)
        versions[name] = {"same": save(out / f"{name}-same.png", same), "references": {}}
        for tag in TAGS[::-1] if reverse else TAGS:
            recipe = engine.prepare(target, inputs[other][tag])
            graded = recipe.apply(target)
            versions[name]["references"][tag] = {
                method: save(out / f"{name}-{tag}-{method}.png", finish_spatial(target, graded, level))
                for method, level in (("13", STRENGTH), ("half", STRENGTH / 2))
            }
    json_to(out / "predictions.json", {"checkpoint_sha256": engine.checkpoint_sha,
                                     "output": {name: {"same": files["same"], "references": dict(sorted(files["references"].items()))}
                                                for name, files in sorted(versions.items())}})
    return inputs, versions


def scoring_data(source, name, row, target):
    payload = member(source, name)
    if sha256(payload).hexdigest() != row["map_sha256"]:
        raise ValueError("Changed reflection map")
    energy, _ = measurement(payload)
    white = energy[..., 0]
    linear = white * (.7 / np.quantile(white[white > 0], .995))
    np.testing.assert_array_equal(display(linear), target)
    intensity = white.mean(axis=2)
    yy, xx = np.indices(intensity.shape)
    height, width = intensity.shape
    visible = intensity > intensity.max() * .18
    face = visible & (yy > height * .28) & (yy < height * .64) & (xx > width * .24) & (xx < width * .76)
    areas = {"left": face & (xx < width * .5), "right": face & (xx >= width * .5), "face": face,
             "visible": visible, "whole": np.ones_like(face)}
    assert [int(areas[part].sum()) for part in ("left", "right")] == row["face_counts"]
    return linear, areas


def evaluate(out, source, inputs, versions, archive):
    report, boards = {}, {}
    for name in sorted(SAMPLES):
        other, = set(SAMPLES) - {name}
        target = inputs[name]["white"]
        linear, areas = scoring_data(source, name, archive[name], target)
        expected = {direction: finish_spatial(target, display(linear * np.array(
            archive[other]["scores"][direction]["digital_gains_linear"])), STRENGTH)
                    for direction in ("a", "b")}
        frames = {method: {tag: checked_rgb(out / f"{name}-{tag}-{method}.png",
                                             versions[name]["references"][tag][method]) for tag in TAGS}
                  for method in ("13", "half")}

        def score(frame, answer, before=None):
            return {zone: measure(frame, target, answer, mask, before) for zone, mask in areas.items()}

        records = {}
        for method, results in frames.items():
            white = results["white"]
            records[method] = {"white": score(white, target), "pairs": {}}
            for direction, desired in expected.items():
                light, digital = (results[f"{tag}-{direction}"] for tag in ("light", "digital"))
                metrics = {"light": score(light, target), "light_increment": score(light, target, white),
                           "digital": score(digital, desired), "digital_increment": score(digital, desired, white),
                           "light_as_style": score(light, desired, white)}
                gates = {key: passed_image(values) for key, values in metrics.items() if key != "light_as_style"}
                gates["white"] = passed_image(records[method]["white"])
                records[method]["pairs"][direction] = {"metrics": metrics, "gates": gates,
                                                       "passes": all(gates.values()),
                                                       "light_digital_face_output_mae": float(
                                                           np.abs(light.astype(np.int16)-digital)[areas["face"]].mean())}
        for direction, desired in expected.items():
            for tag, want in (("light", target), ("digital", desired)):
                label = f"{tag}-{direction}"
                boards[f"{name}/{label}"] = {"target": target, "reference": inputs[other][label],
                                             "13": frames["13"][label], "half": frames["half"][label],
                                             "expected": want}
        report[name] = records
    return report, panel(out / "compare.png", boards)


def run(suite, source, out, reverse):
    start = monotonic()
    archive = checked_json(suite / "evidence.json", PARENT)
    out.mkdir()
    fingerprints = {name: row["output_png"] for name, row in archive.items()}
    inputs, versions = predict(out, suite, fingerprints, reverse)
    scores, board = evaluate(out, source, inputs, versions, archive)
    json_to(out / "evidence.json", {"source_sha256": PARENT, "protocol_sha256": digest(PROTOCOL),
                                   "predictions_sha256": digest(out / "predictions.json"),
                                   "board_sha256": board, "scores": scores})
    print(f"{monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.suite, args.source, args.output, args.reverse)
