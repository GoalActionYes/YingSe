"""Test fully monochrome references without changing the 13 workbench."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import request, serving
from probe_partial_palette_transport import ROLES
from probe_portrait_author_tonal_edits import LINUS
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS, export
from probe_portrait_published_edits import source_areas
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import Picture, read_export, research13
from reference_color_app.adjustments import transform
from spatial_render import finish_spatial


PUBLISHED_GRAY = "560704feaff9acb99b114e023e4f74e025ed78c4a33c289f4402b7d70f44fa04"
PUBLISHED_COLOR = "bf2f65fac735b96d01f2d3a8711b51d09e9eb7b65d8abdca90a49221c6d900b5"
LUMA = np.array([.2126, .7152, .0722], dtype=np.float64)
CASES = {"gros": "published", "linus": "constructed"}
STRENGTHS = {"zero": 0., "standard": STRENGTH, "full": 1.}
MANUAL = {"basic": {"brightness": 12}, "hsl": {"orange": [10, 14, -8]},
          "curves": {"b": [[0., .025], [1., 1.]]}}
BUDGET = 360


def neutral(display):
    return np.array_equal(display[..., 0], display[..., 1]) and np.array_equal(display[..., 1], display[..., 2])


def project(display):
    gray = np.rint(display @ LUMA).astype(np.uint8)
    return np.repeat(gray[..., None], 3, axis=2)


def candidate_basis(target, reference, baseline):
    if np.array_equal(target, reference) or not neutral(reference):
        return baseline
    return project(baseline)


def study_images(base, out):
    _, _, gros, gros_masks, _ = cohorts(base)["gros"]
    fixtures = {
        "gros": (gros, gros_masks),
        "linus": (read_export(base / "portrait-published-edits-a/linus/first.png", LINUS, (2200, 1866, 3)), None),
    }
    published = read_export(base / "portrait-published-edits-a/linus/second.png", PUBLISHED_GRAY, (2200, 1866, 3))
    color = read_export(base / "portrait-author-tonal-a/inputs/second.png", PUBLISHED_COLOR, (1080, 720, 3))
    constructed = project(color)
    accent = published.copy()
    y, x = np.argwhere((accent[..., 0] > 0) & (accent[..., 0] < 254))[0]
    accent[y, x, 0] += 1
    if not all(neutral(frame) for frame in (published, constructed)) or neutral(accent):
        raise ValueError("Changed monochrome control content")
    ref_assets = {"gros": {"gray": published, "almost-gray": accent},
                  "linus": {"gray": constructed, "color": color}}
    targets, references = {}, {}
    for name, (target, masks) in fixtures.items():
        if masks is None:
            masks = source_areas(target)
        folder = out / name
        folder.mkdir()
        photo = folder / "target.png"
        targets[name] = (target, masks, Picture(photo, save(photo, target)))
        references[name] = {}
        for role, rgb in ref_assets[name].items():
            path = folder / f"{role}.png"
            references[name][role] = (rgb, Picture(path, save(path, rgb)))
    return targets, references, [int(y), int(x), 0]


def assign(server, target, picture, owned):
    if picture.sha256 not in owned:
        if digest(picture.path) != picture.sha256:
            raise ValueError("Frozen input bytes changed")
        owned[picture.sha256] = request(server, "/api/media", picture.path.read_bytes(), "portrait.png")["id"]
    reference = owned[picture.sha256]
    return request(server, "/api/analyze", dict(target_id=target, reference_id=reference))["mapping_id"]


def test_baseline(out, targets, references):
    known, full, controls = {}, {}, {}
    owned = {}
    with serving(research13(out / "session")) as server:
        for name in CASES:
            target, _, picture = targets[name]
            folder = out / name
            target_id = request(server, "/api/media", picture.path.read_bytes(), "target.png")["id"]
            owned[picture.sha256] = target_id
            mapping = assign(server, target_id, picture, owned)
            original, original_sha = export(server, target_id, mapping, folder / "same-13.png",
                                            STRENGTH, target.shape)
            np.testing.assert_array_equal(original, target)
            _, gray = references[name]["gray"]
            gray_mapping = assign(server, target_id, gray, owned)
            values, hashes = {}, {}
            for role, strength in STRENGTHS.items():
                result, checksum = export(server, target_id, gray_mapping, folder / f"{role}-13.png",
                                          strength, target.shape)
                values[role], hashes[role] = result, checksum
            manual, manual_hash = export(server, target_id, gray_mapping, folder / "manual-13.png",
                                         STRENGTH, target.shape, MANUAL)
            np.testing.assert_array_equal(values["zero"], target)
            np.testing.assert_array_equal(values["standard"], finish_spatial(target, values["full"], STRENGTH))
            np.testing.assert_array_equal(manual, finish_spatial(target, values["full"], STRENGTH, MANUAL))
            known[name] = dict(baseline=hashes, manual=manual_hash, self_same=original_sha,
                               full_is_gray=neutral(values["full"]))
            full[name] = values

            negative = "almost-gray" if name == "gros" else "color"
            rgb, extra = references[name][negative]
            mapping = assign(server, target_id, extra, owned)
            result, checksum = export(server, target_id, mapping, folder / f"{negative}-13.png", 1., target.shape)
            controls[name] = dict(role=negative, hash=checksum, array=result, reference=rgb)
    return known, full, controls


def score_case(folder, target, masks, reference, baseline, base_row, control):
    full = candidate_basis(target, reference, baseline["full"])
    finished = {role: finish_spatial(target, full, strength) for role, strength in STRENGTHS.items()}
    np.testing.assert_array_equal(finished["zero"], target)
    np.testing.assert_array_equal(candidate_basis(target, target, target), target)
    np.testing.assert_array_equal(candidate_basis(target, control["reference"], control["array"]), control["array"])
    difference = np.abs(finished["full"] @ LUMA - baseline["full"] @ LUMA)
    spans = np.ptp(finished["standard"], axis=-1)
    strength_error = float(np.abs(spans - (1 - STRENGTH) * np.ptp(target, axis=-1)).max())
    if not neutral(finished["full"]) or difference.max() > .5 + 1e-9 or strength_error > 1. + 1e-9:
        raise ValueError("Monochrome or intensity requirement failed")
    manual = finish_spatial(target, full, STRENGTH, MANUAL)
    renderer_strength = float(np.float32(STRENGTH))
    mixed = target.astype(np.float32) / 255 * (1 - renderer_strength) + full.astype(np.float32) / 255 * renderer_strength
    np.testing.assert_array_equal(manual, np.rint(transform(mixed, MANUAL) * 255).astype(np.uint8))
    if np.array_equal(manual, finished["standard"]):
        raise ValueError("Manual adjustment failed after projection")
    scores = {}
    for name, mask in masks.items():
        scores[name] = {arm: {role: float(np.ptp(value[mask], axis=1).mean()) for role, value in frames.items()}
                        for arm, frames in (("13", baseline), ("candidate", finished))}
    base_row.update(candidate={role: save(folder / f"{role}-candidate.png", frame)
                               for role, frame in finished.items()},
                    manual_candidate=save(folder / "manual-candidate.png", manual),
                    max_brightness_error=float(difference.max()), max_80_percent_span_error=strength_error,
                    regions=scores, negative=dict(role=control["role"], output=control["hash"]),
                    board=panel(folder / "comparison.png", {"reference": {"gray": reference}, "13": baseline,
                                                            "candidate": finished}))
    return base_row


def archived_colors(base, target):
    folder = base / "partial-palette-transport-a"
    receipts = checked_json(folder / "exports.json", ORIGINAL_EXPORTS)
    results = checked_json(folder / "results.json", ORIGINAL_RESULTS)
    checks = {}
    for role in ROLES:
        row = receipts["outputs"]["gros"][role]
        ref = read_export(folder / "source/gros" / f"{role}.png", row["reference"], target.shape)
        before = read_export(folder / "13/cases/gros" / f"{role}.png", row["output"], target.shape)
        if neutral(ref):
            raise ValueError("Frozen color control unexpectedly has exact neutral channels")
        np.testing.assert_array_equal(candidate_basis(target, ref, before), before)
        checks[role] = row["output"]
    return dict(byte_pass_through=checks, existing_quality={name: st["arms"]["13"]["passed"]
                    for name, st in results["quality"]["gros"]["looks"].items()})


def run(base, out):
    start = monotonic()
    if STRENGTH != .8:
        raise ValueError("Expected normal strength 80 percent")
    torch.set_num_threads(4)
    out.mkdir()
    targets, references, accent = study_images(base, out)
    results, baseline, negatives = test_baseline(out, targets, references)
    triggered = not all(row["full_is_gray"] for row in results.values())
    colors = {}
    if triggered:
        for name in CASES:
            target, masks, _ = targets[name]
            reference, _ = references[name]["gray"]
            score_case(out / name, target, masks, reference, baseline[name], results[name], negatives[name])
        colors = archived_colors(base, targets["gros"][0])
    if monotonic() - start > BUDGET:
        raise TimeoutError("Monochrome test exceeded its fixed time budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(
        case=CASES, strength=STRENGTH, results=results, archived_colors=colors,
        hashes={name: {key: pic.sha256 for key, (_, pic) in refs.items()} for name, refs in references.items()},
        target={name: row[2].sha256 for name, row in targets.items()}, accent_y_x_channel=accent, tested=triggered,
        manual_settings=MANUAL, source=digest(script), protocol=digest(script.with_name("portrait-monochrome-endpoint-protocol.md")),
    ))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
