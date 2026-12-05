"""Compare a symmetric change of working luminance with normal two-image grade exports."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_dgpst_self_calibrated_color import reference_for_score, relative_grade
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_ordinary_local_response import (
    MANIFEST_SHA, PRESERVATION, REPID, admit, checked_json, checked_record, checked_rgb,
    digest, inputs, json_to, panel, passed_image, save,
)
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH, research13
from score_dgpst_author_portrait import CASES, NEGATIVE
from segment import Segmenter


PROTOCOL = Path(__file__).with_name("shared-luma-coordinate-protocol.md")
GALLERY = "sage-gallery-source-20261205"
GAINS = {"brighter": np.sqrt(2.), "darker": 1. / np.sqrt(2.)}


def decode(value):
    norm = value.astype(np.float64) / 255.
    return np.where(norm <= .04045, norm / 12.92, ((norm + .055) / 1.055) ** 2.4)


def change_coordinate(rgb, gain):
    linear = decode(rgb)
    peak = linear.max(axis=-1, keepdims=True)
    warped = linear * (gain / (1. + (gain - 1.) * peak))
    return 255. * np.where(warped <= .0031308, 12.92 * warped, 1.055 * warped ** (1. / 2.4) - .055)


def quantize(frame):
    return np.rint(np.clip(frame, 0., 255.)).astype(np.uint8)


def export_frame(server, frame, key):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, format="PNG")
    return request(server, "/api/media", buffer.getvalue(), f"{key}.png")["id"]


def move_and_reverse(server, target, reference, out):
    if np.array_equal(target, reference):
        return target.copy(), {}
    revisions = {}
    deltas = []
    for tag, gain in GAINS.items():
        target_view = quantize(change_coordinate(target, gain))
        reference_view = quantize(change_coordinate(reference, gain))
        folder = out / tag
        folder.mkdir()
        view_name = folder / "native.png"
        output, sha = actual_png(server, export_frame(server, target_view, "target"),
                                 export_frame(server, reference_view, "reference"), view_name)
        delta = change_coordinate(output, 1. / gain) - change_coordinate(target_view, 1. / gain)
        deltas.append(delta)
        revisions[tag] = {"native_sha256": sha, "original_roundtrip_max_rgb8":
                          float(np.abs(change_coordinate(target_view, 1. / gain) - target).max())}
    return quantize(target.astype(np.float64) + np.mean(deltas, axis=0)), revisions


def read_reference(base, group, token, expected):
    if group == "gallery":
        path = base / GALLERY / f"{token}_reference.jpg"
    else:
        subject, phase = token.split("/")
        donor = "0804" if subject == "1831" else "1831"
        path = base / REPID / "inputs" / f"{donor}-{phase}.png"
    return checked_rgb(path, expected)


def rms(values):
    return float(np.sqrt(np.mean(values * values)))


def generate(base, out, order, start):
    reports = {}
    identities = {}
    with serving(research13(out / "runtime")) as server:
        for key, original, archive, proof in inputs(base, order):
            if monotonic() - start > 180:
                raise TimeoutError("The fixed paired tone-coordinate comparison exceeded its budget")
            group, token = key.split("/", 1)
            subject = "/".join((group, token.split("/")[0]))
            folder = out / "cases" / key
            folder.mkdir(parents=True)
            reference = read_reference(base, group, token, proof["reference"])
            candidate, details = move_and_reverse(server, original, reference, folder)
            baseline = archive["13"]["on"]
            original_float = original.astype(np.float64)
            delta = baseline - original_float
            norm = rms(delta)
            scale = rms(candidate - original_float) / norm if norm else 0.
            equal = quantize(original_float + scale * delta)
            images = {"13": baseline, "symmetric": candidate, "equal_rms": equal, "original": original}
            reports[key] = {"outputs": {name: save(folder / f"{name}.png", frame) for name, frame in images.items()},
                            "branches": details, "source": proof, "scale": scale,
                            "rms_rgb8": {arm: rms(image - original_float) for arm, image in images.items()}}
            if subject not in identities:
                same, _ = move_and_reverse(server, original, original, folder)
                np.testing.assert_array_equal(same, original)
                identities[subject] = save(out / f"identity-{subject.replace('/', '-')}.png", same)
            print(key, flush=True)
    json_to(out / "predictions.json", {"cases": dict(sorted(reports.items())), "identity": dict(sorted(identities.items()))})
    return reports


def evaluate(base, out, reports):
    folder = base / GALLERY
    gallery = {row["file"]: row["sha256"] for row in checked_json(folder / "manifest.json", MANIFEST_SHA)}
    repid = checked_record(base, "repid_report")["pairs"]
    results, figures = {}, {}
    segmenter = Segmenter()
    try:
        for key, entry in sorted(reports.items()):
            group, token = key.split("/", 1)
            paths = out / "cases" / key
            frames = {name: checked_rgb(paths / f"{name}.png", sha) for name, sha in entry["outputs"].items()}
            original = frames.pop("original")
            masks, wanted = reference_for_score(base, folder, gallery, repid, segmenter, group, token, original)
            grades = {name: relative_grade(frame, original, wanted, masks, group == "gallery")
                      for name, frame in frames.items()}
            geometry, accepted = admit(original, frames["symmetric"])
            prior, candidate = (grades[name]["regions"] for name in ("13", "symmetric"))
            lost = sorted(zone for zone in prior if passed_image({zone: prior[zone]})
                          and not passed_image({zone: candidate[zone]}))
            regressions = {zone: candidate[zone]["mae"] - prior[zone]["mae"] for zone in sorted(PRESERVATION & prior.keys())
                           if prior[zone]["available"] and candidate[zone]["mae"] - prior[zone]["mae"] >= 1}
            results[key] = {"scores": grades, "geometry": geometry, "structure_passed": accepted,
                            "lost": lost, "regressed": regressions}
            figures[key] = {"original": original, **frames, "author target": wanted}
    finally:
        segmenter.close()
    return results, panel(out / "compare.png", figures)


def run(base, out, reverse):
    start = monotonic()
    if STRENGTH != .8:
        raise ValueError("This experiment requires the normal 80% renderer")
    torch.set_num_threads(4)
    out.mkdir()
    reports = generate(base, out, sorted(CASES, reverse=reverse), start)
    records, board = evaluate(base, out, reports)
    passed = {arm: [key for key, row in records.items() if row["scores"][arm]["joint"]
                    and (arm != "symmetric" or row["structure_passed"])]
              for arm in ("13", "symmetric", "equal_rms")}
    novel = sorted(set(passed["symmetric"]).difference(passed["13"], passed["equal_rms"]))
    issues = [key for key, row in records.items() if row["lost"] or row["regressed"]]
    advance = (len(novel) >= 2 and any(key.startswith("repid/") and key not in NEGATIVE for key in novel)
               and not issues and all(key in passed["symmetric"] for key in NEGATIVE))
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError("The fixed comparison exceeded its budget before the report")
    json_to(out / "results.json", {"checkpoint": CHECKPOINT, "protocol": digest(PROTOCOL),
                                   "driver": digest(Path(__file__)), "predictions": digest(out / "predictions.json"),
                                   "cases": records, "passed": passed, "new_cases": novel, "issues": issues,
                                   "advance": advance, "compare": board})
    print(passed, novel, issues, advance, round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
