"""Test whether a finished reference rules out either known film transform."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import ConvexHull

from probe_negs_recipe_support import checked_lut, rgb, rgb_srgb
from probe_negs_same_exposure import PAIRS, STRENGTH, failures, measure, write_json
from probe_target_mirror_chroma import digest, panel
from spatial_render import finish_spatial


FILMS = {"before": "portra", "after": "ektar"}
EXCESS_RGB8 = 3.0
EXCESS_SHARE = .01
WORKBENCH = {
    "fixed": ("negs-same-exposure-fixed-a", "5f02f24a168c2543bfbf4aa85854c08303bd00c0a521fecc1795caa412dc1e9e"),
    "matched": ("negs-same-exposure-verified-a", "43bb7a1d28ce3107be091e892b222ae023f02e8d829afbfdbffa487793e9fee2"),
}
RECIPE_SHA = "63859930e53a7452ef11ec659942ccb9e802e03575811748241864d3230adbec"
LIGHT_SHA = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
MASKS = {
    "DSC_2498": "74906ba692682af76ef35bc77b93f3d93ea34b916f1ca37c30fbb9bc4c0e8b38",
    "IMG_0316": "0e84802cadc36260f4416cbececed30e019df5c33360aee6f49681d71283e6cd",
    "IMG_4416": "90e979e09bac82c50c3fa3f2db67777dd37f3912654c1bfc22e34337f5ee1dab",
}
REGIONS = ("whole", "face", "pale")


def checked(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"Frozen data changed: {path}")
    return path


def load_json(path, checksum):
    return json.loads(checked(path, checksum).read_bytes())


def hue_support(table):
    if (table < 0).any() or (table > 1).any():
        raise ValueError("Expected finite, bounded sRGB CUBE output nodes")
    facets = ConvexHull(table * 255).equations
    return facets / np.linalg.norm(facets[:, :3], axis=1)[:, None]


def readout(frame, hulls):
    pixels, weights = np.unique(frame.reshape(-1, 3), axis=0, return_counts=True)
    readings = {}
    count = int(weights.sum())
    for name, facets in hulls.items():
        high = np.concatenate([
            (group @ facets[:, :3].T + facets[:, 3]).max(axis=1)
            for group in np.array_split(pixels.astype(np.float64), max(1, (len(pixels) + 2047) // 2048))
        ])
        large = int(weights[high > EXCESS_RGB8].sum())
        readings[name] = dict(outside=large, pixels=count,
                              share=large / count, max_violation=float(high.max()),
                              excluded=large >= EXCESS_SHARE * count)
    compatible = [name for name, data in readings.items() if not data["excluded"]]
    return dict(readings=readings, compatible=compatible, choice=compatible[0] if len(compatible) == 1 else None,
                status={0: "outside_both", 1: "unique", 2: "ambiguous"}[len(compatible)])


def encode_jpeg(frame):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, "JPEG", quality=85, subsampling=2)
    return np.array(Image.open(buffer))


def run(base, output, reverse=False):
    start = monotonic()
    recipe_root = base / "negs-recipe-support-confirmed-a"
    recipe = load_json(recipe_root / "results.json", RECIPE_SHA)
    chart_root = base / "negs-recipe-support-fixed-render" / "a"
    chart_receipt_path = chart_root.parent / "render-receipt.json"
    chart_receipt = load_json(chart_receipt_path, recipe["manual_chart"]["receipt_sha256"])
    hulls, positives = {}, {}
    for role, name in FILMS.items():
        lut = checked(chart_root / f"chart-{role}.cube", recipe["manual_chart"]["measurements"][role]["lut_sha256"])
        hulls[name] = hue_support(checked_lut(lut))
    for role, name in FILMS.items():
        filename = f"chart-{role}.jpg"
        source = checked(chart_root / filename, chart_receipt["files"][filename]["sha256"])
        chart = rgb_srgb(source).reshape(16, 16, 32, 16, 3)
        chart = np.median(chart[:, 4:12, :, 4:12], axis=(1, 3))
        positives[name] = readout(chart, hulls)

    images = {}
    workbench = {}
    for kind, (folder, checksum) in WORKBENCH.items():
        root = base / folder
        workbench[kind] = (root, load_json(root / "results.json", checksum))
        for donor, _ in PAIRS:
            for role, name in FILMS.items():
                path = checked(root / "inputs" / f"{donor}-{role}.png",
                               workbench[kind][1]["inputs"][donor][role]["png_sha256"])
                frame = rgb(path)
                images[(kind, donor, name, "png")] = frame
                images[(kind, donor, name, "jpeg85")] = encode_jpeg(frame)
    lights = base / "shared-warm-look-shading-bend-a"
    light_receipt = load_json(lights / "inputs.json", LIGHT_SHA)
    controls = {}
    for study in ("mit", "gros", "beyond_rgb"):
        for codec in ("png", "jpeg"):
            for key, record in light_receipt[study][codec].items():
                path = checked(lights / "inputs" / study / codec / f"{key}.{codec}", record["input"])
                controls[f"{study}/{codec}/{key}"] = readout(rgb(path), hulls)

    ordered = list(images.keys())
    evaluations = {key: readout(images[key], hulls) for key in (reversed(ordered) if reverse else ordered)}
    counts = {}
    for kind in WORKBENCH:
        for codec in ("png", "jpeg85"):
            matching = [(key, evaluations[key]) for key in ordered if key[0] == kind and key[3] == codec]
            correct = sum(v["choice"] == k[2] for k, v in matching)
            wrong = sum(v["choice"] is not None and v["choice"] != k[2] for k, v in matching)
            counts[f"{kind}/{codec}"] = dict(total=len(matching), correct=correct, wrong=wrong,
                ambiguous=sum(v["status"] == "ambiguous" for _, v in matching),
                outside_both=sum(v["status"] == "outside_both" for _, v in matching))
    output.mkdir()
    files = {}
    boards = {}
    for kind, (root, prior) in workbench.items():
        receipt = json.loads(checked(root / "render-receipt.json", prior["receipt_sha256"]).read_bytes())
        for donor, target in PAIRS:
            key = f"{kind}/{target}"
            selection = evaluations[(kind, donor, "ektar", "png")]["choice"]
            baseline = checked(root / "13" / "cases" / target / "after.png",
                               receipt["ordinary"]["13"]["outputs"][target]["after"]["output"])
            replay = recipe_root / f"{target}-recipe.png"
            if kind == "fixed":
                checked(replay, recipe["cases"][target]["arms"]["recipe"]["sha256"])
            chosen = selection if kind == "fixed" else None
            frame = rgb(replay if chosen == "ektar" else baseline)
            out = output / f"{kind}-{target}.png"
            Image.fromarray(frame).save(out)
            files[key] = dict(input_reference=donor, selection=selection, source="recipe" if chosen=="ektar" else "13",
                              sha256=digest(out))
    write_json(output / "render-receipt.json", files)

    replay_passes = 0
    for kind, (root, prior) in workbench.items():
        for donor, target in PAIRS:
            key = f"{kind}/{target}"
            original = images[(kind, target, "portra", "png")]
            expected = finish_spatial(original, images[(kind, target, "ektar", "png")], STRENGTH)
            np.testing.assert_array_equal(expected, rgb(root / f"expected-{target}.png"))
            frame = rgb(output / f"{kind}-{target}.png")
            with np.load(checked(root / f"areas-{target}.npz", MASKS[target])) as masks:
                if set(masks.files) != set(REGIONS) or any(mask.shape != original.shape[:2] for mask in masks.values()):
                    raise ValueError(f"Invalid score regions: {target}")
                rows = {name: measure(frame, original, expected, masks[name]) for name in REGIONS}
            failed = failures({**prior["results"][target]["scores"], "replay": rows})
            files[key]["scores"] = rows
            files[key]["failed_checks"] = failed
            replay_passes += kind == "fixed" and files[key]["source"] == "recipe" and not failed
            boards[key] = {"reference": images[(kind, donor, "ektar", "png")],
                           "input": original, "actual": frame, "expected": expected}
    false_open = sum(v["choice"] is not None for v in controls.values())
    passed = (all(not positives[name]["readings"][name]["excluded"] for name in FILMS.values())
              and all(c["correct"] >= (5 if name.startswith("fixed") else 4) and not c["wrong"]
                      for name, c in counts.items())
              and false_open == 0 and replay_passes >= 2)
    result = dict(passed=passed, threshold=dict(rgb8=EXCESS_RGB8, share=EXCESS_SHARE), chart=positives,
                  counts=counts, reads={"/".join(key): evaluations[key] for key in ordered},
                  open_selected=false_open, open_controls=controls, replay_passes=int(replay_passes), outputs=files,
                  comparison_sha256=panel(output / "comparison.png", boards))
    write_json(output / "results.json", result)
    print(f"{len(images)} film inputs, {len(controls)} other controls, {replay_passes} replay passes, {monotonic()-start:.2f}s")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
