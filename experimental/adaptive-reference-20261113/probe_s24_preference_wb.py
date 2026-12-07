"""Compare ordinary reference inference and known WB replay on fixed S24 raw pixels."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from time import monotonic
import json
import sys

import cv2
import numpy as np
from PIL import Image

from probe_jianying_course_paired import digest, request, serving


COURSE = "ef945360b13f17ba465cf646a68210cfd7c93844"
TARGET = "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2"
PROTOCOL = Path(__file__).resolve().parents[2] / "docs/research/2026-12-07-s24-preference-wb.md"
FIXTURE = "s24-wb-preference-20261207"
ROLES = {"neutral": "gt_illum", "camera": "cam_illum", "preference": "pref_illum"}
COHORT = {
    "img_0004": ("cb1dc02133b45f27018da8b6806249965e338bcc1c9dbdd8e81b2bef077d2560",
                 "s24-mixed-light-index-v1/img_0004.json",
                 "3327e08943e99032c768088deb377637cf1f22a392182ec1f99e5250d28563e7"),
    "img_0007": ("87f071ed7a484f3f6f8b8e423ae4681d083443aa492ddddd297221ddd54814c0",
                 "s24-calibrated-pilot-assets-v1/img_0007/data.json",
                 "a2a4917ef257a5e2b280b4fdf73bd72c4b30a2f5af763642a84a9ba5d72eead5"),
    "img_0027": ("cd49d9ea602e8d0bd9b5156e30997e66eabd8774ecb6ebfe500f7b16e2439f2e",
                 "s24-calibrated-pilot-assets-v1/img_0027/data.json",
                 "5314edeb5ef9e64d953510f8266ee309690cc367564b3507cbd8f745b3cbd29a"),
}
JOBS = (("portrait", "img_0004"), ("portrait", "img_0007"), ("portrait", "img_0027"),
        ("s24", "img_0007"), ("s24", "img_0027"))


def render_capture(base, name, code):
    raw_sha, metadata_name, metadata_sha = COHORT[name]
    path = base / FIXTURE / f"{name}.png"
    metadata = base / metadata_name
    if digest(path) != raw_sha or digest(metadata) != metadata_sha:
        raise ValueError(f"Fixed source identity changed: {name}.")
    spec = json.loads(metadata.read_bytes())
    raw = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.dtype != np.uint16 or raw.ndim != 3 or raw.shape[-1] != 3 or spec["orientation"] != 1:
        raise ValueError(f"Expected landscape 16-bit three-channel RAW data: {name}.")
    height, width = raw.shape[:2]
    factor = 768 / max(height, width)
    rgb = cv2.resize(raw[..., ::-1].astype(np.float32) / 65535,
                     (round(width * factor), round(height * factor)), interpolation=cv2.INTER_AREA)
    ccm = np.asarray(spec["ccm"], dtype=np.float64).T
    illuminants = {role: np.asarray(spec[field], dtype=np.float64) for role, field in ROLES.items()}
    if ccm.shape != (3, 3) or not np.isfinite(ccm).all() or any(
            value.shape != (3,) or not np.isfinite(value).all() or (value <= 0).any()
            for value in illuminants.values()):
        raise ValueError(f"Malformed color calibration for {name}.")
    gain = {role: value[1] / value for role, value in illuminants.items()}
    neutral = (rgb * gain["neutral"]) @ ccm
    level = np.quantile(np.maximum(neutral, 0), .98)
    if level <= 0:
        raise ValueError(f"No signal in neutral RAW: {name}.")
    exposure = .60 / level
    views = {role: code(((rgb * gain[role]) @ ccm) * exposure) for role in ROLES}
    true_matrix = np.linalg.solve(ccm, np.diag(gain["preference"] / gain["neutral"]) @ ccm)
    diff = views["camera"].astype(np.int16) - views["preference"].astype(np.int16)
    evidence = {"raw_sha256": raw_sha, "metadata_sha256": metadata_sha, "exposure": exposure,
                "relative_camera_gains": {role: value.tolist() for role, value in gain.items()},
                "published_matrix_transposed": ccm.tolist(),
                "camera_vs_preference_mae": float(np.abs(diff).mean()),
                "camera_vs_preference_max": int(np.max(np.abs(diff))),
                "camera_vs_preference_fraction_pixels_within_two_codes": float(np.mean((np.abs(diff) <= 2).all(axis=-1)))}
    return views, true_matrix, evidence


def fit_pair(neutral, preferred, linearize):
    selected = ((neutral > 7) & (neutral < 247) & (preferred > 7) & (preferred < 247)).all(axis=-1)
    source = linearize(neutral[selected][::4].astype(np.float64) / 255)
    answer = linearize(preferred[selected][::4].astype(np.float64) / 255)
    if len(source) < 128:
        raise ValueError("Insufficient unclipped reference color pairs.")
    matrix, _, rank, _ = np.linalg.lstsq(source, answer, rcond=None)
    if rank != 3:
        raise ValueError("The paired observations do not span RGB.")
    return matrix, len(source)


def metrics(original, expected, off, on, mask):
    initial, desired, base, effect = (frame[mask].astype(np.int16) for frame in (original, expected, off, on))
    change = (desired - initial).astype(np.float64)
    actual = (effect - base).astype(np.float64)
    energy = np.square(change).sum()
    projection = float(np.sum(actual * change) / energy) if energy > 0 else None
    strength = float(np.abs(change).mean())
    error = float(np.abs(actual - change).mean())
    return {"on_vs_truth_mae": float(np.abs(effect - desired).mean()),
            "neutral_vs_target_mae": float(np.abs(base - initial).mean()),
            "increment_mae": error, "expected_mae": strength, "projection": projection,
            "passed": None if strength < 3 else bool(projection is not None and .75 <= projection <= 1.25 and error <= 3)}


def score(original, expected, regular, replay, zones):
    return {
        zone: {"ordinary": metrics(original, expected, regular["neutral"], regular["preference"], mask),
               "known_pair": metrics(original, expected, original, replay, mask),
               "camera_vs_neutral_output_mae": float(np.abs(
                   regular["camera"][mask].astype(np.int16) - regular["neutral"][mask]).mean())}
        for zone, mask in zones.items()
    }


def run(base, course, out, reverse):
    begin = monotonic()
    if check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip() != COURSE:
        raise ValueError("The tested course version changed.")
    portrait = base / "jianying-native-cross-scene-20261207/target-original.png"
    if digest(portrait) != TARGET:
        raise ValueError("The fixed portrait target changed.")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    import spatial_workbench as app
    from probe_cic33_mixed_light_portrait import RESULT_AREAS, export
    from probe_cl3an_real_light_global_fit import encode, linearize
    from probe_target_mirror_chroma import panel

    if not Path(app.__file__).resolve().is_relative_to(course.resolve()):
        raise RuntimeError("The app was not imported from the course build.")
    cv2.setNumThreads(1)
    out.mkdir()
    to_code = lambda value: np.rint(encode(value) * 255).astype(np.uint8)
    rendered = {name: render_capture(base, name, to_code) for name in COHORT}
    refs = {}
    for name, (views, _, _) in rendered.items():
        for role, frame in views.items():
            path = out / f"reference-{name}-{role}.png"
            Image.fromarray(frame).save(path)
            refs[name, role] = path

    targets = {"portrait": portrait, "s24": refs["img_0004", "neutral"]}
    arms = {pair: {} for pair in JOBS}
    server = app.make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    requests = [(target, donor, role) for target, donor in JOBS for role in ROLES]
    if reverse:
        requests.reverse()
    originals = {}
    with serving(server):
        target_ids = {name: request(server, "/api/media", path.read_bytes(), path.name)["id"]
                      for name, path in targets.items()}
        for name, asset in target_ids.items():
            originals[name] = export(server, asset, asset, out / f"identical-{name}.png")
            with Image.open(targets[name]) as image:
                np.testing.assert_array_equal(originals[name], np.asarray(image.convert("RGB")))
        reference_ids = {key: request(server, "/api/media", path.read_bytes(), path.name)["id"]
                         for key, path in refs.items()}
        for target, donor, role in requests:
            name = f"target-{target}-{donor}-{role}.png"
            arms[target, donor][role] = export(server, target_ids[target], reference_ids[donor, role], out / name)

    def reapply(frame, matrix):
        encoded = encode(linearize(frame.astype(np.float64) / 255) @ matrix)
        return np.rint(frame * .2 + encoded * 255 * .8).astype(np.uint8)

    cases, pictures = {}, {}
    for target, donor in JOBS:
        label = f"{target}-{donor}"
        original = originals[target]
        frames, physical, _ = rendered[donor]
        fit, support = fit_pair(frames["neutral"], frames["preference"], linearize)
        known = reapply(original, physical)
        replay = reapply(original, fit)
        Image.fromarray(known).save(out / f"expected-{label}.png")
        Image.fromarray(replay).save(out / f"paired-{label}.png")
        luma = original @ np.array((.2126, .7152, .0722))
        zones = {"whole": np.ones(original.shape[:2], dtype=bool),
                 "pale": (np.ptp(original, axis=-1) <= 22) & (luma >= 95) & (luma <= 220)}
        if target == "portrait":
            for region, (left, top, right, bottom) in RESULT_AREAS.items():
                mask = np.zeros(original.shape[:2], dtype=bool)
                mask[top:bottom, left:right] = True
                zones[region] = mask
        if any(mask.sum() < 128 for mask in zones.values()):
            raise ValueError(f"Not enough scoring pixels in {label}.")
        values = arms[target, donor]
        cases[label] = {"fitted_matrix": fit.tolist(), "exact_matrix": physical.tolist(), "pair_pixels": support,
                        "regions": score(original, known, values, replay, zones)}
        pictures[label] = {"target": original, "camera-only ref": values["camera"],
                           "preferred ref": values["preference"], "paired replay": replay, "expected": known}
    panel(out / "comparison.png", pictures)
    protocol = PROTOCOL.read_text(encoding="utf-8").split("\n## 实验结果", 1)[0].strip()
    report = {"course": COURSE, "protocol_sha256": sha256(protocol.encode()).hexdigest(),
              "sources": {name: values[2] for name, values in rendered.items()}, "cases": cases,
              "artifacts": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    (out / "evidence.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                       encoding="utf-8")
    elapsed = monotonic() - begin
    print(f"Five comparisons and paired replays finished in {elapsed:.2f} seconds.", flush=True)
    if elapsed > 180:
        raise TimeoutError("Full run exceeded the 180-second budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "course", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
