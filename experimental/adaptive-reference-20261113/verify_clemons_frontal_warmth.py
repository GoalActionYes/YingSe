"""Audit the fixed edit, export hashes and region results from disk."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from zlib import crc32

import numpy as np
from PIL import Image


WEIGHTS = np.array([2126, 7152, 722], dtype=np.int32)
BOUNDS = Path(__file__).with_name("gros-local-editor-cross-regions.json")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fingerprint(root):
    return {path.relative_to(root).as_posix(): digest(path) for path in root.rglob("*")
            if path.is_file() and "session" not in path.relative_to(root).parts}


def rgb(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Image hash changed: {path}")
    with Image.open(path) as im:
        assert im.mode == "RGB" and im.format == "PNG" and im.n_frames == 1
        return np.asarray(im, dtype=np.int32)


def linear_rgb(pixels):
    x = pixels / 255.
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def mild_warmth(pixels):
    linear = linear_rgb(pixels)
    linear[..., 2] *= .907896471825135
    srgb = np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055)
    return np.rint(255 * srgb).astype(np.int32)


def project_color(pixel_diff):
    y = (pixel_diff @ WEIGHTS) / 10000.
    return pixel_diff[..., (0, 2)] - y[..., None]


def strength_mix(original):
    warm = mild_warmth(original)
    return (np.rint((original.astype(np.float32) / 255 * .2 + warm.astype(np.float32) / 255 * .8) * 255)
            .astype(np.int32))


def crop(pixels, target, zone, bounds):
    h, w = pixels.shape[:2]
    if target == "linus":
        assert zone == "cheek"
        x0, y0, x1, y1 = [round(v * d) for v, d in zip((.52,.48,.58,.54), (w,h,w,h))]
    else:
        specs = bounds["screen"] | {k: v for k, v in bounds["3"].items() if k.startswith("cheek_")}
        x0, y0, x1, y1 = [(i * d + n - 1) // n for i, d, n in zip(specs[zone], (w,h,w,h), (384,256,384,256))]
    return pixels[y0:y1, x0:x1]


def verify_zone(frames, target, name, zone, rows, bounds):
    original = crop(target, name, zone, bounds)
    expected = strength_mix(original)
    wanted = project_color(expected - original)
    value = float(np.abs(wanted).mean())
    crops = {key: {state: crop(image, name, zone, bounds) for state, image in pair.items()}
             for key, pair in frames.items()}
    for state, evidence in rows["styles"].items():
        plain, colored = crops[state]["off"], crops[state]["on"]
        actual = project_color(colored - plain)
        np.testing.assert_allclose(np.abs(actual - wanted).mean(), evidence["chroma_response_mae"], atol=1e-9, rtol=0)
        np.testing.assert_allclose(value, evidence["expected_chroma_mae"], atol=1e-9, rtol=0)
        if value >= 1.:
            expected_score = np.vdot(actual, wanted) / np.vdot(wanted, wanted)
            np.testing.assert_allclose(expected_score, evidence["projection"], atol=1e-9, rtol=0)
        else:
            assert evidence["projection"] is None
        np.testing.assert_allclose(np.abs(plain - original).mean(), rows["drift_rgb"][state], atol=1e-9, rtol=0)
    for a, b in combinations(rows["styles"], 2):
        delta = crops[b]["off"] - crops[a]["off"]
        old = rows["capture"][f"{a}/{b}"]
        np.testing.assert_allclose(np.abs(project_color(delta)).mean(), old["chroma"], atol=1e-9, rtol=0)
        np.testing.assert_allclose(np.abs(delta).mean(), old["rgb"], atol=1e-9, rtol=0)
        np.testing.assert_allclose(np.abs(delta @ WEIGHTS).mean() / 10000, old["luma"], atol=1e-9, rtol=0)
    projected = [style["projection"] for style in rows["styles"].values() if style["projection"] is not None]
    diagnostic = rows["diagnostic"]
    samples = np.stack([image for pair in crops.values() for image in pair.values()])
    common = np.all((samples >= 16) & (samples <= 239), axis=(0, 3))
    np.testing.assert_allclose(common.mean(), diagnostic["common"], rtol=0, atol=1e-12)
    supplemental = diagnostic["readout"]
    if common.mean() >= .5:
        changes, rebased = [], []
        for key, pair in crops.items():
            before, after = pair["off"][common], pair["on"][common]
            actual = project_color(after - before)
            changes.append(actual)
            linear = linear_rgb(np.stack((before, after)))
            proportions = linear / linear.sum(axis=-1, keepdims=True)
            ratio = proportions[..., 0] - proportions[..., 2]
            np.testing.assert_allclose(np.median(ratio[1] - ratio[0]), supplemental["signed_linear_rb"][key],
                                       rtol=0, atol=1e-7)
            expected_rebased = project_color(strength_mix(before) - before)
            check = supplemental["rebased"][key]
            if np.abs(expected_rebased).mean() >= 1.:
                score = np.vdot(actual, expected_rebased) / np.vdot(expected_rebased, expected_rebased)
                np.testing.assert_allclose(score, check["projection"], rtol=0, atol=1e-9)
                rebased.append(float(score))
            else:
                assert check["projection"] is None
        span = max(float(np.abs(first - second).mean()) for first, second in combinations(changes, 2))
        np.testing.assert_allclose(span, supplemental["on_off_chroma_span"], rtol=0, atol=1e-9)
        notes = dict(on_off_span=span, common=float(common.mean()), relative_min=min(rebased, default=None),
                     relative_max=max(rebased, default=None), relative_supported=len(rebased),
                     signed_linear_rb=supplemental["signed_linear_rb"])
    else:
        assert supplemental is None
        notes = dict(on_off_span=None, common=float(common.mean()))
    return dict(min_projection=min(projected, default=None), max_projection=max(projected, default=None),
                supported=len(projected), styles_passing=sum(item["passed"] for item in rows["styles"].values()),
                worst_capture_chroma=max(item["chroma"] for item in rows["capture"].values()),
                worst_capture_rgb=max(item["rgb"] for item in rows["capture"].values()),
                worst_unedited_rgb=max(rows["drift_rgb"].values()), passed=rows["passed"], diagnostic=notes)


def verify(base, source, first, second, out):
    manifest = fingerprint(first)
    assert manifest == fingerprint(second) and len(manifest) == 110
    report = json.loads((first / "results.json").read_bytes())
    exports = json.loads((first / "exports.json").read_bytes())
    assert report["exports"] == manifest["exports.json"] and report["strength"] == .8
    for name, field in (("probe_clemons_frontal_warmth.py", "script"), ("clemons-frontal-warmth-protocol.md", "protocol")):
        assert report[field] == digest(Path(__file__).with_name(name))
    intake_path = source / "intake.json"
    assert report["intake"] == digest(intake_path)
    intake = json.loads(intake_path.read_bytes())
    for case, photo in intake["photos"].items():
        data = (source / f"{case}.jpg").read_bytes()
        assert sha256(data).hexdigest() == photo["sha256"] and crc32(data) == photo["crc32"]
        old, edited = (rgb(first / "inputs" / f"{case}-{role}.png", report["inputs"][case][role]) for role in ("off", "on"))
        np.testing.assert_array_equal(mild_warmth(old), edited)
    bounds = json.loads(BOUNDS.read_bytes())
    count = 0
    scores = {}
    for name, cases in report["scores"].items():
        path = base / "portrait-white-balance-choice-a/inputs" / f"{name}.png"
        scores[name] = {}
        for group, study in cases.items():
            scores[name][group] = {}
            for version, zones in study.items():
                record = exports[version]
                identity = record["targets"][name]
                target = rgb(path, identity)
                same = rgb(first / version / f"identity-{identity}.png", record["identities"][identity])
                np.testing.assert_array_equal(same, target)
                frames = {}
                for capture in sorted(next(iter(zones.values()))["styles"]):
                    frames[capture] = {}
                    for state in ("off", "on"):
                        key = f"{capture}-{state}"
                        row = record["outputs"][name][key]
                        assert row["reference"] == report["inputs"][capture][state]
                        frames[capture][state] = rgb(first / version / "cases" / name / f"{key}.png", row["output"])
                        count += 1
                scores[name][group][version] = {zone: verify_zone(frames, target, name, zone, rows, bounds)
                                                for zone, rows in zones.items()}
    assert count == 80
    evidence = dict(scope="Development only", files=len(manifest), exports=count, result_sha256=manifest["results.json"],
                    script=report["script"], protocol=report["protocol"], verifier=digest(Path(__file__)),
                    intake=intake, scores=scores)
    with out.open("x", encoding="utf-8") as file:
        file.write(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(dict(identical_files=len(manifest), exports=count, capture_pairs_verified=200,
                          warmth_states_checked=100)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "first", "second", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.base, args.source, args.first, args.second, args.out)
