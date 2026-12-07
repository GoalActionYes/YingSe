"""Screen deterministic Gaussian-mixture L2 colour registration on ordinary pairs."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import monotonic
import json

import cv2
import numpy as np
from PIL import Image
from scipy.linalg import null_space
from scipy.optimize import check_grad, minimize
from scipy.spatial.distance import cdist

from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


MODES = ("affine", "tps")
SIGMAS = (.20, .10, .045)
L2 = .035
BEND = .025
STRENGTH = .8
PORTRAIT_INPUTS = {
    "target": ("target-sdr-t1.png", "8310c2230585466fb64d78ddda5456fd60c06c63325bdf2b62454442b0de6531"),
    "cyan": ("reference-light-only.png", "36f1fe04ac6ee4f42bc235c4d4d6428e14e903cb9fa4704d7f6352154357ff36"),
    "warm": ("reference-light-and-warm-look.png", "b19e2c20610f42cba112a8036473adad98d9e159103503464b24b2156fc83137"),
}


def lab(rgb):
    image = np.asarray(rgb, dtype=np.float32).reshape(-1, 1, 3)
    return cv2.cvtColor(image, cv2.COLOR_RGB2Lab).reshape(-1, 3).astype(float) / 100.


def palette(rgb):
    flattened = rgb.reshape(-1, 3)
    step = max(1, (len(flattened) + 32767) // 32768)
    colors = lab(flattened[::step] / 255)
    count = min(32, len(np.unique(colors, axis=0)))
    if count < 4:
        raise ValueError("Insufficient distinct colors to register two densities.")
    cv2.setRNGSeed(20261207)
    _, assignments, centers = cv2.kmeans(colors.astype(np.float32), count, None,
        (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 60, 1e-5), 1, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(assignments.ravel(), minlength=count)
    return centers.astype(float), counts / counts.sum()


def basis(points, control, orthogonal):
    affine = np.column_stack((np.ones(len(points)), points))
    if orthogonal is None:
        return affine
    kernel = -cdist(points, control, metric="euclidean")
    return np.column_stack((affine, kernel @ orthogonal))


def loss(flat, origin, target, source_weights, target_weights, features, penalty, sigma):
    params = flat.reshape(-1, 3)
    delta = features @ params
    points = origin + delta
    inverse_variance = 1. / sigma**2
    own = np.outer(source_weights, source_weights) * np.exp(-.25 * cdist(points, points, "sqeuclidean") * inverse_variance)
    cross = np.outer(source_weights, target_weights) * np.exp(-.25 * cdist(points, target, "sqeuclidean") * inverse_variance)
    own_position = points * own.sum(axis=1, keepdims=True) - own @ points
    cross_position = points * cross.sum(axis=1, keepdims=True) - cross @ target
    weighted_delta = source_weights[:, None] * delta
    displacement = L2 * np.sum(delta * weighted_delta)
    smoothness = BEND * np.sum(params * (penalty @ params))
    value = own.sum() - 2 * cross.sum() + displacement + smoothness
    gradient = features.T @ ((cross_position - own_position) * inverse_variance + 2 * L2 * weighted_delta)
    gradient += 2 * BEND * (penalty @ params)
    return float(value), gradient.ravel()


def solve(source, target, mode, iterations=65):
    left, weights = source
    right, target_weights = target
    orthogonal = None if mode == "affine" else null_space(basis(left, left, None).T)
    features = basis(left, left, orthogonal)
    penalty = np.zeros((features.shape[1], features.shape[1]))
    if orthogonal is not None:
        penalty[4:, 4:] = orthogonal.T @ -cdist(left, left) @ orthogonal
    current = np.zeros(features.shape[1] * 3)
    trace = []
    for sigma in SIGMAS:
        args = (left, right, weights, target_weights, features, penalty, sigma)
        before = loss(current, *args)[0]
        fit = minimize(loss, current, args=args, method="L-BFGS-B", jac=True,
                       options={"maxiter": iterations, "ftol": 1e-10, "gtol": 1e-7})
        if not np.isfinite(fit.x).all() or not np.isfinite(fit.fun) or fit.fun > before + 1e-8:
            raise ValueError(f"Registration failed at bandwidth {sigma}: {fit.message}")
        current = fit.x
        trace.append({"sigma": sigma, "objective_before": before, "objective_after": float(fit.fun),
                      "iterations": int(fit.nit), "converged": bool(fit.success)})
    return current.reshape(-1, 3), orthogonal, trace


def render(original, reference, mode, strength, iterations):
    if np.array_equal(original, reference):
        return original.copy(), []
    source = palette(original)
    target = palette(reference)
    params, orthogonal, trace = solve(source, target, mode, iterations)
    axis = np.linspace(0., 1., 64, dtype=np.float32)
    grid = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    channel = grid.reshape(-1, 3)
    result = np.empty_like(channel)
    for start in range(0, len(channel), 16384):
        end = start + 16384
        colors = lab(channel[start:end])
        shaped = (colors + basis(colors, source[0], orthogonal) @ params).astype(np.float32) * 100.
        mapped = cv2.cvtColor(shaped.reshape(-1, 1, 3), cv2.COLOR_Lab2RGB)
        result[start:end] = mapped.reshape(-1, 3)
    layer = np.clip(result, 0., 1.).reshape(grid.shape)
    mapped = apply_mapping(original, Mapping(np.stack((layer, layer)), {}), 1.)
    return finish_spatial(original, mapped, strength), trace


def controls():
    rng = np.random.default_rng(101)
    left = rng.uniform(low=(.29, -.2, -.2), high=(.69, .2, .2), size=(16, 3))
    vector = np.array((.04, .02, -.03))
    right = left + vector
    unit = np.full(len(left), 1. / len(left))
    features = basis(left, left, None)
    args = (left, right, unit, unit, features, np.zeros((4, 4)), .15)
    flat = rng.normal(0, .025, 12)
    error = check_grad(lambda v: loss(v, *args)[0], lambda v: loss(v, *args)[1], flat)
    if error > 2e-5:
        raise AssertionError(f"Incorrect density derivative: {error}.")
    values = {"gradient_error": float(error)}
    for mode in MODES:
        params, orthogonal, _ = solve((left, unit), (right, unit), mode)
        shift = (basis(left, left, orthogonal) @ params).mean(axis=0)
        if not .75 <= (shift @ vector) / (vector @ vector) <= 1.25:
            raise AssertionError("A known global look did not transfer on the synthetic control.")
        values[mode] = shift.tolist()
    return values


def author_cases(base, out, reverse, iterations):
    from probe_authored_portrait_axis_limits import cohort
    from probe_canon_authored_cross_scene import reference_pairs
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image

    references = dict(reference_pairs(base))
    rows = {}
    pictures = {}
    for case, original, edited, baseline, regions, known in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        frames = {"13": baseline, "paired": {"unchanged": original, "authored": known}}
        expected = finish_spatial(original, edited, STRENGTH)
        traces = {}
        for mode in MODES:
            copy, _ = render(original, original, mode, STRENGTH, iterations)
            np.testing.assert_array_equal(copy, original)
            frames[mode] = {}
            traces[mode] = {}
            for state in sorted(references[case], reverse=reverse):
                graded, trace = render(original, references[case][state], mode, STRENGTH, iterations)
                frames[mode][state] = graded
                traces[mode][state] = trace
                Image.fromarray(graded).save(out / f"{case}-{mode}-{state}.png")
        metrics = {}
        for mode, variants in frames.items():
            result = evaluate(case, original, expected, variants, regions)["regions"]
            metrics[mode] = {"scores": result, "joint_pass": all(passed_image(scores) for scores in result.values())}
        rows[case] = {"ratings": metrics, "solver": traces}
        for state in ("unchanged", "authored"):
            pictures[f"{case} / {state}"] = {"13": frames["13"][state], "affine": frames["affine"][state],
                                            "tps": frames["tps"][state],
                                            "desired": original if state == "unchanged" else expected}
        print(case, {m: row["joint_pass"] for m, row in metrics.items()}, flush=True)
    return rows, pictures


def score_portrait(base, out, reverse, iterations):
    from probe_jianying_portrait_strength import SIZE, cheek_warmth, measure_responses, sample
    from probe_target_mirror_chroma import checked_rgb

    folder = base / "jianying-native-cross-scene-20261207"
    frames = {role: checked_rgb(folder / file, checksum) for role, (file, checksum) in PORTRAIT_INPUTS.items()}
    original = frames["target"]
    bypass = sample((folder / PORTRAIT_INPUTS["target"][0]).read_bytes(), SIZE)
    results, board = {}, {}
    for mode in MODES:
        measured = {}
        for role in (("warm", "cyan") if reverse else ("cyan", "warm")):
            output, _ = render(original, frames[role], mode, 1., iterations)
            path = out / f"portrait-{mode}-{role}.png"
            Image.fromarray(output).save(path)
            measured[role] = sample(path.read_bytes(), SIZE)
            board.setdefault(role, {})[mode] = output
        responses = measure_responses(bypass, measured["cyan"], measured["warm"])
        cool = -sum(responses["cyan_vs_bypass"][region]["red_minus_blue"]
                    for region in ("left_cheek", "right_cheek")) / 2
        warm = cheek_warmth(responses)
        pale = [-responses["cyan_vs_bypass"][zone]["red_minus_blue"] for zone in ("left_screen", "right_screen")]
        clipping = max(deltas[zone]["clipping"] for deltas in [
            responses["cyan_vs_bypass"], {
                zone: {"clipping": measured["warm"][zone]["clipping"] - bypass[zone]["clipping"]} for zone in bypass
            }] for zone in bypass)
        results[mode] = {"cheek_cooling": cool, "cheek_warmth": warm, "pale_cooling": pale, "new_clipping": clipping,
                         "passes": (0 <= cool <= 35.21 * .75 and abs(warm - 10.47) <= 2
                                    and all(abs(x) <= y for x, y in zip(pale, (9.93, 5.07))) and clipping <= .01),
                         "responses": responses}
    return results, board


def run(base, out, reverse, max_iterations):
    from probe_target_mirror_chroma import panel
    from probe_authored_portrait_axis_limits import MANIFESTS

    start = monotonic()
    cv2.setNumThreads(1)
    checked = controls()
    out.mkdir()
    cases, board = author_cases(base, out, reverse, max_iterations)
    portrait, portrait_board = score_portrait(base, out, reverse, max_iterations)
    panel(out / "authors.png", {key: board[key] for key in sorted(board)})
    panel(out / "portrait.png", {key: portrait_board[key] for key in sorted(portrait_board)})
    receipt = {"max_iterations": max_iterations, "controls": checked, "cases": cases, "portrait": portrait, "author_manifests": MANIFESTS,
               "portrait_inputs": PORTRAIT_INPUTS, "thresholds": {"strength": STRENGTH, "bandwidths": SIGMAS},
               "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.png"))}}
    (out / "evidence.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    elapsed = monotonic() - start
    print(f"Verified controls and rendered both methods in {elapsed:.2f} seconds.", flush=True)
    if elapsed > 180:
        raise TimeoutError("Exceeded the 180-second local run budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--max-iterations", type=int, choices=(65, 250), default=65)
    run(**vars(parser.parse_args()))
