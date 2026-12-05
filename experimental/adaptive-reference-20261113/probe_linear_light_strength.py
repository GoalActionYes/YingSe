"""Compare light-linear and encoded-sRGB mixing on frozen 13-series exports."""

from argparse import ArgumentParser
from os import link
from pathlib import Path
from shutil import copytree
from time import monotonic
from unittest.mock import patch

import numpy as np
import torch

import spatial_store
from probe_cl3an_real_light_global_fit import encode, linearize
from probe_grade_drift_removal import CHANNELS
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to
from probe_warmth_development_workbench import export_cases, input_cases, record_routes, research13, score_cases
from reference_color_app.adjustments import transform
from reference_color_app.lut import _strength
from run_positional_warmth_trial import read_manifest
from spatial_render import finish_spatial, validate_rgb


BASE_RECEIPT = "c8ca2e1a495337b5f93348d99e889548fa5731ddc29c3f517d042c4f7c830dea"
PROTOCOL = Path(__file__).with_name("linear-light-strength-protocol.md")
SRGB8_LINEAR = linearize(np.arange(256, dtype=np.float32) / 255)


def finish_linear_light(rgb, graded, strength, adjustments=None):
    validate_rgb(rgb)
    validate_rgb(graded)
    if rgb.shape != graded.shape:
        raise ValueError("Grade dimensions changed")
    amount = float(_strength(strength))
    if amount in (0, 1) or rgb is graded:
        return finish_spatial(rgb, graded, amount, adjustments)
    blended_light = (1-amount) * SRGB8_LINEAR[rgb] + amount * SRGB8_LINEAR[graded]
    return np.rint(transform(encode(blended_light), adjustments) * 255).astype(np.uint8)


def check_blend():
    ramp = np.broadcast_to(np.arange(256, dtype=np.uint8)[None, :, None], (1, 256, 3)).copy()
    other = np.flip(ramp, axis=1).copy()
    for strength in (0, 1):
        np.testing.assert_array_equal(finish_linear_light(ramp, other, strength), finish_spatial(ramp, other, strength))
    np.testing.assert_array_equal(finish_linear_light(ramp, ramp.copy(), STRENGTH), ramp)
    dark, bright = ramp[:, :1], ramp[:, -1:]
    midpoint = int(finish_linear_light(dark, bright, .5)[0, 0, 0])
    assert midpoint == 188
    saturated_a = np.array([[[31, 82, 122]]], dtype=np.uint8)
    saturated_b = np.array([[[61, 121, 52]]], dtype=np.uint8)
    forward = finish_linear_light(saturated_a, saturated_b, .8)
    np.testing.assert_array_equal(forward, finish_linear_light(saturated_b, saturated_a, .2))
    return {"black_white_50_percent": midpoint, "endpoints": "pixel_identical", "same_ramp": "pixel_identical"}


def base_files(archive, out):
    archived = archive / "13"
    target = out / "13"
    target.mkdir()
    for picture in archived.glob("identity-*.png"):
        link(picture, target / picture.name)
    copytree(archived / "cases", target / "cases", copy_function=link)


def evaluate(base, out, cases, archives, manifest, receipts):
    cases_result, changes = score_cases(base, out, cases, archives, manifest, receipts)
    comparison = changes["linear-light"]
    outcomes = {}
    for name, row in cases_result.items():
        outcomes[name] = {"passes": row["passes"], "same_image": row["same_image"],
                          "regions": row["regions"], "board": row["board"],
                          "gained": comparison[name]["gained"], "lost": comparison[name]["lost"]}
    newly_passing = [case for case, row in outcomes.items() if row["passes"]["linear-light"] and not row["passes"]["13"]]
    lost = sum(len(row["lost"]) for row in outcomes.values())
    passed = {arm: sum(row["passes"][arm] for row in outcomes.values()) for arm in receipts}
    advances = (any(case.startswith("neg/") for case in newly_passing)
                and any(case.startswith(("skin/", "wall/")) for case in newly_passing) and lost == 0)
    return {"complete_passes": passed, "newly_passing": sorted(newly_passing), "lost_checks": lost,
            "gained_checks": sum(len(row["gained"]) for row in outcomes.values()), "advances": advances,
            "cases": outcomes}


def run(base, out, reverse):
    started = monotonic()
    baseline = base / "warmth-development-workbench-b"
    baseline_receipt = checked_json(baseline / "exports.json", BASE_RECEIPT)["13"]
    archives = {name: (base / folder, checked_json(base / folder / "results.json", checksum))
                for name, (folder, checksum) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    if reverse:
        cases = dict(reversed(tuple(cases.items())))
    torch.set_num_threads(4)
    checks = check_blend()
    out.mkdir()
    base_files(baseline, out)
    candidate = out / "linear-light"
    candidate.mkdir()
    session = candidate / "session"
    with serving(research13(session)) as server, patch.object(spatial_store, "finish_spatial", finish_linear_light):
        receipt = export_cases(server, candidate, cases)
        receipt["model"] = server.store.engine_tag
    record_routes(session, receipt)
    if receipt["model"] != baseline_receipt["model"] or receipt["targets"] != baseline_receipt["targets"]:
        raise ValueError("The archived and candidate paths must share the same model and inputs")
    for name, roles in receipt["outputs"].items():
        for role, row in roles.items():
            archived = baseline_receipt["outputs"][name][role]
            if row["analysis"] != archived["analysis"] or row["analysis"]["method"] != "grid":
                raise ValueError(f"Changed analysis route: {name}/{role}")
    json_to(out / "exports.json", receipt)
    end_export = monotonic()
    summary = evaluate(base, out, cases, archives, manifest, {"13": baseline_receipt, "linear-light": receipt})
    json_to(out / "results.json", dict(summary, controls=checks, protocol=digest(PROTOCOL), strength=STRENGTH,
                                      archived_receipt=BASE_RECEIPT, candidate_receipt=digest(out / "exports.json")))
    finished = monotonic()
    if end_export-started > 360 or finished-end_export > 180:
        raise TimeoutError("Linear-light comparison exceeded its fixed budget")
    print({key: value for key, value in summary.items() if key != "cases"}, flush=True)
    print(f"Export {end_export-started:.2f}s; score {finished-end_export:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
