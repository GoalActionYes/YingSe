"""Run the pinned Grade Images search on ordinary two-image authored comparisons."""
from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from probe_authored_portrait_axis_limits import GOLD_INPUTS, MANIFESTS, REPID, checked_record, cohort
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


REVISION = "02c857d4c6b25872c7a9d49f26683faecd8735ea"
INTAKE_SHA = "994c586d4a6b48aa7b4d1bafc1983520115d3da6bfde5b3d61913ba23e96ee0a"
OLD_RUN = "canon-authored-cross-scene-20261204-a"
OLD_SHA = "a061c5e2883060eecd13d1173cd06109b43bc0648d24d2a492e343f9cdcb4d65"
PROTOCOL = Path(__file__).with_name("grade-images-safety-search-protocol.md")
PAIRS = ("unchanged", "authored", "identity")


def verify_upstream(upstream):
    files = checked_json(upstream / "upstream.json", INTAKE_SHA)
    for row in files:
        raw = (upstream / row["path"]).read_bytes()
        blob = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if len(raw) != row["size"] or blob != row["sha"]:
            raise ValueError(f"Unexpected upstream bytes: {row['path']}")
    return {row["path"]: row["sha"] for row in files}


def frozen_inputs(base):
    gold = checked_record(base, "gold_inputs")
    repid = checked_record(base, "repid_exports")
    for kind, pair in (("gold", ("home", "statue")), ("repid", ("0804", "1831"))):
        for target, reference in (pair, pair[::-1]):
            if kind == "gold":
                root = base / GOLD_INPUTS / "a"
                states = ("off", "on")
                hashes = lambda name, phase: gold["photos"][name]["pngs"]["a"][phase]
            else:
                root = base / REPID / "inputs"
                states = ("original", "plus25")
                hashes = lambda name, phase: repid["input"][name][phase]["png"]
            original = root / f"{target}-{states[0]}.png"
            initial = {role: root / f"{reference}-{phase}.png"
                       for role, phase in zip(PAIRS[:2], states, strict=True)}
            for phase, file in zip(states, initial.values(), strict=True):
                if digest(file) != hashes(reference, phase):
                    raise ValueError(f"Frozen reference changed: {file}")
            if digest(original) != hashes(target, states[0]):
                raise ValueError(f"Frozen original changed: {original}")
            yield f"{kind}-{target}", original, {**initial, "identity": original}


def command(script, arguments, log, returncodes):
    with log.open("wb") as stream:
        process = subprocess.run([sys.executable, "-X", "utf8", str(script), *map(str, arguments)],
                                 stdout=stream, stderr=subprocess.STDOUT, timeout=80)
    if process.returncode not in returncodes:
        raise RuntimeError(f"Grade Images returned {process.returncode}; see {log}")


def render(upstream, original, reference, output):
    output.mkdir(parents=True)
    scripts = upstream / "scripts"
    template = upstream / "assets/recipes/neutral-correction.json"
    search_dir = output / "search"
    args = [original, reference, "--template", template, "--intensity", "standard", "--output-dir", search_dir]
    command(scripts / "search_match.py", args, output / "search.log", {0, 1})
    report = json.loads((search_dir / "match-search-report.json").read_bytes())
    if report["source_sha256"] != digest(original) or Path(report["reference"]) != reference.resolve():
        raise ValueError("Unexpected search input identity")
    snapshot = [{key: entry[key] for key in ("strength", "status", "safety_failures", "match", "structure")}
                for entry in report["candidates"]]
    if report["strength_grid"] != [.50, .65, .79]:
        raise ValueError("The standard search range changed")
    if not report["selected"]:
        return {"candidates": snapshot, "status": report["status"]}
    recipe = search_dir / "selected-recipe.json"
    result = output / "native.png"
    command(scripts / "grade.py", ["render", original, "--recipe", recipe, "--output", result],
            output / "render.log", {0})
    manifest = json.loads(result.with_suffix(".png.manifest.json").read_bytes())
    native_sha = manifest["output_sha256"]
    base = checked_rgb(original, report["source_sha256"])
    native = checked_rgb(result, native_sha)
    if manifest["input_sha256"] != report["source_sha256"] or native.shape != base.shape:
        raise ValueError("External rendering changed target identity or dimensions")
    selected = finish_spatial(base, native, STRENGTH)
    return {"candidates": snapshot, "status": report["status"],
            "selected_strength": report["selected"]["strength"], "recipe_sha256": digest(recipe),
            "native_sha256": native_sha, "output_sha256": save(output / "output.png", selected)}


def run(base, upstream, out, reverse):
    proof = verify_upstream(upstream)
    archived_scores = checked_json(base / OLD_RUN / "evidence.json", OLD_SHA)
    if archived_scores["baseline"] != CHECKPOINT or archived_scores["strength"] != STRENGTH:
        raise ValueError("Unexpected comparison baseline")
    pool = dict((name, (original, references)) for name, original, references in frozen_inputs(base))
    out.mkdir()
    predictions = {}
    for name in sorted(pool, reverse=reverse):
        original, references = pool[name]
        predictions[name] = {}
        for phase in sorted(PAIRS, reverse=reverse):
            proof_case = render(upstream / "skills/grade-images", original, references[phase], out / name / phase)
            predictions[name][phase] = proof_case
            print(name, phase, proof_case["status"], proof_case.get("selected_strength"), flush=True)
    json_to(out / "predictions.json", predictions)

    cases, boards = {}, {}
    for name, original, edited, _, masks, _ in cohort(base):
        for phase in PAIRS:
            info = predictions[name][phase]
            output_sha = info.get("output_sha256")
            if output_sha is None:
                continue
            rendered = checked_rgb(out / name / phase / "output.png", output_sha)
            if phase == "identity":
                info["exact"] = bool(np.array_equal(rendered, original))
                info["mae"] = float(np.abs(rendered.astype(np.int16) - original).mean())
                continue
            desired = finish_spatial(original, edited, STRENGTH) if phase == "authored" else original
            previous = archived_scores["cases"][name][phase]
            scores = {area: measure(rendered, original, desired, mask) for area, mask in masks.items()}
            info["scores"] = scores
            info["passed"] = passed_image(scores)
            info["comparison"] = {key: previous["scores"][key] for key in ("13", "13-half", "known-pair")}
            _, references = pool[name]
            reference_path = references[phase]
            boards[f"{name} / {phase}"] = {
                "target": original, "reference": checked_rgb(reference_path, digest(reference_path)),
                "13": checked_rgb(base / OLD_RUN / f"{name}-{phase}-13.png", previous["png_sha256"]["13"]),
                "Grade Images": rendered, "authored expected": desired,
            }
        entries = predictions[name]
        cases[name] = all(entries[phase].get("passed", False) for phase in PAIRS[:2]) and entries["identity"].get("exact", False)
    result = {"upstream_commit": REVISION, "upstream_blobs": proof, "script_sha256": digest(Path(__file__)),
              "protocol_sha256": digest(PROTOCOL), "old_archive_sha256": OLD_SHA, "baseline": CHECKPOINT,
              "strength": STRENGTH, "inputs": MANIFESTS, "results": predictions, "complete_pass": cases}
    if boards:
        result["board_sha256"] = panel(out / "compare.png", boards)
    json_to(out / "results.json", result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "upstream", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
