"""Compare single-reference exports and paired replay for published Classic Chrome variants."""
from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_commons_authored_portrait_replay import admit, replay
from probe_gros_local_editor_channel import serving
from probe_pd1_workbench import measure, passed_image, score
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, STABLE_SHA, export_cases, research13, stable,
)
from segment import LABELS, Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("fuji-classic-chrome-protocol.md")
SOURCES = {
    "portrait-off.jpg": (
        "https://fujifilm-x.b-cdn.net/wp-content/uploads/2021/03/LEARNING_CENTREProviaStandard_winslow.jpg",
        "2cf3fdfc82ec9a47ff65925db2b9e49449f5d29673db7d13c3e3e78efab71014",
    ),
    "portrait-on.jpg": (
        "https://fujifilm-x.b-cdn.net/wp-content/uploads/2021/03/LEARNING_CENTREClassicChrome_winslow.jpg",
        "3b380dc7a51356d20fb3720e1b006a59adc87ada43f7bf00a19027a0bc3ad373",
    ),
    "cherry-off.jpg": (
        "https://blog.hisway306.jp/wp-content/uploads/2018/04/40598478864_487a79a5b8_c.jpg",
        "6fc39ebcc11e3e3b51b08addd66221a0746d8bf5ceebff6d47c5c70f6fa4fa91",
    ),
    "cherry-on.jpg": (
        "https://blog.hisway306.jp/wp-content/uploads/2018/04/40598488854_a5a60c2dcb_cchrome.jpg",
        "1d301f211947c9f53ecd521716bee7102500a9854ec5bcd68e7ec48c7f25a631",
    ),
    "hk-metal-off.jpg": (
        "https://fujilove.com/wp-content/uploads/2020/07/DSF29001_2500x.jpg",
        "2bf2c26c7abb949558836cf95589f4d2dfd568e086754b996aee58544c79910b",
    ),
    "hk-metal-on.jpg": (
        "https://fujilove.com/wp-content/uploads/2020/07/DSF2900_2500x.jpg",
        "75e060d9aa450bd044a8a4ad3215beed8d6e88cfd50935f00ae44621cc56ae86",
    ),
    "hk-yellow-off.jpg": (
        "https://fujilove.com/wp-content/uploads/2020/07/DSF2773_2500x.jpg",
        "4b2b79a870fe6072f14a46d6a861ed5d14a8c6b27e34c44914c5d35a9766400c",
    ),
    "hk-yellow-on.jpg": (
        "https://fujilove.com/wp-content/uploads/2020/07/DSF27731_2500x.jpg",
        "ecfbbff0e9f44fb3247f23052da85ebf012e48562ea1dd3030106186bc7fdbcb",
    ),
}
DIRECTIONS = (
    ("hk-yellow", "hk-metal"), ("hk-metal", "hk-yellow"),
    ("portrait", "cherry"), ("cherry", "portrait"),
)


def load_images(source, inputs):
    frames, pictures, identities = {}, {}, {}
    for name, (url, expected_hash) in SOURCES.items():
        path = source / name
        if digest(path) != expected_hash:
            raise ValueError(f"Changed published image: {name}")
        with Image.open(path) as original:
            if original.format != "JPEG" or original.mode != "RGB":
                raise ValueError(f"Expected a published RGB JPEG: {name}")
            profile = original.info.get("icc_profile")
            identities[name] = {
                "url": url, "sha256": expected_hash, "bytes": path.stat().st_size,
                "dimensions": list(original.size), "has_icc": bool(profile),
            }
            image = ImageOps.exif_transpose(original)
            if profile:
                image = ImageCms.profileToProfile(
                    image, ImageCms.ImageCmsProfile(BytesIO(profile)),
                    ImageCms.createProfile("sRGB"), outputMode="RGB",
                )
            size = tuple(round(side * 768 / max(image.size)) for side in image.size)
            pixels = np.asarray(image.resize(size, Image.Resampling.BICUBIC))
        case, state = path.stem.rsplit("-", 1)
        frames.setdefault(case, {})[state] = pixels
        prepared = inputs / (path.stem + ".png")
        pictures.setdefault(case, {})[state] = Picture(prepared, save(prepared, pixels))
    return frames, pictures, identities


