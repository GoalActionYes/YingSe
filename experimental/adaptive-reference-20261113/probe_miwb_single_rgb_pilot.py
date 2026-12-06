"""Compare official raw-rendered WB presets against proxies from one sRGB image."""

from argparse import ArgumentParser
import importlib.util
from pathlib import Path

import numpy as np
from PIL import Image
import torch

from probe_luma_chroma_decouple import linear
from probe_lightstage_face_intake import display
from probe_lutbench_shared_look_coverage import measure
from probe_lsmi_daylight_switch_warmth import capture, REGIONS
from probe_shared_local_warmth import rectangles
from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save


SOURCE = {
    "model.py": "519be75c1ce3ae2dea8f89ffd0c9e191ed3b48282f8be6943ce585c57f867aff",
    "LICENSE": "67720d78e0218b9d6432401babbf1aafb9075430ce1accf30ab4b6905f6891f0",
    "transformerwb_nikon_rgb_lsmi.pth": "58e243e5dd0e6d4f9ab66307105c81087c1c7172f9a8bbfd4fb9bef6a51d473b",
}
RECEIPT = "792cdf52a4d8b73e1659768f8891cc0d6f9587fe8b7b5869cbe3e68a5e462ada"
PRESETS = dict(D="daylight", S="shade", C="cloudy", T="tungsten", F="fluorescent")
SCENES = ("Place931", "Place954")
STATES = ("12", "13")
GAINS = np.array([1.10, 1.02, .93])
PROTOCOL = Path(__file__).with_name("miwb-single-rgb-pilot-protocol.md")


def load_model(source):
    for name, identity in SOURCE.items():
        if digest(source / name) != identity:
            raise ValueError(f"Changed public dependency: {name}")
    spec = importlib.util.spec_from_file_location("public_miwb", source / "model.py")
    code = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(code)
    model = code.TransformerWB(device="cpu", P=15)
    model.load_state_dict(torch.load(source / "transformerwb_nikon_rgb_lsmi.pth",
                                     map_location="cpu", weights_only=True), strict=True)
    return model.eval().requires_grad_(False)


def fit_camera(calibration):
    sample = {tag: image[::6, ::6].reshape(-1, 3) for tag, image in calibration.items()}
    base = sample["D"]
    fits = {}
    for tag in PRESETS:
        if tag == "D":
            continue
        output = sample[tag]
        valid = ((base >= 4) & (base <= 251) & (output >= 4) & (output <= 251)).all(axis=-1)
        x = np.column_stack((base[valid] / 255., np.ones(valid.sum())))
        coefficients, _, rank, _ = np.linalg.lstsq(x, output[valid] / 255., rcond=None)
        if rank != 4:
            raise ValueError(f"No calibrated RGB span for preset {tag}")
        fits[tag] = coefficients
    return fits


def warm(image):
    return display(linear(image) * GAINS)


def approximate(daylight, coefficients):
    pixels = np.concatenate((daylight / 255., np.ones(daylight.shape[:2] + (1,))), axis=-1)
    return {"D": daylight, **{
        tag: np.rint((pixels @ matrix).clip(0, 1) * 255).astype(np.uint8)
        for tag, matrix in coefficients.items()
    }}


@torch.inference_mode()
def infer(model, images):
    tensors = {role: torch.from_numpy(images[tag].copy()).permute(2, 0, 1)[None].float() / 255.
               for tag, role in PRESETS.items()}
    result = model(tensors)[0].permute(1, 2, 0).numpy()
    assert np.isfinite(result).all()
    return np.rint(np.clip(result, 0, 1) * 255).astype(np.uint8)


def score(frame, neutral, added, daylight, areas):
    desired = warm(daylight)
    valid = np.logical_and.reduce([((image >= 4) & (image <= 251)).all(axis=-1)
                                   for image in (daylight, neutral, desired)])
    result = {}
    for zone, area in areas.items():
        coverage = float(valid[area].mean())
        cc = measure(frame, daylight, neutral, area & valid)
        style = measure(added, daylight, desired, area & valid, before=frame)
        projection = style.get("projection")
        result[zone] = {"coverage": coverage, "cc": cc, "warm": style,
                        "cc_pass": coverage >= .8 and cc["available"] and cc["mae"] <= 3,
                        "warm_pass": coverage >= .8 and projection is not None and .75 <= projection <= 1.25
                        and style["mae"] <= 3}
    return result


def run(base, out, reverse):
    source = base / "miwb-preset-pilot-20261206"
    receipt = checked_json(source / "receipt.json", RECEIPT)
    regions = checked_json(Path(__file__).with_name("lsmi-daylight-switch-warmth-regions.json"), REGIONS)
    frames = {
        case: {tag: capture(source / f"{case}-{tag}.png", entry)[0] for tag, entry in files.items()}
        for case, files in receipt["cases"].items()
    }
    assert set(frames) == {f"{scene}_{code}" for scene in SCENES for code in STATES}
    torch.set_num_threads(2)
    model = load_model(source)
    out.mkdir()
    scores, boards = {}, {}
    for scene in sorted(SCENES, reverse=reverse):
        donor, = set(SCENES) - {scene}
        fits = fit_camera(frames[f"{donor}_12"])
        areas = rectangles(frames[f"{scene}_12"]["D"].shape, {
            name: regions["scenes"][scene][name] for name in ("wall_left", "protect")
        })
        areas["whole"] = np.ones_like(areas["wall_left"])
        output = {}
        scores[scene] = {"calibration_scene": donor, "frames": {}, "light_change": {}}
        for state in STATES:
            key = f"{scene}_{state}"
            exact = frames[key]
            day, neutral = (exact[tag] for tag in ("D", "GT"))
            proxy = approximate(day, fits)
            positives = {tag: warm(exact[tag]) for tag in PRESETS}
            versions = {"daylight": (day, warm(day)),
                        "five-native": (infer(model, exact), infer(model, positives)),
                        "single-rgb": (infer(model, proxy), infer(model, approximate(warm(day), fits)))}
            output[state] = versions
            scores[scene]["frames"][state] = {
                "preset_mae": {tag: float(np.abs(approx.astype(np.int16) - exact[tag]).mean())
                               for tag, approx in proxy.items()},
                "scores": {arm: score(frame, neutral, edited, day, areas) for arm, (frame, edited) in versions.items()},
                "hashes": {arm: [save(out / f"{key}-{arm}-{role}.png", image)
                                 for role, image in zip(("off", "on"), pair, strict=True)]
                           for arm, pair in versions.items()}
            }
            boards[key] = {"daylight": day, "actual five": versions["five-native"][0],
                           "from one": versions["single-rgb"][0], "published target": neutral}
        for arm in output["12"]:
            first, second = (output[state][arm][0] for state in STATES)
            scores[scene]["light_change"][arm] = {
                zone: float(np.abs(second[mask].astype(np.int16) - first[mask]).mean()) for zone, mask in areas.items()
            }
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL), "receipt_sha256": RECEIPT,
                                   "dependencies": SOURCE, "regions_sha256": REGIONS,
                                   "cases": dict(sorted(scores.items())),
                                   "board_sha256": panel(out / "compare.png", dict(sorted(boards.items())))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
