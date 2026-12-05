"""Screen an exemplar color prior on fixed ordinary cross-scene references."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
import torch

from dense_anchor_model import DenseAnchorModel
from probe_authored_portrait_axis_limits import MANIFESTS, cohort
from probe_colour_density_ratio import evaluate
from probe_grade_images_safety_search import frozen_inputs
from probe_matched_direction_scope import AUTHORED_SHA, patch_colors
from probe_paired_semantic_desaturation import descriptors
from probe_sage_gallery_colour_replay import CASES, checked_sources
from probe_signature_portrait_opposed_grades import passed_image
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from reference_color_app.media import decode_image
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("reference-exemplar-chroma-protocol.md")
ROLES = ("unchanged", "authored")
METHODS = ("direct", "exemplar")
MODES = ("13", "13-half", *METHODS)


def describe(encoder, pixels):
    patches, grid = descriptors(encoder, pixels)
    rgb = patch_colors(pixels, grid)
    return patches, grid, chroma(rgb, rgb @ LUMA)


def estimate_chroma(tokens, gallery):
    similarity, colors = [], []
    for donors, _, hue in gallery:
        score, index = (tokens @ donors.T).max(dim=1)
        similarity.append(score)
        colors.append(hue[index.cpu().numpy()])
    scores = torch.stack(similarity, dim=-1)
    best = scores.argsort(dim=-1, descending=True, stable=True)[:, :3].cpu().numpy()
    picks = np.stack(colors, axis=1)[np.arange(len(tokens))[:, None], best]
    return np.median(picks, axis=1), scores.gather(1, torch.from_numpy(best).to(scores.device))


def to_pixels(changes, grid, original):
    height, width = original.shape[:2]
    field = cv2.resize(changes.reshape(*grid, 2), (width, height), interpolation=cv2.INTER_LINEAR)
    light = original @ LUMA
    color = chroma(original, light) + STRENGTH * field
    return render(color, light)


def predict(encoder, gallery, original, reference, geometry):
    if np.array_equal(original, reference):
        return {mode: original.copy() for mode in METHODS}, {"identity": True}
    target, grid, target_chroma = geometry
    ref, _, ref_chroma = describe(encoder, reference)
    neutral, support = estimate_chroma(ref, gallery)
    alignment = torch.softmax(10 * (target @ ref.T), dim=-1).cpu().numpy()
    residuals = {
        "direct": alignment @ ref_chroma - target_chroma,
        "exemplar": alignment @ (ref_chroma - neutral),
    }
    frames, data = {}, {}
    for mode, residual in residuals.items():
        frames[mode], compression = to_pixels(residual, grid, original)
        data[mode] = dict(chroma_mean=residual.mean(axis=0).tolist(),
                          compression=compression,
                          luma_max_error=float(np.max(np.abs((frames[mode].astype(np.int16) - original) @ LUMA))))
    data["support_similarity"] = dict(best_median=float(support[:, 0].median().item()),
                                      third_median=float(support[:, 2].median().item()))
    return frames, data


def controls():
    tokens = torch.eye(2)
    rgb = np.array([[20., 5.], [7., -3.]])
    gallery = [(tokens, (1, 2), rgb + i) for i in (-2, 0, 2)]
    reference_color, _ = estimate_chroma(tokens, gallery)
    np.testing.assert_array_equal(reference_color, rgb)
    original = np.full((4, 6, 3), 96, dtype=np.uint8)
    zeros, _ = to_pixels(np.zeros((2, 2)), (1, 2), original)
    np.testing.assert_array_equal(zeros, original)
    edited, _ = to_pixels(np.array([[10., -10.]] * 2), (1, 2), original)
    if not np.all((edited[..., 0] == 104) & (edited[..., 2] == 88)):
        raise ValueError("Known chroma direction or strength changed")
    return dict(median_bank=True, zero_change=True, signed_color_shift=True)


def run(base, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    checks = controls()
    encoder = DenseAnchorModel()
    gallery_dir = base / "sage-gallery-source-20261205"
    gallery_index = checked_sources(gallery_dir)
    names = [f"{tag}_content.jpg" for tag in CASES]
    gallery = [describe(encoder, decode_image(gallery_dir / name)) for name in names]
    gallery_hashes = {name: gallery_index[name]["sha256"] for name in names}
    archive = base / "canon-authored-cross-scene-20261204-a"
    baseline_index = checked_json(archive / "evidence.json", AUTHORED_SHA)
    if baseline_index["baseline"] != CHECKPOINT or baseline_index["strength"] != STRENGTH:
        raise ValueError("Unexpected archived baseline")
    cases = list(frozen_inputs(base))
    out.mkdir(parents=True)
    predictions = {}
    for name, source, refs in reversed(cases) if reverse else cases:
        directory = out / name
        directory.mkdir()
        original = decode_image(source)
        geometry = describe(encoder, original)
        states = {}
        for role in ("identity", *ROLES):
            reference = decode_image(refs[role])
            rendered, details = predict(encoder, gallery, original, reference, geometry)
            if role == "identity":
                for image in rendered.values():
                    np.testing.assert_array_equal(original, image)
            states[role] = dict(
                ref_sha256=digest(refs[role]), details=details,
                files={mode: save(directory / f"{role}-{mode}.png", image) for mode, image in rendered.items()})
        predictions[name] = dict(target_sha256=digest(source), states=states)
        if monotonic() - start > 240:
            raise TimeoutError("The fixed four-minute budget has elapsed")
        print(name, flush=True)
    json_to(out / "predictions.json", dict(sorted(predictions.items())))

    scoring = {}
    for name, original, edited, _, masks, _ in cohort(base):
        directory = out / name
        expectation = finish_spatial(original, edited, STRENGTH)
        baseline = {}
        frames = {mode: {} for mode in MODES}
        for role in ROLES:
            label = f"{name}-{role}-13.png"
            baseline[role] = baseline_index["cases"][name][role]["png_sha256"]["13"]
            frames["13"][role] = checked_rgb(archive / label, baseline[role])
            frames["13-half"][role] = finish_spatial(original, frames["13"][role], .5)
            for mode in METHODS:
                sha = predictions[name]["states"][role]["files"][mode]
                frames[mode][role] = checked_rgb(directory / f"{role}-{mode}.png", sha)
        scores = {}
        for mode, rendered in frames.items():
            result = evaluate(name, original, expectation, rendered, masks)
            result["switch_pass"] = passed_image(result["regions"]["difference"])
            result["joint"] = result["both_states_pass"] and result["switch_pass"]
            scores[mode] = result
        board = panel(directory / "compare.png", {role: {
            "13": frames["13"][role], "13 half": frames["13-half"][role],
            "direct": frames["direct"][role], "exemplar": frames["exemplar"][role],
            "expected": expectation if role == "authored" else original,
        } for role in ROLES})
        scoring[name] = dict(scores=scores, baseline_sha256=baseline, board_sha256=board)
        print(name, {mode: row["joint"] for mode, row in scores.items()}, flush=True)
    added = [name for name, row in scoring.items() if row["scores"]["exemplar"]["joint"]
             and not any(row["scores"][mode]["joint"] for mode in MODES[:-1])]
    lost = [name for name, row in scoring.items() if row["scores"]["13"]["joint"]
            and not row["scores"]["exemplar"]["joint"]]
    json_to(out / "results.json", dict(protocol_sha256=digest(PROTOCOL), baseline=CHECKPOINT,
                                      gallery_sha256=gallery_hashes, checks=checks, model=encoder.provenance,
                                      source_manifests=MANIFESTS, cases=dict(sorted(scoring.items())),
                                      predictions_sha256=digest(out / "predictions.json"),
                                      added=added, lost=lost, continue_route=bool(added) and not lost))
    if monotonic() - start > 240:
        raise TimeoutError("Scoring exceeded the fixed four-minute budget")
    print(f"Elapsed {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