def geometry(pair):
    before, after = pair["off"], pair["on"]
    whole, passed = admit(before, after)
    if not passed:
        return {"whole": whole, "passed": False}
    h, w = before.shape[:2]
    crops = ((slice(0, h // 2), slice(0, w // 2)),
             (slice(0, h // 2), slice(w // 2, w)),
             (slice(h // 2, h), slice(0, w // 2)),
             (slice(h // 2, h), slice(w // 2, w)))
    quadrants = [admit(before[crop], after[crop]) for crop in crops]
    return {"whole": whole, "quadrants": [result for result, _ in quadrants],
            "passed": all(ok for _, ok in quadrants)}


def areas(original, name):
    lightness = cv2.transform(original.astype(np.float32), np.array([[.2126, .7152, .0722]], np.float32))
    high = original.max(axis=-1)
    masks = {"whole": np.ones(original.shape[:2], dtype=bool),
             "bright_neutral": (lightness >= 140) & (high <= 250) & ((high - original.min(axis=-1)) <= 12)}
    if name == "portrait":
        segmenter = Segmenter()
        try:
            probabilities, _ = segmenter.predict(original)
            masks["face_skin"] = probabilities[..., LABELS.index("face_skin")] >= .70
        finally:
            segmenter.close()
    return masks


def paired_result(target, reference, frames, masks, out):
    original = frames[target]["off"]
    known = frames[reference]
    frame, fit = replay(known["off"], known["on"], original)
    result = {"fit": fit, "passed": False}
    if frame is None:
        return result
    expected = finish_spatial(original, frames[target]["on"], STRENGTH)
    result["regions"] = {zone: measure(frame, original, expected, mask) for zone, mask in masks.items()}
    result["passed"] = passed_image(result["regions"])
    result["png_sha256"] = save(out / f"{target}-paired.png", frame)
    result["board_sha256"] = panel(out / f"{target}-paired-compare.png", {
        "paired control": {"reference Provia": known["off"], "reference Chrome": known["on"],
                           "target Provia": original, "paired result": frame, "desired 80%": expected},
    })
    return result


def run(source, out, reverse):
    torch.set_num_threads(2)
    inputs = out / "inputs"
    inputs.mkdir(parents=True, exist_ok=False)
    frames, pictures, identities = load_images(source, inputs)
    registration = {case: geometry(pair) for case, pair in frames.items()}
    directions = tuple(reversed(DIRECTIONS)) if reverse else DIRECTIONS
    cases = {target: Case(pictures[target]["off"], pictures[reference], {})
             for target, reference in directions if registration[target]["passed"] and registration[reference]["passed"]}
    report = {"protocol_sha256": digest(PROTOCOL), "strength": STRENGTH,
              "models": {"1.3": STABLE_SHA, "13": CHECKPOINT},
              "sources": identities, "registration": registration, "cases": {}}
    if cases:
        receipts = {}
        for name, factory in (("1.3", stable), ("13", research13)):
            root = out / name
            root.mkdir()
            with serving(factory(root)) as server:
                receipts[name] = export_cases(server, root, cases)
        json_to(out / "exports.json", receipts)
        for target, reference in DIRECTIONS:
            if target not in cases:
                continue
            masks = areas(frames[target]["off"], target)
            actual = score(target, reference, frames, masks, receipts, out)
            for version in ("1.3", "13", "13 half"):
                row = actual[version]
                row["increment_passed"] = passed_image(row["increment"])
                row["joint_passed"] = row["negative_passed"] and row["positive_passed"] and row["increment_passed"]
            report["cases"][target] = {"reference": reference, "single": actual,
                                        "paired": paired_result(target, reference, frames, masks, out)}
    json_to(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
