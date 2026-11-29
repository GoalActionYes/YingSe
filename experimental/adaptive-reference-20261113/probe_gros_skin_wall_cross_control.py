"""Build the missing skin-only-reference to face-free-wall developer control."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_gros_local_editor_channel import actual_png, read_frame, request, serving
from probe_matched_wall_warmth_workbench import STABLE_SHA, target_areas
from probe_playraw_flash_room_workbench import added_endpoints
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, digest, json_to, panel
from reference_color_app.pipeline import algorithm_fingerprint
from reference_color_app.server import make_server
from run_positional_warmth_trial import MANIFEST_SHA, read_manifest, read_photo
from spatial_workbench import make_spatial_workbench


DONORS = ("2", "3", "4")
LIGHTS = ("cold", "warm")
STATES = ("off", "on")
INPUT_KEYS = tuple(f"{light}-{state}" for light in LIGHTS for state in STATES)
ARCHIVE = "0198b52a85999a5f04a7939742712dec26c1e29d31cdca96db32d08425beb0c7"
LIMIT = 3.
MACHINE_SECONDS = 4 * 60


def program_inputs(base, original_directory):
    donor_report = checked_json(original_directory / "results.json", ARCHIVE)
    if set(donor_report["qualified"]) != set(DONORS):
        raise ValueError("Changed source cohort")
    references = {}
    for donor in DONORS:
        records = donor_report["intake"][donor]
        references[donor] = {}
        for light in LIGHTS:
            if not records[light]["qualified"]:
                raise ValueError("Source photo lost its authored-local-edit qualification")
            for state in STATES:
                path = original_directory / donor / light / f"{state}.png"
                fingerprint = records[light]["hashes"][state]
                references[donor][f"{light}-{state}"] = (path, read_frame(path, fingerprint), fingerprint)
    manifest = read_manifest()
    targets = {}
    for family, entry in manifest["families"].items():
        spec = entry["target"]
        receipt = spec["photos"]["off"]
        image = read_photo(base, receipt, family)
        areas = target_areas(image, spec, False)
        areas["whole"] = np.ones(image.shape[:2], dtype=bool)
        targets[family] = (base / receipt["path"], image, areas, receipt["png_sha256"])
    return targets, references, donor_report


def change(first, second):
    delta = np.subtract(second, first, dtype=np.int16)
    return dict(mae=float(np.abs(delta).mean()), median_rgb8=np.median(delta, axis=0).tolist())


def score_region(original, frames, area):
    q = original[area]
    values = {key: frames[key][area] for key in INPUT_KEYS}
    source_distance = {key: change(q, pixels) for key, pixels in values.items()}
    by_state = {tag: change(values[f"cold-{tag}"], values[f"warm-{tag}"]) for tag in STATES}
    by_light = {tag: change(values[f"{tag}-off"], values[f"{tag}-on"]) for tag in LIGHTS}
    records = {
        "absolute": source_distance,
        "lamp": by_state,
        "edit": by_light,
    }
    passed = {kind: all(item["mae"] <= LIMIT for item in comparison.values())
              for kind, comparison in records.items()}
    cold_edit = np.subtract(values["cold-on"], values["cold-off"], dtype=np.int16)
    warm_edit = np.subtract(values["warm-on"], values["warm-off"], dtype=np.int16)
    interaction = change(cold_edit, warm_edit)
    return {**records, "interaction": interaction, "gates": passed,
            "passed": all(passed.values()), "pixels": int(area.sum())}


def run_exports(server, folder, targets, references, deadline):
    def upload(path):
        return request(server, "/api/media", path.read_bytes(), path.name)["id"]

    uploaded = {donor: {key: upload(item[0]) for key, item in views.items()} for donor, views in references.items()}
    outputs, identities = {}, {}
    for family, (path, original, _, _) in targets.items():
        destination = folder / family
        destination.mkdir()
        request_id = upload(path)
        rgb, checksum = actual_png(server, request_id, request_id, destination / "same.png")
        identities[family] = dict(sha256=checksum, exact=bool(np.array_equal(rgb, original)))
        outputs[family] = {}
        for donor in DONORS:
            place = destination / donor
            place.mkdir()
            outputs[family][donor] = {}
            for key in INPUT_KEYS:
                if monotonic() >= deadline:
                    raise TimeoutError("Budget exceeded before the next workbench export")
                image, sha = actual_png(server, request_id, uploaded[donor][key], place / f"{key}.png")
                if image.shape != original.shape:
                    raise ValueError("PNG does not match the target resolution")
                outputs[family][donor][key] = (image, sha)
            print(folder.name, family, donor, flush=True)
    return outputs, identities


def run(base, out):
    if algorithm_fingerprint() != STABLE_SHA or STRENGTH != .8:
        raise ValueError("Changed workbench baseline")
    base = base.absolute()
    source = base / "gros-local-editor-channel-v2"
    targets, references, donor_report = program_inputs(base, source)
    torch.set_num_threads(4)
    deadline = monotonic() + MACHINE_SECONDS
    out.mkdir()
    ready, identities = {}, {}
    for name, factory, options in (
        ("stable", make_server, {}),
        ("spatial13", make_spatial_workbench, {"enhanced": True}),
    ):
        folder = out / name
        folder.mkdir()
        with serving(factory(out / f"{name}-session", **options)) as server:
            if name == "spatial13" and server.store.engine.checkpoint_sha != CHECKPOINT:
                raise ValueError("Changed spatial weights")
            ready[name], identities[name] = run_exports(server, folder, targets, references, deadline)

    hashes = {model: {family: {donor: {key: item[1] for key, item in states.items()} for donor, states in donors.items()}
                      for family, donors in by_target.items()} for model, by_target in ready.items()}
    receipt = out / "export-receipt.json"
    json_to(receipt, dict(outputs=hashes, identity=identities))
    cases = {}
    for family, (_, original, areas, _) in targets.items():
        for donor in DONORS:
            by_arm = {}
            for model, outputs in ready.items():
                panels = {key: item[0] for key, item in outputs[family][donor].items()}
                coverage = {key: added_endpoints(original, image) for key, image in panels.items()}
                measures = {name: score_region(original, panels, area) for name, area in areas.items()}
                by_arm[model] = dict(scores=measures, added_endpoints=coverage,
                                     passed=identities[model][family]["exact"] and all(
                                         part["passed"] for name, part in measures.items() if name != "whole"))
            image = panel(out / f"{family}-from-{donor}.png", {
                "target": {"original": original},
                "reference": {key: item[1] for key, item in references[donor].items()},
                **{model: {key: item[0] for key, item in values[family][donor].items()} for model, values in ready.items()},
            })
            cases[f"{family}/{donor}"] = dict(arms=by_arm, panel=image)

    historical = {name: row["complete_pass"] for name, row in donor_report["cases"].items()}
    json_to(out / "results.json", dict(manifest=MANIFEST_SHA, donor_archive=ARCHIVE, stable=STABLE_SHA, checkpoint=CHECKPOINT,
                                      strength=STRENGTH, threshold_rgb8=LIMIT,
                                      input_hashes={key: value[3] for key, value in targets.items()},
                                      reference_hashes={donor: {key: item[2] for key, item in states.items()}
                                                        for donor, states in references.items()},
                                      receipt=digest(receipt), historical_same_kind=historical, identities=identities, cases=cases))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
