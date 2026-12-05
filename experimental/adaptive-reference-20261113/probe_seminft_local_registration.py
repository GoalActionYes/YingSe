"""Test whether residual local motion explains unsupported Synthetic50 colour fits."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

import cv2
import numpy as np

from probe_seminft_shared_frames import (
    ARCHIVE_SHA, fit_registered, geometric_align, prepare, quality,
)
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, save
from probe_warmth_development_workbench import read_export


PROTOCOL = Path(__file__).with_name("seminft-local-registration-protocol.md")
PREVIOUS_SHA = "af5a1290b54dcec94681832ac97a6f8ccde5b89d8d93c5b74d60ddd76e2c8626"


def image_grid(shape):
    y, x = np.indices(shape, dtype=np.float32)
    return np.stack((x, y), axis=-1)


def map_grid(image, positions):
    return cv2.remap(image, positions, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


def gradient_agreement(source, reference, supported):
    gradients = [tuple(np.diff(gray.astype(np.float64), axis=axis) for axis in (0, 1))
                 for gray in (source, reference)]
    valid = (supported[1:] & supported[:-1], supported[:, 1:] & supported[:, :-1])
    a, b = [np.concatenate(tuple(g[mask] for g, mask in zip(grad, valid, strict=True))) for grad in gradients]
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denominator) if denominator else None


def refine(aligned):
    target, reference, overlap = aligned
    a, b = [cv2.cvtColor(view, cv2.COLOR_RGB2GRAY) for view in (target, reference)]
    template = image_grid(a.shape)
    engine = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    forward = engine.calc(a, b, None)
    reverse = engine.calc(b, a, None)
    positions = template + forward
    residual = np.linalg.norm(forward + map_grid(reverse, positions), axis=2)
    distance = np.linalg.norm(forward, axis=2)
    valid = overlap & (map_grid(overlap.astype(np.float32), positions) >= .999)
    valid &= np.isfinite(residual) & np.isfinite(distance) & (residual <= 1) & (distance <= 12)
    corrected = map_grid(reference, positions)
    valid_count = int(valid.sum())
    move = float((distance[valid] >= 1).mean()) if valid_count else 0.
    metadata = dict(paired_pixels=valid_count, retained_fraction=float(valid.mean()), moving_fraction=move,
                    displacement_p95=float(np.quantile(distance[valid], .95)) if valid_count else None,
                    gradient_before=gradient_agreement(a, b, valid),
                    gradient_after=gradient_agreement(a, cv2.cvtColor(corrected, cv2.COLOR_RGB2GRAY), valid))
    return (target, corrected, valid), metadata, forward


def control():
    rng = np.random.default_rng(941)
    source = np.full((360, 480, 3), 81, np.uint8)
    for _ in range(150):
        x, y = map(int, rng.integers([8, 8], [472, 352]))
        color = tuple(map(int, rng.integers(32, 222, 3)))
        cv2.circle(source, (x, y), int(rng.integers(7, 20)), color, -1)
    source = cv2.GaussianBlur(source, (9, 9), 2)
    rgb = np.rint(.90 * source + [12, 14, 18]).astype(np.uint8)
    positions = image_grid(source.shape[:2])
    displacement = 5 * np.sin(positions[..., 1] * 2 * np.pi / source.shape[0])
    displaced = positions.copy()
    displaced[..., 0] -= displacement
    reference = map_grid(rgb, displaced)
    mask = np.ones(source.shape[:2], bool)
    mask[:, :7] = mask[:, -7:] = False
    (_, _, valid), field, forward = refine((source, reference, mask))
    movement = float(np.median(np.hypot(forward[..., 0][valid] - displacement[valid], forward[..., 1][valid])))
    if valid.mean() < .8 or movement > 1 or field["gradient_after"] <= field["gradient_before"] + .10:
        raise ValueError(f"Local registration control not recovered: {field}, {movement}")
    return dict(field, median_displacement_error=movement)


def predict(out, cases, detector, foundation, parent):
    picks, observations = {}, {}
    for name, case in cases.items():
        target = checked_rgb(case.target.path, case.target.sha256)
        donor = case.references["ref"]
        reference = checked_rgb(donor.path, donor.sha256)
        anchor = parent["cases"][name]["prediction"]
        baseline = parent["exports"]["13"]["outputs"][name]["ref"]
        if baseline["reference"] != donor.sha256 or parent["exports"]["13"]["targets"][name] != case.target.sha256:
            raise ValueError(f"Changed ordinary inputs: {name}")
        original_png = read_export(foundation / "13/cases" / name / "ref.png", baseline["output"], target.shape)
        if baseline["analysis"]["method"] == "aligned" or np.array_equal(target, reference):
            aligned, geometry = None, {"reason": "existing aligned or identical"}
        else:
            aligned, geometry = geometric_align(target, reference, detector)
        detail = geometry
        pixels, field = None, None
        if aligned is not None:
            rec, local, _ = refine(aligned)
            field = local
            if local["moving_fraction"] >= .05:
                pixels, detail = fit_registered(target, rec, geometry)
            else:
                detail = dict(geometry, reason="insufficient residual movement")
        output_folder = out / "new" / name
        output_folder.mkdir(parents=True)
        retained = pixels if pixels is not None else original_png
        checksum = save(output_folder / "ref.png", retained)
        picks[name] = dict(output=checksum, applied=pixels is not None, readout=detail)
        observations[name] = dict(previous=anchor["readout"], displacement=field)
    return picks, observations


def run(base, out, reverse):
    started = monotonic()
    if cv2.__version__ != "4.11.0":
        raise ValueError("Expected pinned OpenCV 4.11.0")
    cv2.setNumThreads(1)
    foundation = base / "seminft-shared-frames-20261205-recovered"
    parent = checked_json(foundation / "results.json", PREVIOUS_SHA)
    source = base / "seminft-synthetic50-source-20261205/Synthetic50.zip"
    if digest(source) != ARCHIVE_SHA:
        raise ValueError("Changed source archive")
    fixed = control()
    detector = cv2.SIFT_create(nfeatures=1000, contrastThreshold=.022)
    out.mkdir()
    with ZipFile(source) as archive:
        cases, inputs = prepare(archive, out, base, reverse)
        picks, alignment = predict(out, cases, detector, foundation, parent)
        results, face_sha = quality(archive, out, cases, inputs, parent["exports"], picks, foundation)
    elapsed = monotonic() - started
    if elapsed > 300 or face_sha != parent["face_detector_sha256"]:
        raise ValueError("Exceeded budget or changed offline scoring detector")
    positives = {name: row for name, row in results.items() if name.startswith("synthetic/")}
    passed = {arm: sum(row["readings"][arm]["passed"] for row in positives.values())
              for arm in ("original", "1.3", "13", "13-half", "new")}
    gained = [name for name, row in positives.items() if row["readings"]["new"]["passed"] and not row["readings"]["13"]["passed"]]
    lost = [name for name, row in positives.items() if row["readings"]["13"]["passed"] and not row["readings"]["new"]["passed"]]
    capture = [name for name, row in results.items() if name.startswith("lights/") and row["prediction"]["applied"]]
    regressions = [name for name, row in results.items() if row["worst_regression"] > 2]
    compared = [name for name in positives if "holdout_mae" in alignment[name]["previous"] and
                "holdout_mae" in picks[name]["readout"]]
    summary = dict(passed=passed, gained=gained, lost=lost, capture_triggered=capture, worse=regressions,
                   repeated_color_holdout=compared, applied=sum(row["prediction"]["applied"] for row in positives.values()))
    payload = dict(summary=summary, control=fixed, alignment=alignment, cases=results, reference_results=PREVIOUS_SHA,
                   archive_sha256=ARCHIVE_SHA, script_sha256=digest(Path(__file__)), face_detector_sha256=face_sha,
                   protocol_sha256=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
    (out / "results.json").write_bytes((json.dumps(payload, sort_keys=True, indent=2, allow_nan=False)+"\n").encode())
    print(f"{summary}; {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
