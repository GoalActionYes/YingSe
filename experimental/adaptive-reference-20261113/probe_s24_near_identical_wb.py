"""Measure shared-reference ambiguity with measured neutral and preferred WB labels."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output
import sys
from time import monotonic

import cv2
import numpy as np
from PIL import Image

from probe_jianying_course_paired import digest, request, serving


COURSE = "ac6469f0d8b686759817fdfadee4974fb98077ac"
TARGET = "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2"
INDEX = "dfc1d65074390f2e2143a6c28bc6a62ddc9dce2660766e60b348c27947bb13a2"
INPUTS = {
    "img_0108": ("a5b89ce74dcd4dc0cfca1d2b0bfe5543b9467c495f762651254d56b9550625da",
                 "3e88d353e8f0957738cbb5370d2da324cb9b709acf35e491dd0914d7bfa4b674"),
    "img_0040": ("36485649b115374ee5dc0b5b29b98312d895b3712038ed0448131b4f345f1ba5",
                 "f222fcfb0c810865b2e4f331de04e335066e3e6b6fc331c590ad206c8c55e8f2"),
}
STR = .8


def prepare(root, name, encode):
    path, metadata = (root / f"{name}.{ext}" for ext in ("png", "json"))
    if [digest(p) for p in (path, metadata)] != list(INPUTS[name]):
        raise ValueError(f"{name} no longer matches the selected sample.")
    spec = json.loads(metadata.read_bytes())
    frame = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if frame is None or frame.dtype != np.uint16 or frame.ndim != 3 or frame.shape[2] != 3 or spec["orientation"] != 6:
        raise ValueError("Expected a three-channel 16 bit source and EXIF orientation 6.")
    h, w = frame.shape[:2]
    factor = 768 / max(h, w)
    rgb = cv2.resize(frame[..., ::-1].astype(np.float32) / 65535, (round(w * factor), round(h * factor)),
                     interpolation=cv2.INTER_AREA)
    rgb = np.rot90(rgb, -1)
    ccm = np.asarray(spec["ccm"], dtype=float).T
    gain = {}
    for role, field in (("camera", "cam_illum"), ("preferred", "pref_illum"), ("neutral", "gt_illum")):
        illumination = np.asarray(spec[field], dtype=float)
        if (illumination <= 0).any():
            raise ValueError("The measured illuminant gains must be positive.")
        gain[role] = illumination[1] / illumination
    neutral = (rgb * gain["neutral"]) @ ccm
    exposure = .60 / np.quantile(np.maximum(neutral, 0), .98)
    if not np.isfinite(exposure):
        raise ValueError("Unusable neutral raw signal.")
    frames = {role: np.rint(255 * encode(((rgb * gain[role]) @ ccm) * exposure)).astype(np.uint8) for role in gain}
    camera, preference = (frames[role].astype(np.int16) for role in ("camera", "preferred"))
    midpoint = np.rint((camera + preference) * .5).astype(np.uint8)
    deviation = np.maximum(np.abs(camera - midpoint), np.abs(preference - midpoint))
    delta = camera - preference
    evidence = {"endpoint_pair_mae": float(np.abs(delta).mean()), "endpoint_pair_peak": int(np.abs(delta).max()),
                "midpoint_max_error": int(deviation.max()),
                "midpoint_pixels_over_two": int(np.any(deviation > 2, axis=2).sum()),
                "pixels": int(camera.shape[0] * camera.shape[1]),
                "color_matrix": ccm.tolist(), "exposure": exposure}
    frames["midpoint"] = midpoint
    transform = np.linalg.solve(ccm, np.diag(gain["preferred"] / gain["neutral"]) @ ccm)
    return frames, transform, evidence


def compare(original, desired, predicted, areas, permit_shared):
    def mae(a, b):
        return float(np.abs(a.astype(np.int16) - b).mean())

    values = {}
    for name, area in areas.items():
        keep, effect = original[area], desired[area]
        lower_bound = mae(keep, effect) / 2
        actual = {label: pixels[area] for label, pixels in predicted.items()}
        to_keep = mae(actual["midpoint"], keep)
        to_preference = mae(actual["midpoint"], effect)
        if to_keep + to_preference + 1e-10 < 2 * lower_bound:
            raise AssertionError("The two distances violate the triangle inequality.")
        values[name] = {"task_gap": 2 * lower_bound, "worst_case_minimum_mae": lower_bound,
                        "joint_tolerance_conflict": permit_shared and lower_bound > 3,
                        "endpoint_outputs_rgb8_mae": mae(actual["camera"], actual["preferred"]),
                        "midpoint_error_to_keep": to_keep, "midpoint_error_to_preference": to_preference}
    return values


def run(base, course, out, reverse):
    start = monotonic()
    root = base / "s24-wb-ambiguity-20261207"
    target = base / "jianying-native-cross-scene-20261207/target-original.png"
    if digest(root / "metadata-screen.json") != INDEX or digest(target) != TARGET:
        raise ValueError("Published selection or fixed portrait identity changed.")
    if check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip() != COURSE:
        raise ValueError("Expected the fixed course build.")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    import spatial_workbench as app
    from probe_cic33_mixed_light_portrait import RESULT_AREAS, export
    from probe_cl3an_real_light_global_fit import encode, linearize
    from probe_target_mirror_chroma import panel

    if not Path(app.__file__).resolve().is_relative_to(course.resolve()):
        raise RuntimeError("The workbench must load from the specified course checkout.")
    cv2.setNumThreads(1)
    out.mkdir()
    order = tuple(sorted(INPUTS, reverse=reverse))
    prepared = {name: prepare(root, name, encode) for name in order}
    fitted, references, targets = {}, {}, {}
    server = app.make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        target_id = request(server, "/api/media", target.read_bytes(), target.name)["id"]
        original = export(server, target_id, target_id, out / "target-identity.png")
        np.testing.assert_array_equal(original, np.asarray(Image.open(target).convert("RGB")))
        for name in order:
            frames, transform, evidence = prepared[name]
            known = encode(linearize(original.astype(float) / 255) @ transform)
            truth = np.rint(original * (1 - STR) + known * STR * 255).astype(np.uint8)
            Image.fromarray(truth).save(out / f"{name}-expected.png")
            actual = {}
            for role in sorted(frames, reverse=reverse):
                source = out / f"{name}-{role}-reference.png"
                Image.fromarray(frames[role]).save(source)
                if role != "neutral":
                    ref_id = request(server, "/api/media", source.read_bytes(), source.name)["id"]
                    actual[role] = export(server, target_id, ref_id, out / f"{name}-{role}-output.png")
            regions = {name: np.s_[top:bottom, left:right] for name, (left, top, right, bottom) in RESULT_AREAS.items()}
            fitted[name] = {"inputs": evidence,
                            "scores": compare(original, truth, actual, regions, evidence["midpoint_max_error"] <= 2)}
            references[name] = {role: frames[role] for role in ("neutral", "camera", "preferred", "midpoint")}
            targets[name] = {"target": original, "common ref output": actual["midpoint"],
                             "keep target": original, "apply look": truth}
            print(name, evidence["midpoint_max_error"], {key: round(val["task_gap"], 2)
                   for key, val in fitted[name]["scores"].items()}, flush=True)
    panel(out / "references.png", dict(sorted(references.items())))
    panel(out / "targets.png", dict(sorted(targets.items())))
    record = {"course": COURSE, "selection": INDEX, "source_hashes": INPUTS, "cases": fitted, "strength": STR,
              "hashes": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    elapsed = monotonic() - start
    print(f"Actual PNG exports completed in {elapsed:.2f} seconds.", flush=True)
    if elapsed > 120:
        raise TimeoutError("The two-minute benchmark budget was exceeded.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "course", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
