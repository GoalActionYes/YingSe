"""Compare pointwise and neighborhood-weighted tone replay on real RAW controls."""

from argparse import ArgumentParser
import json
from pathlib import Path

import cv2
import numpy as np

from probe_lutbench_shared_look_coverage import LUMA, measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


PAIRS = (("wedding", "hill"), ("hill", "wedding"))
REGIONS = Path(__file__).with_name("playraw-shadows-highlights-pair-regions.json")
INPUT_SHA = "4ce54bc5a8aee1d786f7c009fff2781ab8f5989e2e0baa7b7f0e4faf336ae402"
BASELINE_SHA = "dcce22ead48592f73a3586e99e1658f3d64d75989f261b751c120f219076f50e"


def read_record(path, sha):
    if digest(path) != sha:
        raise ValueError(f"Unexpected archived manifest: {path}")
    return json.loads(path.read_bytes())


def weights(pixels):
    srgb = pixels.astype(np.float64) / 255
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4) @ LUMA
    light = np.where(linear > .008856, 1.16 * np.cbrt(linear) - .16, 9.03296 * linear)
    shadow = np.where(light <= .2, 1, (.18 / np.maximum(light, .2)) ** 4)
    highlight = np.where(light >= .7, 1, (light * (.9 / .7)) ** 4)
    return light, np.stack((shadow, highlight), axis=-1)


def guided(guide, masks, radius):
    def box(values):
        edge = 2 * radius + 1
        return cv2.boxFilter(values, -1, (edge, edge), borderType=cv2.BORDER_REFLECT_101)

    mean = box(guide)
    variance = box(guide * guide) - mean * mean
    mean_masks = box(masks)
    covariance = box(guide[..., None] * masks) - mean[..., None] * mean_masks
    slope = covariance / (variance[..., None] + .075)
    intercept = mean_masks - slope * mean[..., None]
    return np.clip(box(slope) * guide[..., None] + box(intercept), 0, 1)


def maps(image):
    guide, pixel_weights = weights(image)
    return {"pointwise": pixel_weights, "guided": guided(guide, pixel_weights, round(.075 * max(guide.shape)))}


def basis(channel, tonal_weights):
    x = channel.astype(np.float64) / 255
    centered = 2 * x - 1
    curve = (x * (1 - x))[..., None] * np.stack((np.ones_like(x), centered, centered * centered), axis=-1)
    return (tonal_weights[..., None] * curve[..., None, :]).reshape(*x.shape, 6)


def fit(before, after, tonal_weights, train):
    matrices = [basis(before[..., c][train], tonal_weights[train]) for c in range(3)]
    difference = (after.astype(np.float64) - before)[train] / 255
    ridge = np.eye(6) * np.sqrt(train.sum() * 1e-6)
    return np.stack([np.linalg.lstsq(np.vstack((x, ridge)), np.r_[difference[:, c], np.zeros(6)], rcond=None)[0]
                     for c, x in enumerate(matrices)])


def render(image, tonal_weights, parameters):
    rgb = image.astype(np.float64)
    for c in range(3):
        rgb[..., c] += 255 * (basis(image[..., c], tonal_weights) @ parameters[c])
    return np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)


def controls():
    solid = np.full((32, 32, 3), 52, np.uint8)
    results = maps(solid)
    np.testing.assert_allclose(results["pointwise"], results["guided"], atol=1e-10)
    image = np.zeros((64, 64, 3), np.uint8)
    image[:, 32:] = 230
    image[32, [12, 51]] = 128
    weights_by_method = maps(image)
    np.testing.assert_array_equal(weights_by_method["pointwise"][32, 12], weights_by_method["pointwise"][32, 51])
    assert np.max(np.abs(weights_by_method["guided"][32, 12] - weights_by_method["guided"][32, 51])) > .1
    empty = fit(image, image, weights_by_method["guided"], np.ones((64, 64), dtype=bool))
    np.testing.assert_array_equal(render(image, weights_by_method["guided"], empty), image)


def run(prepared, archived, output, reverse):
    controls()
    source = read_record(prepared / "inputs.json", INPUT_SHA)
    old = read_record(archived / "evidence.json", BASELINE_SHA)
    boxes = read_record(REGIONS, old["regions_sha256"])
    workbench = json.loads((archived / "exports.json").read_bytes())
    output.mkdir()
    cases, strips = {}, {}
    for name, donor in PAIRS[::(-1 if reverse else 1)]:
        def photo(identity, phase):
            return checked_rgb(prepared / f"{identity}-{phase}.png", source["cases"][identity]["images"][phase])

        before = photo(donor, "off")
        after = photo(donor, "on")
        target = photo(name, "off")
        yy, xx = np.indices(before.shape[:2])
        train = (xx // 16 + yy // 16) % 2 == 0
        ref_masks, target_masks = maps(before), maps(target)
        rendered, evidence = {}, {}
        for arm in ref_masks:
            parameters = fit(before, after, ref_masks[arm], train)
            reference = render(before, ref_masks[arm], parameters)
            mae = float(np.abs(reference.astype(np.int16) - after)[~train].mean())
            rendered[arm] = finish_spatial(target, render(target, target_masks[arm], parameters), STRENGTH)
            identity = fit(before, before, ref_masks[arm], train)
            np.testing.assert_array_equal(render(target, target_masks[arm], identity), target)
            evidence[arm] = {"reference_mae": mae, "identity": True,
                             "sha256": save(output / f"{name}-{arm}.png", rendered[arm])}
        truth = finish_spatial(target, photo(name, "on"), STRENGTH)
        masks = areas_for(target, boxes[name])
        for arm, image in rendered.items():
            scores = {area: measure(image, target, truth, mask) for area, mask in masks.items()}
            evidence[arm].update(scores=scores, passed=evidence[arm]["reference_mae"] <= 3 and passed_image(scores))
        key = f"{name}-from-{donor}-on"
        paired = checked_rgb(archived / f"{key}-paired.png", old["cases"][key]["known_pair"]["sha256"])
        product_path = archived / "13" / "cases" / name / f"{donor}-on.png"
        product_hash = workbench["13"]["outputs"][name][f"{donor}-on"]["output"]
        baseline_13 = checked_rgb(product_path, product_hash)
        strips[key] = {"13": baseline_13, "cubic": paired, **rendered, "desired": truth}
        cases[key] = evidence
    board_sha = panel(output / "compare.png", dict(sorted(strips.items())))
    json_to(output / "evidence.json", {"input_sha256": INPUT_SHA, "baseline_sha256": BASELINE_SHA,
                                     "board_sha256": board_sha, "cases": dict(sorted(cases.items()))})
    for name, evidence in sorted(cases.items()):
        print(name, {arm: info["passed"] for arm, info in evidence.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("archived", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.prepared, args.archived, args.output, args.reverse)
