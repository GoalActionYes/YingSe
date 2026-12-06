"""Audit which known author colors existing ordinary-input exports can express."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

from probe_authored_portrait_axis_limits import GOLD, MANIFESTS, REPID, checked_record, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_lutbench_shared_look_coverage import measure
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


ARCHIVES = {
    "canon": ("canon-authored-cross-scene-20261204-a", "evidence.json",
              "a061c5e2883060eecd13d1173cd06109b43bc0648d24d2a492e343f9cdcb4d65"),
    "photo": ("photo-room-match-20261206-a", "predictions.json",
              "5105d5db544ad88c52e7472ae071d551afe7dc2315bd3c11ace10deeca5198c2"),
    "dlut": ("d-lut-author-joint-density-20261206-a", "predictions.json",
             "e8a270ec3705b538d0383af9e8e9689d8b9678080971a69b964aae32103a9f74"),
    "region": ("region-neutral-offset-20261206-a", "predictions.json",
               "5e61528fdb08bdf707f47e98480d27d690ddd1a789fc311d9b7bed83bd5af5b9"),
}
PHASES = ("unchanged", "authored")


def read_archive(base, role):
    directory, filename, identity = ARCHIVES[role]
    path = base / directory
    return path, checked_json(path / filename, identity)


def baseline_stable(base, name):
    kind, target = name.split("-")
    if kind == "gold":
        donor = "statue" if target == "home" else "home"
        dataset, roles = GOLD, (f"{donor}-off", f"{donor}-on")
        receipt = checked_record(base, "gold_exports")
    else:
        dataset, roles = REPID, ("original", "plus25")
        receipt = checked_record(base, "repid_exports")["workbenches"]
    directory = base / dataset / "stable" / "cases" / target
    return {phase: checked_rgb(directory / f"{key}.png", receipt["stable"]["outputs"][target][key]["output"])
            for phase, key in zip(PHASES, roles, strict=True)}


def archive_outputs(base, name, original, reference, baseline, archives):
    outputs = {"1.3": baseline_stable(base, name), "13": baseline,
               "13-half": {phase: finish_spatial(original, img, .5) for phase, img in baseline.items()},
               "unchanged": dict.fromkeys(PHASES, original)}
    folder, canon = archives["canon"]
    if canon["manifests"] != {key: list(row) for key, row in MANIFESTS.items()} or canon["strength"] != STRENGTH:
        raise ValueError("CanonCGT archive uses a different input cohort")
    outputs["CanonCGT"] = {phase: checked_rgb(folder / f"{name}-{phase}-CanonCGT.png",
                                             canon["cases"][name][phase]["png_sha256"]["CanonCGT"])
                          for phase in PHASES}
    folder, photo = archives["photo"]
    np.testing.assert_array_equal(checked_rgb(folder / name / "target.png", photo[name]["target"]), original)
    for phase in PHASES:
        saved = photo[name]["states"][phase]["reference"]
        np.testing.assert_array_equal(checked_rgb(folder / name / phase / "reference.png", saved), reference[phase])
    for method in ("photo-room", "curves-and-sat"):
        outputs[method] = {phase: checked_rgb(folder / name / phase / f"{method}.png",
                                              photo[name]["states"][phase]["finishes"][method]["png"])
                           for phase in PHASES}
    folder, region = archives["region"]
    for method in ("pooled", "regional"):
        outputs[method] = {phase: checked_rgb(folder / f"{name}-{phase}-{method}.png",
                                              region[name][phase]["outputs"][method]) for phase in PHASES}
    for image in (frame for row in outputs.values() for frame in row.values()):
        if image.shape != original.shape:
            raise ValueError("Ordinary-input image dimensions changed")
    return outputs


def optional_dlut(name, reference, archive, shape):
    folder, record = archive
    if name not in record:
        return {}
    outputs = {}
    for phase in PHASES:
        row = record[name]["states"][phase]
        if row["status"] != "done" or row["reference_rgb_sha256"] != sha256(reference[phase].tobytes()).hexdigest():
            raise ValueError("D-LUT archive is incomplete or used a different reference")
        outputs[phase] = checked_rgb(folder / name / f"{phase}.png", row["png"])
        if outputs[phase].shape != shape:
            raise ValueError("D-LUT output dimensions changed")
    return {"D-LUT": outputs}


def score(frames, original, expected, regions):
    phases = {"off": (frames[0], original, None), "on": (frames[1], expected, None),
              "change": (frames[1], expected, frames[0])}
    readings = {key: {area: measure(frame, original, truth, mask, before)
                      for area, mask in regions.items()} for key, (frame, truth, before) in phases.items()}
    gates = {key: passed_image(rows) for key, rows in readings.items()}
    return {"passed": {**gates, "joint": all(gates.values())}, "regions": readings}


def best_pixels(stack, truth):
    error = np.abs(stack.astype(np.int16) - truth[None]).sum(axis=(1, 4))
    selected = np.argmin(error, axis=0)
    result = np.take_along_axis(stack, selected[None, None, ..., None], axis=0)[0]
    counts = np.bincount(selected.ravel(), minlength=len(stack))
    return result, counts


def interval(stack, truth, areas):
    lower, upper = stack.min(axis=0).astype(np.int16), stack.max(axis=0).astype(np.int16)
    wanted = truth[1] - truth[0]
    achievable_change = np.clip(wanted, lower[1] - upper[0], upper[1] - lower[0])
    closest = np.clip(truth, lower, upper)
    distance = {"off": np.abs(closest[0] - truth[0]), "on": np.abs(closest[1] - truth[1]),
                "change": np.abs(achievable_change - wanted)}
    result = {phase: {name: float(field[mask].mean()) if mask.sum() >= 64 else None
                      for name, mask in areas.items()} for phase, field in distance.items()}
    return closest.astype(np.uint8), result


def audit_pool(out, prefix, frames, original, expected, masks):
    ordered = sorted(frames)
    packed = np.array([[frames[mode][phase] for phase in PHASES] for mode in ordered])
    truth = np.stack((original, expected)).astype(np.int16)
    reports = {mode: score(row, original, expected, masks) for mode, row in zip(ordered, packed, strict=True)}
    selected, counts = best_pixels(packed, truth)
    most = score(selected, original, expected, masks)
    nearest, lower_bound = interval(packed, truth, masks)
    off_on_max = {
        key: max(row["mae"] for variation in ("off", "on", "change") for row in report["regions"][variation].values()
                 if row["available"]) for key, report in reports.items()
    }
    best = min(ordered, key=off_on_max.__getitem__)
    derived = {"per-pixel": selected, "interval-bound": nearest}
    artifacts = {mode: {phase: save(out / f"{prefix}-{mode}-{phase}.png", image)
                        for phase, image in zip(PHASES, frames, strict=True)} for mode, frames in derived.items()}
    return {"methods": reports, "smallest_worst_region": best, "per_pixel": most,
            "pixel_method_counts": dict(zip(ordered, counts.tolist(), strict=True)),
            "interval_mae_lower_bound": lower_bound, "derived": artifacts}, (frames[best], selected, nearest)


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    archives = {role: read_archive(base, role) for role in ARCHIVES}
    references = dict(reference_pairs(base))
    results, boards = {}, {}
    for name, original, edited, baseline, masks, known in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        expected = finish_spatial(original, edited, STRENGTH)
        frames = archive_outputs(base, name, original, references[name], baseline, archives)
        report, display = audit_pool(out, name, frames, original, expected, masks)
        extra = optional_dlut(name, references[name], archives["dlut"], original.shape)
        supplemented = audit_pool(out, f"{name}-plus-dlut", {**frames, **extra},
                                  original, expected, masks)[0] if extra else None
        results[name] = {"common": report, "supplemented": supplemented,
                         "known_pair": score((original, known), original, expected, masks)}
        best, selected, nearest = display
        for i, phase in enumerate(PHASES):
            boards[f"{name} {phase}"] = {
                "13": baseline[phase], "best single": best[phase], "pixel pick": selected[i],
                "channel range": nearest[i], "desired": (original, expected)[i],
            }
    json_to(out / "evidence.json", {"cases": results, "archives": ARCHIVES, "strength": STRENGTH,
                                   "compare_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
