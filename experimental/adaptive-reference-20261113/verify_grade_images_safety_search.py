"""Recheck saved Grade Images renders and ask whether an alternate saved recipe clears the gate."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_authored_portrait_axis_limits import cohort
from probe_target_mirror_chroma import checked_rgb, digest, json_to
from probe_warmth_development_workbench import STRENGTH


def check_regions(original, rendered, desired, masks, recorded=None):
    by_region = {}
    for region, mask in masks.items():
        change = rendered[mask] - original[mask]
        truth = desired[mask] - original[mask]
        if len(change) < 64:
            if recorded is not None and recorded[region]["available"]:
                raise ValueError(f"Unexpected available region: {region}")
            by_region[region] = {"passed": False, "available": False, "pixels": len(change)}
            continue
        error = float(np.abs(change - truth).mean())
        projection = float(np.sum(change * truth) / np.sum(truth * truth)) if np.abs(truth).mean() >= 1 else None
        passed = error <= 3 and (projection is None or .75 <= projection <= 1.25)
        if recorded is not None and (error != recorded[region]["mae"] or projection != recorded[region]["projection"]):
            raise ValueError(f"Regional score disagrees: {region}")
        by_region[region] = {"mae": error, "projection": projection, "passed": passed, "available": True}
    return by_region


def run(base, forward, reverse, summary):
    reports = [json.loads((run / "results.json").read_bytes()) for run in (forward, reverse)]
    comparable = deepcopy(reports)
    for run, result in zip((forward, reverse), comparable, strict=True):
        for scene, phases in result["results"].items():
            for phase, entry in phases.items():
                if "native_sha256" in entry:
                    native = run / scene / phase / "native.png"
                    if digest(native) != entry.pop("native_sha256"):
                        raise ValueError(f"Native render hash does not match its receipt: {native}")
    if comparable[0] != comparable[1]:
        raise ValueError("Forward and reverse runs disagree")
    report = reports[0]
    pngs = sorted(path.relative_to(forward) for path in forward.rglob("*.png"))
    if set(pngs) != {path.relative_to(reverse) for path in reverse.rglob("*.png")}:
        raise ValueError("The two orders produced different PNG inventories")
    encoded, profile_time_only = 0, 0
    for name in pngs:
        if digest(forward / name) == digest(reverse / name):
            encoded += 1
            continue
        with Image.open(forward / name) as first, Image.open(reverse / name) as second:
            first_profile, second_profile = (image.info.pop("icc_profile", b"") for image in (first, second))
            if (len(first_profile) < 36 or first_profile == second_profile or
                first_profile[:24] != second_profile[:24] or first_profile[36:] != second_profile[36:] or
                first.info != second.info or first.mode != second.mode):
                raise ValueError(f"Output differs beyond the ICC creation time: {name}")
            np.testing.assert_array_equal(np.asarray(first), np.asarray(second))
        profile_time_only += 1
    for recipe in forward.glob("*/*/search/selected-recipe.json"):
        if digest(recipe) != digest(reverse / recipe.relative_to(forward)):
            raise ValueError(f"Different selected recipe: {recipe}")

    selected_checks, all_candidate_checks = 0, 0
    cases = {}
    for name, original, edited, _, masks, _ in cohort(base):
        initial = original.astype(np.int32)
        expected = np.rint((1 - STRENGTH) * initial + STRENGTH * edited).astype(np.int32)
        cases[name] = {}
        for role, row in report["results"][name].items():
            folder = forward / name / role
            local = json.loads((folder / "search/match-search-report.json").read_bytes())
            data = {"search_status": row["status"], "selected_strength": row.get("selected_strength")}
            if role == "identity":
                output = checked_rgb(folder / "output.png", row["output_sha256"]).astype(np.int32)
                data["identity_exact"] = bool(np.array_equal(output, initial))
                data["changed_pixels"] = int(np.any(output != initial, axis=-1).sum())
                if data["identity_exact"] != row["exact"]:
                    raise ValueError(f"Same-image verification disagrees: {name}")
            else:
                desired = expected if role == "authored" else initial
                alternatives = []
                for entry in local["candidates"]:
                    path = folder / "search" / Path(entry["result"]).name
                    raw = checked_rgb(path, entry["result_sha256"]).astype(np.int32)
                    if raw.shape != initial.shape:
                        raise ValueError("The saved search candidate cannot be measured at the original size")
                    grade = np.rint((1 - STRENGTH) * initial + STRENGTH * raw).astype(np.int32)
                    scores = check_regions(initial, grade, desired, masks)
                    alternatives.append({"strength": entry["strength"], "structure_status": entry["status"],
                                         "passed": all(region["passed"] for region in scores.values())})
                    all_candidate_checks += 1
                    if entry["strength"] == row.get("selected_strength"):
                        saved = checked_rgb(folder / "output.png", row["output_sha256"])
                        np.testing.assert_array_equal(saved, grade)
                data["alternatives"] = alternatives
                if "output_sha256" in row:
                    frame = checked_rgb(folder / "output.png", row["output_sha256"]).astype(np.int32)
                    data["scores"] = check_regions(initial, frame, desired, masks, row["scores"])
                    data["passed"] = all(region["passed"] for region in data["scores"].values())
                    data["output_sha256"] = row["output_sha256"]
                    data["recipe_sha256"] = row["recipe_sha256"]
                    if data["passed"] != row["passed"]:
                        raise ValueError(f"Selected recipe gate disagrees with the independent check: {name}/{role}")
                    selected_checks += len(data["scores"])
            cases[name][role] = data

    identity = {key: report[key] for key in ("upstream_commit", "upstream_blobs", "script_sha256", "protocol_sha256",
                                            "baseline", "strength", "old_archive_sha256", "board_sha256", "complete_pass")}
    verification = {"pngs_byte_identical": encoded, "pngs_with_icc_time_only_difference": profile_time_only,
                    "recalculated_selected_regions": selected_checks,
                    "scored_already_saved_alternatives": all_candidate_checks,
                    "same_scores_and_final_output_hashes_in_both_orders": True,
                    "result_hashes": [digest(run / "results.json") for run in (forward, reverse)]}
    json_to(summary, {**identity, "verifier_sha256": digest(Path(__file__)), "verification": verification, "cases": cases})
    print(json.dumps(verification, sort_keys=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "forward", "reverse", "summary"):
        parser.add_argument(field, type=Path)
    run(**vars(parser.parse_args()))
