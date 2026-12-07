"""Test whether grey texture conditioning helps ordinary reference color transfer."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
from scipy.spatial.distance import cdist

from spatial_render import finish_spatial


MODES = ("uniform", "texture")
STRENGTH = .8
S24_RECEIPT = "71bbcda13d824524a8d956ab77ba84c9486d0d9586ea1bf6455aa31d5073649c"
FLOOR = np.array((2., 1.5, 1.5))
STEP = 6


def as_float(rgb):
    return rgb.astype(np.float32) / 255.


def analysis_rgb(rgb):
    h, w = rgb.shape[:2]
    rate = min(1., 224 / max(h, w))
    return cv2.resize(as_float(rgb), (round(w * rate), round(h * rate)), interpolation=cv2.INTER_AREA)


def blur(image, sigma):
    return cv2.GaussianBlur(image, (0, 0), sigma)


def descriptor(rgb):
    luma = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    floor = np.maximum(blur(luma, 2.), .05)
    x, y = [cv2.Sobel(luma, cv2.CV_32F, dx, dy, ksize=3, scale=.125) / floor
            for dx, dy in ((1, 0), (0, 1))]
    # Sum and anisotropy of the eigenvalues encode contrast without making direction a match key.
    xx, xy, yy = x*x, x*y, y*y
    result = []
    for radius in (1., 2., 4., 8.):
        a, b, c = (blur(array, radius) for array in (xx, xy, yy))
        trace = a+c
        anisotropy = np.sqrt((a-c)**2 + 4*b*b) / (trace + .00005)
        result.extend((np.log1p(100 * trace), anisotropy))
    return np.stack(result, axis=-1)


def moments(weights, lab):
    mass = weights.sum(axis=-1, keepdims=True)
    minimum = np.maximum(mass, 1e-12)
    values = np.concatenate((lab, lab**2), axis=-1)
    mean, second = np.split((weights @ values) / minimum, 2, axis=-1)
    dev = np.sqrt(np.maximum(second - mean**2, FLOOR**2))
    return mean, dev, mass


def weights_for(grid, sample):
    return np.exp(cdist(grid, sample, "sqeuclidean") / (-2 * 1.2**2))


def render(original, reference, mode, strength):
    if np.array_equal(original, reference):
        return original.copy(), {"supported_fraction": 1.}
    layers = [analysis_rgb(rgb) for rgb in (original, reference)]
    samples = [cv2.cvtColor(img, cv2.COLOR_RGB2Lab)[::STEP, ::STEP].reshape(-1, 3).astype(float) for img in layers]
    process = cv2.cvtColor(as_float(original), cv2.COLOR_RGB2Lab)
    rows, cols = layers[0][::STEP, ::STEP].shape[:2]
    if mode == "uniform":
        weights = [np.ones((rows*cols, len(sample))) for sample in samples]
    else:
        parts = [descriptor(img)[::STEP, ::STEP].reshape(-1, 8).astype(float) for img in layers]
        union = np.concatenate(parts)
        center = np.median(union, axis=0)
        spread = np.maximum(np.median(np.abs(union - center), axis=0)*1.4826, .10)
        first, second = ((part - center) / spread for part in parts)
        weights = [weights_for(first, point) for point in (first, second)]
    left, right = [moments(weight, sample) for weight, sample in zip(weights, samples)]
    keep = right[2][:, 0] >= .01 * len(samples[1])
    scale = np.clip(right[1] / left[1], .5, 2.)
    offset = right[0] - left[0] * scale
    scale[~keep] = 1.
    offset[~keep] = 0.
    size = (original.shape[1], original.shape[0])
    scale, offset = [cv2.resize(a.reshape(rows, cols, 3).astype(np.float32), size, interpolation=cv2.INTER_LINEAR)
                     for a in (scale, offset)]
    process *= scale
    process += offset
    mapped = np.rint(255 * np.clip(cv2.cvtColor(process, cv2.COLOR_Lab2RGB), 0., 1.)).astype(np.uint8)
    return finish_spatial(original, mapped, strength), {"supported_fraction": float(keep.mean())}


def controls():
    rng = np.random.default_rng(7)
    gray = np.full((84, 96, 3), 112, dtype=np.uint8)
    rough = gray.copy()
    rough[:] = rng.integers(60, 190, (84, 96, 1), dtype=np.uint8)
    d0, d1 = (descriptor(analysis_rgb(value)) for value in (gray, rough))
    if np.any(d0 != 0.) or np.median(d1[:, :, 0]) <= .1:
        raise AssertionError("The descriptor must separate flat from textured patches.")
    average, std, _ = moments(np.ones((1, 2)), np.array([[40., 10., 20.], [60., 20., 30.]]))
    np.testing.assert_array_equal(average[0], [50., 15., 25.])
    np.testing.assert_array_equal(std[0], [10., 5., 5.])
    for mode in MODES:
        output, _ = render(rough, rough, mode, 1.)
        np.testing.assert_array_equal(output, rough)


def author_screen(base, out, reverse):
    from probe_authored_portrait_axis_limits import cohort
    from probe_canon_authored_cross_scene import reference_pairs
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image

    donors = dict(reference_pairs(base))
    cases, pictures = {}, {}
    for case, original, edited, base_outputs, regions, paired in sorted(cohort(base), key=lambda row: row[0], reverse=reverse):
        expected = finish_spatial(original, edited, STRENGTH)
        frames = {"13": base_outputs, "paired": {"unchanged": original, "authored": paired}}
        supports = {}
        for mode in MODES:
            frames[mode], supports[mode] = {}, {}
            for role in sorted(donors[case], reverse=reverse):
                image, support = render(original, donors[case][role], mode, STRENGTH)
                frames[mode][role], supports[mode][role] = image, support
                Image.fromarray(image).save(out / f"{case}-{mode}-{role}.png")
        ratings = {}
        for mode, role in frames.items():
            result = evaluate(case, original, expected, role, regions)["regions"]
            ratings[mode] = {"scores": result, "joint_pass": all(passed_image(metrics) for metrics in result.values())}
        for role in ("unchanged", "authored"):
            pictures[f"{case} / {role}"] = {mode: frames[mode][role] for mode in ("13", *MODES)}
            pictures[f"{case} / {role}"]["desired"] = original if role == "unchanged" else expected
        cases[case] = {"ratings": ratings, "support": supports}
        print(case, {mode: record["joint_pass"] for mode, record in ratings.items()}, flush=True)
    return cases, pictures


def portrait_screen(base, out, reverse):
    from probe_gmm_l2_cross_scene import PORTRAIT_INPUTS
    from probe_jianying_portrait_strength import SIZE, cheek_warmth, measure_responses, sample
    from probe_target_mirror_chroma import checked_rgb

    folder = base / "jianying-native-cross-scene-20261207"
    frames = {role: checked_rgb(folder / item[0], item[1]) for role, item in PORTRAIT_INPUTS.items()}
    target = frames["target"]
    recorded, pictures = {}, {}
    baseline = sample((folder / PORTRAIT_INPUTS["target"][0]).read_bytes(), SIZE)
    for mode in MODES:
        observed = {}
        supports = {}
        for role in (("warm", "cyan") if reverse else ("cyan", "warm")):
            image, support = render(target, frames[role], mode, 1.)
            frame_path = out / f"portrait-{role}-{mode}.png"
            Image.fromarray(image).save(frame_path)
            observed[role] = sample(frame_path.read_bytes(), SIZE)
            pictures.setdefault(role, {})[mode] = image
            supports[role] = support
        changes = measure_responses(baseline, observed["cyan"], observed["warm"])
        cool = -sum(changes["cyan_vs_bypass"][side]["red_minus_blue"] for side in ("left_cheek", "right_cheek")) / 2
        warm = cheek_warmth(changes)
        pale = [abs(changes["cyan_vs_bypass"][zone]["red_minus_blue"]) for zone in ("left_screen", "right_screen")]
        clipped = max(observed[role][zone]["clipping"] - baseline[zone]["clipping"]
                      for role in observed for zone in baseline)
        recorded[mode] = {"cooling": cool, "warmth": warm, "pale_cyan_change": pale, "new_clipping": clipped,
                          "support": supports, "responses": changes,
                          "passes": (0 <= cool <= 35.21*.75 and abs(warm-10.47) <= 2 and
                                     all(value <= limit for value, limit in zip(pale, (9.93, 5.07))) and clipped <= .01)}
    return recorded, pictures


def s24_screen(base, out, reverse):
    from probe_cic33_mixed_light_portrait import RESULT_AREAS
    from probe_target_mirror_chroma import checked_rgb

    source = base / "s24-wb-ambiguity-20261207/forward"
    record_path = source / "results.json"
    if sha256(record_path.read_bytes()).hexdigest() != S24_RECEIPT:
        raise ValueError("The S24 counterexample receipt was modified.")
    receipt = json.loads(record_path.read_bytes())

    def previous(name):
        return checked_rgb(source / name, receipt["hashes"][name])

    original = previous("target-identity.png")
    cases, pictures = {}, {}
    for case in sorted(receipt["cases"], reverse=reverse):
        expected = previous(f"{case}-expected.png")
        reference = previous(f"{case}-midpoint-reference.png")
        current = previous(f"{case}-midpoint-output.png")
        frames = {"course": current}
        for mode in MODES:
            predicted, _ = render(original, reference, mode, STRENGTH)
            frames[mode] = predicted
            Image.fromarray(predicted).save(out / f"s24-{case}-{mode}.png")
        row = {}
        for mode, frame in frames.items():
            areas = {}
            for label, (left, top, right, bottom) in RESULT_AREAS.items():
                area = np.s_[top:bottom, left:right]
                values = [float(np.abs(frame[area].astype(np.int16) - goal[area]).mean())
                          for goal in (original, expected)]
                areas[label] = {"mae_keep": values[0], "mae_prefer": values[1]}
            row[mode] = areas
        cases[case] = row
        pictures[case] = {"course": current, **{mode: frames[mode] for mode in MODES},
                          "keep": original, "preference": expected}
    return cases, pictures


def run(base, out, reverse):
    from probe_target_mirror_chroma import panel

    started = monotonic()
    cv2.setNumThreads(1)
    controls()
    out.mkdir()
    cases, author_views = author_screen(base, out, reverse)
    portrait, portrait_views = portrait_screen(base, out, reverse)
    s24, s24_views = s24_screen(base, out, reverse)
    for name, pictures in (("authors", author_views), ("portrait", portrait_views), ("ambiguity", s24_views)):
        panel(out / f"{name}.png", dict(sorted(pictures.items())))
    evidence = {"cases": cases, "portrait": portrait, "s24": s24,
                "hashes": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.png"))}}
    (out / "evidence.json").write_text(json.dumps(evidence, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                      encoding="utf-8")
    elapsed = monotonic() - started
    print(f"Completed the fixed comparison in {elapsed:.2f}s.", flush=True)
    if elapsed > 180:
        raise TimeoutError("The local experiment exceeded the 180 second budget.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
