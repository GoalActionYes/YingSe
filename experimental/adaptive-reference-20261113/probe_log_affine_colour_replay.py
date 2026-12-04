"""Compare affine style estimation in linear and logarithmic RGB on real authored pairs."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.optimize import least_squares

from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_canon_authored_cross_scene import reference_pairs
from probe_leniwiec_common_filmic import PARENT_SHA as NATIVE_SHA
from probe_leniwiec_paired_replay import BOUNDS, VIEWS
from probe_leniwiec_single_mapper import score as film_scores
from probe_lutbench_shared_look_coverage import measure
from probe_physical_blue_global_fit import display, linear
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("log-affine-colour-replay-protocol.md")
FILMIC_SHA = "bb4a6cf9e69b89b9d510b78ac85a1be104419ee4e3148756d2cdeb65f0323f53"
CONTROL = "leniwiec-common-filmic-20261205-checked-a"
NATIVE = "leniwiec-single-mapper-20261205-a"
MODES = ("linear", "logarithmic")
SAMPLES = 4096
ITERATIONS = 60
BUDGET = 150
LOG_SCALE = 255.
INITIAL_MATRIX = np.vstack((np.zeros(3), np.eye(3)))


def features(rgb, mode):
    decoded = linear(rgb)
    coordinate = np.log1p(LOG_SCALE * decoded) if mode == "logarithmic" else decoded
    flat = coordinate.reshape(-1, 3)
    return np.column_stack((np.ones(len(flat)), flat))


def readout(mapped, mode):
    if mode == "logarithmic":
        maximum = np.log1p(LOG_SCALE)
        bounded = np.clip(mapped, 0, maximum)
        values = np.expm1(bounded) / LOG_SCALE
        slope = np.where((mapped >= 0) & (mapped <= maximum), np.exp(bounded) / LOG_SCALE, 0)
    else:
        values = np.clip(mapped, 0, 1)
        slope = np.where((mapped >= 0) & (mapped <= 1), 1., 0.)
    encoded = np.where(values <= .0031308, 12.92 * values, 1.055 * values ** (1 / 2.4) - .055)
    gamma_derivative = 1.055 / 2.4 * np.maximum(values, .0031308) ** ((1 / 2.4) - 1)
    derivative = slope * np.where(values <= .0031308, 12.92, gamma_derivative)
    return encoded, derivative, values


def equations(rows, expected, mode):
    def residual(params):
        mapped = rows @ params.reshape(4, 3)
        return (readout(mapped, mode)[0] - expected).ravel()

    def jacobian(params):
        mapped = rows @ params.reshape(4, 3)
        derivative = readout(mapped, mode)[1]
        jac = np.zeros((len(rows), 3, 4, 3))
        for channel in range(3):
            jac[:, channel, :, channel] = rows * derivative[:, channel, None]
        return jac.reshape(-1, 12)

    return residual, jacobian


def render(rgb, matrix, mode):
    image = np.empty_like(rgb)
    for start in range(0, len(rgb), 64):
        rows = slice(start, start + 64)
        values = features(rgb[rows], mode) @ matrix
        image[rows] = display(readout(values, mode)[2].reshape(rgb[rows].shape))
    return image


def fit(before, after, target, mode):
    if np.array_equal(before, after):
        return target.copy(), {"accepted": True, "exact_identity": True, "held_mae": 0.}
    y, x = np.indices(before.shape[:2])
    train = ((x // 16 + y // 16) % 2 == 0).ravel()
    all_points = np.flatnonzero(train)
    points = all_points[np.linspace(0, len(all_points) - 1, min(SAMPLES, len(all_points)), dtype=int)]
    rows = features(before.reshape(-1, 3)[points], mode)
    wanted = after.reshape(-1, 3)[points].astype(float) / 255
    if np.linalg.matrix_rank(rows) != 4:
        raise ValueError("Reference has insufficient independent RGB directions")
    residual, jacobian = equations(rows, wanted, mode)
    model = least_squares(residual, INITIAL_MATRIX.ravel(), jac=jacobian, method="lm", max_nfev=ITERATIONS,
                          ftol=1e-7, xtol=1e-7, gtol=1e-7)
    matrix = model.x.reshape(4, 3)
    distances = np.abs(render(before, matrix, mode).astype(np.int16) - after).reshape(-1, 3)
    held = float(distances[~train].mean())
    frame = finish_spatial(target, render(target, matrix, mode), STRENGTH)
    return frame, {"accepted": bool(model.success and held <= 3), "optimizer_converged": bool(model.success),
                   "held_mae": held, "training_points": len(points), "iterations": model.nfev,
                   "same_rgb8_cost_rmse": float(np.sqrt(2 * model.cost / model.fun.size) * 255),
                   "matrix": matrix.tolist()}


def control_math():
    codes = np.arange(256, dtype=np.uint8)
    rgb = np.stack((codes, codes[::-1], np.roll(codes, 17)), axis=1)[None]
    results = {}
    for mode in MODES:
        identity = render(rgb, INITIAL_MATRIX, mode)
        np.testing.assert_array_equal(identity, rgb)
        rows = features(np.array(((57, 86, 48), (150, 38, 165), (76, 185, 132)), dtype=np.uint8), mode)
        residual, jacobian = equations(rows, np.zeros((3, 3)), mode)
        seed = INITIAL_MATRIX.ravel()
        step = 1e-6 * np.eye(12)
        numeric = np.stack([(residual(seed + bump) - residual(seed - bump)) / 2e-6 for bump in step], axis=1)
        error = float(np.abs(numeric - jacobian(seed)).max())
        if error > 2e-7:
            raise ValueError("Analytic derivative did not match finite differences")
        results[mode] = {"identity_codes": len(codes), "max_jacobian_difference": error}
    return results


def film_cases(base):
    root = base / CONTROL
    receipt = checked_json(root / "results.json", FILMIC_SHA)
    if receipt["checkpoint"] != CHECKPOINT or receipt["strength"] != STRENGTH:
        raise ValueError("Unexpected film comparison baseline")
    native_receipt = checked_json(base / NATIVE / "results.json", NATIVE_SHA)
    frames = {}
    for name, fields in receipt["native"].items():
        frames[name] = {
            "unchanged": checked_rgb(root / "native" / name / "filmic-base-app.png", fields["base_sha256"]),
            "authored": checked_rgb(base / NATIVE / "native" / name / "on-app.png", fields["styled_sha256"]),
        }
    for name, other in (("arcade", "brick"), ("brick", "arcade")):
        states = frames[name]
        baseline = frames[other]
        old_input = checked_rgb(base / NATIVE / "native" / name / "off-app.png",
                                native_receipt["native"][name]["app_png"]["off"])
        areas = areas_for(old_input, BOUNDS[name])
        paired = checked_rgb(root / "paired" / f"{name}-paired-on.png", receipt["cases"][name]["outputs"]["paired"]["on"])
        yield f"film-{name}", states["unchanged"], states["authored"], baseline, {key: areas[key] for key in VIEWS}, paired


def run(base, out, reverse):
    started = monotonic()
    test = control_math()
    refs = dict(reference_pairs(base))
    cases = [(name, original, edited, refs[name], masks, known)
             for name, original, edited, _, masks, known in cohort(base)]
    cases += list(film_cases(base))
    if reverse:
        cases.reverse()
    out.mkdir()
    proofs = {}
    for name, original, _, before_after, _, _ in cases:
        arms = {}
        before = before_after["unchanged"]
        after = before_after["authored"]
        for mode in MODES:
            off, proof = fit(before, before, original, mode)
            np.testing.assert_array_equal(original, off)
            on, note = fit(before, after, original, mode)
            arms[mode] = {"off": proof, "on": note, "sha256": save(out / f"{name}-{mode}.png", on)}
        proofs[name] = arms
        print(name, {key: row["on"]["held_mae"] for key, row in arms.items()}, flush=True)
        if monotonic() - started > BUDGET:
            raise TimeoutError("The registered replay compute budget was reached")
    json_to(out / "predictions.json", dict(sorted(proofs.items())))
    results, boards = {}, {}
    for name, original, edited, _, masks, known in cases:
        expected = finish_spatial(original, edited, STRENGTH)
        frames = {mode: checked_rgb(out / f"{name}-{mode}.png", proofs[name][mode]["sha256"]) for mode in MODES}
        frames["old_cubic"] = known
        results[name] = {}
        for mode, frame in frames.items():
            admissible = mode == "old_cubic" or proofs[name][mode]["on"]["accepted"]
            if name.startswith("film-"):
                calculated = film_scores(original, expected, {"off": original, "on": frame}, masks, admissible)
                results[name][mode] = {"regions": calculated["metrics"]["on"], "passed": calculated["passed"]}
            else:
                scores = {area: measure(frame, original, expected, mask) for area, mask in masks.items()}
                results[name][mode] = {"regions": scores, "passed": admissible and passed_image(scores)}
        boards[name] = {"target": original, **frames, "authored expected": expected}
    json_to(out / "results.json", {"source_manifests": MANIFESTS, "filmic_sha256": FILMIC_SHA,
                                   "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
                                   "proof_sha256": digest(out / "predictions.json"), "controls": test,
                                   "strength": STRENGTH, "fits": dict(sorted(proofs.items())),
                                   "cases": dict(sorted(results.items())),
                                   "board_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
