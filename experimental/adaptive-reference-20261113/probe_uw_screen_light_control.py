"""Build and replay a matched warm-light control from published real input frames."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from audit_opposed_capture_edit_admission import measure
from probe_commons_authored_portrait_replay import admit
from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts, score
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_target_mirror_chroma import STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, research13, stable,
)
from spatial_render import finish_spatial


PAGE = "https://grail.cs.washington.edu/projects/Light_Stage_on_Every_Desk/"
PROTOCOL = Path(__file__).with_name("uw-screen-light-control-protocol.md")
FILES = {
    "zoom_video1": "b1bd362895234c58e3c2a36033ce54a17a48f9f98d49fee59cb8f2cb14a30139",
    "zoom_video2": "fc6f79a4a50d328b2d73c67b75ea6d2dec8b04a4d3a8de140836bc0fa5dd4713",
}
LAG = (3, 6, 9)
CHEEKS = ((93, 254, 125, 286), (190, 254, 222, 286))
GEOMETRY = ((34, 93, 288, 416), (70, 188, 144, 254), (178, 188, 252, 254),
            (76, 238, 142, 302), (174, 238, 240, 302))
DEADLINE = 300


def crop(frame, box):
    left, top, right, bottom = box
    return frame[top:bottom, left:right]


def read_video(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected publisher video: {path.name}")
    capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    frames, screens = [], []
    fps = capture.get(cv2.CAP_PROP_FPS)
    try:
        while True:
            ok, bgr = capture.read()
            if not ok:
                break
            if bgr.shape != (664, 644, 3) or len(frames) >= 2000:
                raise ValueError("Unexpected video layout or length")
            rgb = cv2.cvtColor(bgr[:, :320], cv2.COLOR_BGR2RGB)
            frames.append(rgb[:480].copy())
            average = rgb[486:662, 2:318].mean(axis=(0, 1))
            screens.append(float(average[0] - average[2]))
    finally:
        capture.release()
    if not 29 <= fps <= 31 or len(frames) < 700:
        raise ValueError(f"Incomplete publisher video: {path.name}")
    return frames, np.asarray(screens), fps


def scan(frames, screens, table, reverse):
    original = [[crop(frame, rect).astype(np.int16) for rect in CHEEKS] for frame in frames]
    edits = [[apply_table(cheek.astype(np.uint8), table).astype(np.int16)
              for cheek in pair] for pair in original]
    counters = {"directed_pairs": 0, "screen_warming": 0, "cheek_signal": 0,
                "both_color_matched": 0, "both_color_and_geometry": 0}
    qualified = []
    for lag in reversed(LAG) if reverse else LAG:
        indices = range(len(frames) - lag)
        for index in reversed(indices) if reverse else indices:
            for before, after in ((index, index + lag), (index + lag, index)):
                counters["directed_pairs"] += 1
                screen_delta = screens[after] - screens[before]
                if screen_delta < 2:
                    continue
                counters["screen_warming"] += 1
                cheeks = [measure(a, b, c, d, True) for a, b, c, d in
                          zip(original[before], original[after], edits[before], edits[after], strict=True)]
                if not all(row["checks"]["signal"] for row in cheeks):
                    continue
                counters["cheek_signal"] += 1
                if not all(row["pixel_admitted"] and row["lamp_rgb8"][0] > row["lamp_rgb8"][2]
                           and row["edit_rgb8"][0] > row["edit_rgb8"][2] for row in cheeks):
                    continue
                counters["both_color_matched"] += 1
                registrations = [admit(crop(frames[before], rect), crop(frames[after], rect))
                                 for rect in GEOMETRY]
                if not all(passed for _, passed in registrations):
                    continue
                counters["both_color_and_geometry"] += 1
                error = sum(np.linalg.norm(np.subtract(row["lamp_rgb8"], row["edit_rgb8"]))
                            for row in cheeks) / len(cheeks)
                qualified.append((error, before, after, {
                    "screen_red_minus_blue_change": float(screen_delta),
                    "cheeks": cheeks, "geometry": [item for item, _ in registrations],
                }))
    if not qualified:
        return counters, None
    error, before, after, details = min(qualified, key=lambda row: row[:3])
    return counters, {"frames": [before, after], "mean_rgb_vector_error": float(error), **details}


def prepare(folder, reference, table):
    frames = {}
    for light, frame in zip(LIGHTS, reference, strict=True):
        frames[f"{light}-off"] = frame
        frames[f"{light}-on"] = apply_table(frame, table)
    photos = {}
    for role, frame in frames.items():
        path = folder / f"{role}.png"
        photos[role] = Picture(path, save(path, frame))
    board = panel(folder / "reference.png", {
        "screen": {"base capture": frames["base-off"], "warmer capture": frames["captured-off"]},
        "digital": {"base edited": frames["base-on"], "warmer edited": frames["captured-on"]},
    })
    return photos, frames, board


def compare(output, names, inputs, target, target_areas, table):
    cases = {name: Case(target[1], inputs[name][0], {}) for name in names}
    exports = {}
    for version, factory in (("1.3", stable), ("13", research13)):
        root = output / version
        root.mkdir()
        with serving(factory(root)) as server:
            exports[version] = export_cases(server, root, cases)
    truth = finish_spatial(target[0], apply_table(target[0], table), STRENGTH)
    report = {}
    for name in sorted(cases):
        predictions = {}
        for version, receipt in exports.items():
            original, picture = target
            root = output / version
            identity = read_export(root / f"identity-{picture.sha256}.png",
                                   receipt["identities"][picture.sha256], original.shape)
            np.testing.assert_array_equal(identity, original)
            files = receipt["outputs"][name]
            predictions[version] = {
                role: read_export(root / "cases" / name / f"{role}.png", files[role]["output"], original.shape)
                for role in ROLES
            }
        predictions["half"] = {role: finish_spatial(target[0], result, .5)
                               for role, result in predictions["13"].items()}
        scores = {version: score(target[0], truth, frames, target_areas)
                  for version, frames in predictions.items()}
        board = panel(output / name / "target-comparison.png", {
            role: {"reference": inputs[name][1][role], "1.3": predictions["1.3"][role],
                   "13": predictions["13"][role], "half": predictions["half"][role],
                   "expected": truth if role.endswith("-on") else target[0]} for role in ROLES
        })
        report[name] = {"scores": scores, "board": board}
    json_to(output / "exports.json", exports)
    return report


def run(base, source, out, reverse):
    started = monotonic()
    cv2.setNumThreads(2)
    torch.set_num_threads(2)
    out.mkdir(exist_ok=False)
    tables, look_metadata, _ = read_tables(base / "openstill-look-intake-source")
    table = tables["golden-hour"]
    names = tuple(reversed(FILES)) if reverse else tuple(FILES)
    report = {"protocol": digest(PROTOCOL), "source_page": PAGE, "look": look_metadata["golden-hour"],
              "sources": {}, "comparisons": {}}
    inputs = {}
    for name in names:
        video = source / f"{name}.mp4"
        frames, screens, fps = read_video(video, FILES[name])
        counts, selected = scan(frames, screens, table, reverse)
        entry = {"source_sha256": FILES[name], "url": f"{PAGE}visuals/{name}.mp4", "fps": fps,
                 "decoded_frames": len(frames), "counts": counts, "selected": selected}
        if selected is not None:
            folder = out / name
            folder.mkdir()
            frame_numbers = selected["frames"]
            photos, rgb, board = prepare(folder, [frames[index] for index in frame_numbers], table)
            inputs[name] = photos, rgb
            entry["reference_board"] = board
            entry["reference_png"] = {role: picture.sha256 for role, picture in photos.items()}
        report["sources"][name] = entry
        print(name, counts, flush=True)
        del frames
        if monotonic() - started > DEADLINE:
            raise TimeoutError("Exceeded video screening budget")
    if inputs:
        _, _, rgb, masks, identities = cohorts(base)["gros"]
        path = out / "target.png"
        target = rgb, Picture(path, save(path, rgb))
        report["target"] = identities["target"]
        report["comparisons"] = compare(out, [name for name in names if name in inputs], inputs, target, masks, table)
    json_to(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
