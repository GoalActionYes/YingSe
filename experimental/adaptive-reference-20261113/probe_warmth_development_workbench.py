"""Export frozen warmth cases through one workbench path and apply the original gates."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_grade_drift_removal import CHANNELS, evaluate, evaluated_gates, render_sources
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_gros_skin_wall_cross_control import INPUT_KEYS, score_region
from probe_matched_wall_warmth_workbench import STABLE_SHA
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel
from reference_color_app.media import _validate_image_mode
from reference_color_app.pipeline import algorithm_fingerprint
from reference_color_app.server import make_server
from run_positional_warmth_trial import MANIFEST_SHA, ROLES, read_manifest
from spatial_workbench import make_spatial_workbench


CASE_COUNTS = {"neg": 6, "wall": 2, "skin": 6, "film": 6}
MACHINE_SECONDS = 360


@dataclass(frozen=True)
class Picture:
    path: Path
    sha256: str


@dataclass(frozen=True)
class Case:
    target: Picture
    references: dict[str, Picture]
    history: dict[str, dict[str, Picture]]


def input_cases(base, archives, manifest):
    cases = {}
    skin_root, skin_archive = archives["skin"]
    film_root, film_archive = archives["film"]
    neg_root, neg_archive = archives["neg"]
    neg_archive["output_identity"] = checked_json(neg_root / "export-receipt.json", neg_archive["receipt"])
    for suite, key, _, paths, hashes in render_sources(base, archives, manifest):
        if suite in ("neg", "wall"):
            family, donor = key.rsplit("-", 1) if suite == "neg" else (key, None)
            entry = manifest["families"][family]
            target = entry["target"]["photos"]["off"]
            source = Picture(base / target["path"], target["png_sha256"])
        else:
            subject, donor = key.split("-from-", 1)
            if subject == donor:
                raise ValueError("Expected two different source subjects")
            if suite == "skin":
                source = Picture(skin_root / subject / "cold/off.png",
                                 skin_archive["intake"][subject]["cold"]["hashes"]["off"])
            else:
                source = Picture(film_root / f"{subject}-cold-off.png",
                                 film_archive["inputs"][f"{subject}-cold"]["hashes"]["off"])
        if suite == "wall":
            references = {role: Picture(base / entry["reference"][role]["path"],
                                        entry["reference"][role]["png_sha256"]) for role in ROLES}
        else:
            references = {}
            for role in INPUT_KEYS:
                lamp, state = role.split("-")
                if suite == "film":
                    picture = Picture(film_root / f"{donor}-{role}.png",
                                      film_archive["inputs"][f"{donor}-{lamp}"]["hashes"][state])
                else:
                    picture = Picture(skin_root / donor / lamp / f"{state}.png",
                                      skin_archive["intake"][donor][lamp]["hashes"][state])
                references[role] = picture
        if references.keys() != paths.keys() or len(references) != 4 or any(
                picture.sha256 == source.sha256 for picture in references.values()):
            raise ValueError(f"Unexpected sources for {suite}/{key}")
        history = {"13": {
            role: Picture(path, hashes[role]) for role, path in paths.items()
        }}
        if suite == "neg":
            prior = neg_archive["output_identity"]["outputs"]["stable"][family][donor]
            history["stable"] = {role: Picture(neg_root / "stable" / family / donor / f"{role}.png", prior[role])
                                 for role in references}
        if suite in ("skin", "film"):
            folder, archive = archives[suite]
            history["stable"] = {role: Picture(folder / f"{key}-stable-{role}.png",
                                                archive["cases"][key]["hashes"][f"stable-{role}"])
                                 for role in references}
        cases[f"{suite}/{key}"] = Case(source, references, history)
    if Counter(key.split("/")[0] for key in cases) != CASE_COUNTS:
        raise ValueError("Changed four-suite development cohort")
    return cases


def export_cases(server, root, cases):
    deadline = monotonic() + MACHINE_SECONDS
    owned = {}
    identities, photos = {}, {}

    def upload(picture):
        if picture.sha256 not in owned:
            if digest(picture.path) != picture.sha256:
                raise ValueError(f"Changed workbench input: {picture.path}")
            owned[picture.sha256] = request(server, "/api/media", picture.path.read_bytes(), "image.png")["id"]
        return owned[picture.sha256]

    for name, case in cases.items():
        target_id = upload(case.target)
        folder = root / "cases" / name
        folder.mkdir(parents=True)
        identity = case.target.sha256
        if identity not in identities:
            _, checksum = actual_png(server, target_id, target_id, root / f"identity-{identity}.png")
            identities[identity] = checksum
        photos[name] = {}
        for role, picture in case.references.items():
            if monotonic() > deadline:
                raise TimeoutError("Exceeded time budget for one workbench")
            reference_id = upload(picture)
            rendered, checksum = actual_png(server, target_id, reference_id, folder / f"{role}.png")
            photos[name][role] = dict(reference=picture.sha256, output=checksum, shape=list(rendered.shape))
        print(root.name, name, flush=True)
    return dict(outputs=photos, identities=identities,
                targets={name: case.target.sha256 for name, case in cases.items()})


def record_routes(root, receipt):
    routes = {}
    for path in (root / "mappings").glob("*.json"):
        record = json.loads(path.read_bytes())
        inputs = record["identity"]
        pair = (inputs["target"], inputs["reference"])
        diag = record["diagnostics"]
        if diag.get("certified_aligned", {}).get("accepted"):
            method = "aligned"
        else:
            method = "grid" if diag.get("engine") == "spatial" else "global"
        routes[pair] = dict(method=method, model=diag.get("model_identity"),
                            code=inputs["codefingerprint"])
    for case, roles in receipt["outputs"].items():
        for row in roles.values():
            row["analysis"] = routes[(receipt["targets"][case], row["reference"])]


def read_export(path, identity, shape):
    if digest(path) != identity:
        raise ValueError(f"Changed PNG export: {path}")
    with Image.open(path) as img:
        if img.format != "PNG" or img.mode != "RGB" or img.size != shape[1::-1] or img.n_frames != 1:
            raise ValueError(f"Expected a native-size RGB8 PNG: {path}")
        _validate_image_mode(img)
        return np.asarray(img)


def suite_checks(suite, regions):
    checks = evaluated_gates(suite, regions)
    for zone, row in regions.items():
        if suite == "film" or (suite == "skin" and not zone.startswith("screen_")):
            for light, response in row["response"].items():
                projection = response["projection"]
                checks[f"{zone}/style_projection/{light}"] = projection is not None and .75 <= projection <= 1.25
                checks[f"{zone}/style_mae/{light}"] = response["response_mae"] <= 3
    return checks


def compare_checks(baseline, candidate):
    if baseline.keys() != candidate.keys():
        raise ValueError("Compared models must have the same evaluation cases")
    changes = {}
    for case, base in baseline.items():
        after = candidate[case]
        if base.keys() != after.keys():
            raise ValueError(f"Missing or unexpected evaluation checks: {case}")
        changes[case] = dict(gained=sorted(key for key, value in base.items() if not value and after[key]),
                             lost=sorted(key for key, value in base.items() if value and not after[key]))
    return changes


def score_cases(base, out, cases, archives, manifest, receipts):
    checks = {name: {} for name in receipts}
    results = {}
    for tag, case in cases.items():
        suite = tag.split("/")[0]
        picture = case.target
        original = checked_rgb(picture.path, picture.sha256)
        frames, historical, same_image = {}, {}, {}
        for engine, evidence in receipts.items():
            if evidence["targets"][tag] != picture.sha256:
                raise ValueError("Receipt refers to the wrong target")
            absolute = read_export(out / engine / f"identity-{picture.sha256}.png",
                                   evidence["identities"][picture.sha256], original.shape)
            same_image[engine] = bool(np.array_equal(absolute, original))
            outputs = {}
            for role, row in evidence["outputs"][tag].items():
                if row["reference"] != case.references[role].sha256 or tuple(row["shape"]) != original.shape:
                    raise ValueError(f"Unexpected input pair or output dimensions: {engine}/{tag}/{role}")
                outputs[role] = read_export(out / engine / "cases" / tag / f"{role}.png",
                                            row["output"], original.shape)
            frames[engine] = outputs
            if engine in case.history:
                history = {}
                for role, archived in case.history[engine].items():
                    before = checked_rgb(archived.path, archived.sha256)
                    diff = np.subtract(outputs[role], before, dtype=np.int16)
                    history[role] = dict(same_pixels=not bool(diff.any()), mae=float(np.abs(diff).mean()))
                historical[engine] = dict(route="api" if suite in ("skin", "neg") else "direct", outputs=history)
        regions, expected = evaluate(tag, base, original, frames, manifest, archives)
        for engine, values in regions.items():
            checks[engine][tag] = dict(suite_checks(suite, values), same_image=same_image[engine])
        whole = {engine: score_region(original, pictures, np.ones(original.shape[:2], dtype=bool))
                 for engine, pictures in frames.items()} if suite == "neg" else {}
        folder = out / "comparison" / tag
        folder.mkdir(parents=True)
        refs = {role: checked_rgb(item.path, item.sha256) for role, item in case.references.items()}
        board = panel(folder / "comparison.png", {"target": dict(original=original, expected=expected),
                                                   "reference": refs, **frames})
        results[tag] = dict(regions=regions, whole_informational=whole, historical=historical,
                            board=board, same_image=same_image,
                            passes={engine: same_image[engine] and all(row["passed"] for row in values.values())
                                    for engine, values in regions.items()})
    changes = {name: compare_checks(checks["13"], values) for name, values in checks.items() if name != "13"}
    return results, changes


def stable(root):
    if algorithm_fingerprint() != STABLE_SHA:
        raise ValueError("Unexpected stable algorithm identity")
    return make_server(root)


def research13(root):
    server = make_spatial_workbench(root, enhanced=True)
    if server.store.engine.checkpoint_sha != CHECKPOINT:
        server.server_close()
        raise ValueError("Unexpected 13-series checkpoint")
    return server


def run(base, out, factories):
    if STRENGTH != .8 or "13" not in factories:
        raise ValueError("Use 80% strength and include the 13-series comparison")
    base = base.absolute()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", sha256))
                for name, (folder, sha256) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    torch.set_num_threads(4)
    out.mkdir()
    receipts = {}
    for name, factory in factories.items():
        root = out / name
        root.mkdir()
        with serving(factory(root / "session")) as server:
            receipt = export_cases(server, root, cases)
            record_routes(root / "session", receipt)
            receipts[name] = dict(receipt, model=getattr(server.store, "engine_tag", None))
    json_to(out / "exports.json", receipts)
    results, changes = score_cases(base, out, cases, archives, manifest, receipts)
    summary = {engine: {suite: sum(row["passes"][engine] for key, row in results.items() if key.startswith(suite+"/"))
                        for suite in CASE_COUNTS} for engine in factories}
    matching_history = all(item["same_pixels"] for case in results.values() for history in case["historical"].values()
                           if history["route"] == "api" for item in history["outputs"].values())
    script = Path(__file__)
    json_to(out / "results.json", dict(
        output_receipt=digest(out / "exports.json"), archives={name: value[1] for name, value in CHANNELS.items()},
        manifest=MANIFEST_SHA, strength=STRENGTH,
        protocol=digest(script.with_name("warmth-development-workbench-protocol.md")), script=digest(script),
        baselines={"stable": STABLE_SHA, "13": CHECKPOINT},
        case_counts=CASE_COUNTS, complete_passes=summary, matching_api_history=matching_history,
        cases=results, changes=changes))
    print(summary, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--13-only", action="store_true", dest="research_only")
    args = parser.parse_args()
    factories = {"13": research13} if args.research_only else {"13": research13, "stable": stable}
    run(args.base, args.out, factories)
