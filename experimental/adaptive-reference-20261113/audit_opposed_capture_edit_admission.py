"""Verify matched lighting and editing cues before using them for training."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import cohorts, overlap
from probe_multilum_gray_probe import valid
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import digest, json_to


MIT = "mit-raw-crossed-opposed"
GROS = "gros-capture-opposed"
PREVIOUS = "global-warm-light-look-overlap-a"
PROTOCOL = Path(__file__).with_name("opposed-capture-edit-admission-protocol.md")
ARCHIVES = {
    MIT: {
        "develop": ("mit-raw-crossed-opposed-prepared-a/sources.json",
                    "8d6c991507df4220cf7aac5dd57d0999aec50fac39aaecc085ad8e585b2aea88"),
        "workbench": ("mit-raw-crossed-opposed-run-a/results.json",
                      "4df4307179f3f57fa76b352290d4e05feb7b1d7ef8857549431d232d11567261"),
        "pairs": {"copyroom": ("copyroom-0", "copyroom-4"), "living": ("living-0", "living-4")},
    },
    GROS: {
        "develop": ("gros-capture-opposed-prepare-a/sources.json",
                    "cc762b0e804814baa95ccba8332223bc1f740f91904a37dabc4d4d818a877675"),
        "workbench": ("gros-capture-opposed-run-a/results.json",
                      "7fa090ae9a7e15caf888621c95af7be07537a6ceb2e4f477e567ef26df7ea245"),
        "pairs": {person: (f"{person}-cold", f"{person}-warm") for person in ("p2", "p3", "p4")},
    },
}


def read_bound(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Changed archive: {path}")
    return json.loads(path.read_bytes())


def read_rgb(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Changed photograph: {path}")
    with Image.open(path) as image:
        if image.mode != "RGB" or image.format != "PNG":
            raise ValueError(f"Expected a decoded RGB PNG: {path}")
        return np.array(image, dtype=np.int16)


def measure(first, second, edited_first, edited_second, registered):
    first_valid = valid(first) & valid(edited_first)
    second_valid = valid(second) & valid(edited_second)
    if registered:
        common = first_valid & second_valid
        first_valid = second_valid = common
    support = [float(mask.mean()) for mask in (first_valid, second_valid)]
    if not first_valid.any() or not second_valid.any():
        return {"mode": "pixel" if registered else "regional", "coverage": support,
                "checks": {"coverage": False, "signal": False, "direction": False, "amplitude": False},
                "passes": False, "pixel_admitted": False}
    start = first[first_valid]
    end = second[second_valid]
    if registered:
        light = np.median(end - start, axis=0)
    else:
        light = np.median(end, axis=0) - np.median(start, axis=0)
    edit = np.median(edited_first[first_valid] - start, axis=0)
    light_length, edit_length = map(float, (np.linalg.norm(light), np.linalg.norm(edit)))
    cosine = float(light @ edit / (light_length * edit_length)) if light_length and edit_length else None
    ratio = edit_length / light_length if light_length else None
    light_signal, edit_signal = float(np.abs(light).mean()), float(np.abs(edit).mean())
    checks = {"coverage": min(support) >= .8, "signal": min(light_signal, edit_signal) >= 3,
              "direction": cosine is not None and cosine >= .90,
              "amplitude": ratio is not None and .75 <= ratio <= 1.25}
    same_direction_capture_scale = ([ratio / 1.25, ratio / .75] if checks["direction"] and ratio is not None else None)
    return {"mode": "pixel" if registered else "regional", "coverage": support,
            "sample_count": [int(first_valid.sum()), int(second_valid.sum())],
            "lamp_rgb8": light.tolist(), "edit_rgb8": edit.tolist(), "cosine": cosine,
            "ratio": ratio, "mean_abs_channel": [light_signal, edit_signal],
            "camera_change_scale_for_amplitude": same_direction_capture_scale,
            "checks": checks, "passes": all(checks.values()),
            "pixel_admitted": registered and all(checks.values())}


def negative_and_positive_controls(base):
    path = base / PREVIOUS
    prior = read_bound(path / "admission.json", "1cdf1856636e8285434e657623f785997eff220f217b5bbb15341ce37720439e")
    prior_captures = cohorts(base)
    records = {}
    for family in ("mit", "gros", "beyond_rgb"):
        row = prior[family]
        region = row["selection_zone"] or "wall_left"
        images = [read_rgb(path / "inputs" / family / f"{role}.png", row["inputs"][role])
                  for role in ("base-off", "captured-off", "base-on", "captured-on")]
        mask = prior_captures[family][1][region]
        cropped = [frame[mask].reshape(-1, 1, 3) for frame in images]
        old_result = overlap(*cropped)
        expected = row["rows"][region][row["chosen"]]
        very_close = all(np.isclose(old_result[key], expected[key]) for key in ("direction", "ratio", "coverage"))
        if not very_close or old_result["passed"] != expected["passed"]:
            raise ValueError(f"Failed prior control: {family}")
        records[family] = {"archived": old_result, "verified_by_current_rule": measure(*cropped, True)}
    return records


def family_rows(base, family, settings, reverse):
    dev_path, dev_sha = settings["develop"]
    wb_path, wb_sha = settings["workbench"]
    manifest = read_bound(base / dev_path, dev_sha)
    workbench = read_bound(base / wb_path, wb_sha)
    if manifest != workbench.get("sources", workbench.get("source")):
        raise ValueError(f"Mixed reference archives: {family}")
    geometry = (workbench["lighting"]["lighting"] if family == MIT else workbench["capture_checks"])
    bounds = workbench["regions"]
    prepared = (base / dev_path).parent
    pairs = list(settings["pairs"].items())
    rows = {}
    for scene, names in pairs[::-1] if reverse else pairs:
        frames = {name: {phase: read_rgb(prepared / f"{name}-{phase}.png", item["sha256"])
                         for phase, item in manifest["images"][name]["images"].items()} for name in names}
        if not all(step["admitted"] for name in names for step in manifest["images"][name]["alignment"].values()):
            raise ValueError(f"Within-capture edit registration failed: {scene}")
        boundaries = {name: bounds[scene] if family == MIT else bounds[name] for name in names}
        masks = {name: areas_for(frames[name]["off"], boundaries[name]) for name in names}
        registered = bool(geometry[scene]["registered"])
        for first, second in (names, names[::-1]):
            for region in boundaries[first]:
                aligned = registered and boundaries[first][region] == boundaries[second][region]
                for phase in ("warm", "cool"):
                    pixels = [frames[name][state][masks[name][region]] for name, state in
                              ((first, "off"), (second, "off"), (first, phase), (second, phase))]
                    key = f"{first}-to-{second}/{region}/{phase}"
                    rows[key] = measure(*pixels, aligned)
    return dict(sorted(rows.items()))


def run(base, output, reverse):
    started = monotonic()
    controls = negative_and_positive_controls(base)
    keys = list(ARCHIVES)
    rows = {key: family_rows(base, key, ARCHIVES[key], reverse)
            for key in (keys[::-1] if reverse else keys)}
    if sum(len(group) for group in rows.values()) != 52:
        raise ValueError("Unexpected size of the frozen comparison matrix")
    result = {"protocol": digest(PROTOCOL), "controls": controls, "comparisons": dict(sorted(rows.items()))}
    output.mkdir()
    json_to(output / "results.json", result)
    print(f"Checked 52 conditions in {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
