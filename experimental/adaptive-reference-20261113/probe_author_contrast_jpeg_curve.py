"""Check the cost of applying the wrong known display curve to untagged-history JPEG."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import re
from pathlib import Path
import struct
from time import monotonic

import cv2
import numpy as np
from PIL import Image, JpegImagePlugin

from probe_author_contrast_equalizer import contrast_only, native_pair, read_source, source_files
from probe_author_contrast_precision import PARENT_SHA, export_original
from probe_author_contrast_resolution import CASES, PHASES
from probe_author_contrast_tone_inverse import BLEND, LAST, PARAMS, calibration, declared_curve, interpolate
from probe_author_contrast_tone_inverse import native, scene_values, working_file, working_profile
from probe_author_contrast_tone_order import PNG_SHA, module_orders, process_log
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels
from probe_darktable_info_balance import output_metrics, passed_image
from probe_equalizer_hue_replay import regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("author-contrast-jpeg-curve-protocol.md")
CALIBRATION_SHA = "a83525c2228b3dfc3b140143c1b222984f6adf8792e39c175a5e7089ab28b1a0"
CURVES = ("default", "soft")
SOFT = 1.2
DEFAULT_PARAMS = PARAMS.ljust(112, "0")


def jpeg_source(source, dest):
    with Image.open(source) as input_image:
        profile = input_image.info["icc_profile"]
    array = pixels(source)
    Image.fromarray(array).save(dest, format="JPEG", quality=95, subsampling=0, icc_profile=profile)
    with Image.open(dest) as image:
        if (image.mode != "RGB" or JpegImagePlugin.get_sampling(image) != 0 or image.getexif()
                or any("xmp" in key.lower() for key in image.info)):
            raise ValueError("JPEG must be 8-bit RGB with 4:4:4 sampling and no history metadata")
        return {"sha256": digest(dest), "size": list(image.size)}


def soft_curve(packet):
    values = struct.pack("<f", SOFT).hex() + DEFAULT_PARAMS[8:]
    row, = re.findall(rb'<rdf:li[^>]*darktable:operation="sigmoid"[^>]*>', packet, re.S)
    # Use the exact attribute order used in darktable-exported XMP history.
    attributes = (
        'darktable:num="1"', 'darktable:operation="sigmoid"', 'darktable:enabled="1"',
        'darktable:modversion="3"', f'darktable:params="{values}"', 'darktable:multi_name=""',
        'darktable:multi_name_hand_edited="0"', 'darktable:multi_priority="0"',
        'darktable:blendop_version="14"', f'darktable:blendop_params="{BLEND}"',
    )
    separator = "\n      "
    canonical = "<rdf:li" + separator + separator.join(attributes) + "/>"
    return packet.replace(row, canonical.encode("ascii"))


def check_curve(image, settings):
    intended, = re.findall(rb'<rdf:li[^>]*darktable:operation="sigmoid"[^>]*darktable:params="([^"]+)"',
                           settings, re.S)
    with Image.open(image) as opened:
        history = opened.info.get("XML:com.adobe.xmp", "")
    actual = re.findall(r'<rdf:li[^>]*darktable:operation="sigmoid"[^>]*darktable:params="([^"]+)"', history, re.S)
    if not actual or actual[-1].encode("ascii") != intended:
        raise ValueError(f"Native export did not apply the declared curve: {image}")
    return actual[-1][:8]


def mapped(cli, source, settings, profile, inverse, folder, reverse):
    folder.mkdir()
    jpeg = cv2.imread(str(source), cv2.IMREAD_UNCHANGED)
    if jpeg is None or jpeg.dtype != np.uint8 or jpeg.ndim != 3 or jpeg.shape[2] != 3 or max(jpeg.shape[:2]) < 4000:
        raise ValueError("Expected original-size RGB8 JPEG")
    rgb = np.empty(jpeg.shape, dtype=np.float32)
    capped = 0
    for start in range(0, len(jpeg), 48):
        part = jpeg[start:start + 48, :, ::-1]
        observed = part.reshape(-1, 3).astype(np.float32) * np.float32(LAST / 255)
        inferred = interpolate(inverse, observed)
        capped += int((inferred.max(axis=1) >= LAST - .01).sum())
        rgb[start:start + len(part)] = scene_values(inferred).reshape(part.shape)
    path = folder / "recovered.tif"
    working_file(path, rgb, profile)
    phases = tuple(reversed(PHASES)) if reverse else PHASES
    images, proof = {}, {}
    for phase in phases:
        output, info = native(cli, path, settings[phase], folder / phase, phase == "on", full=False)
        proof["curve_parameter"] = check_curve(output, settings[phase])
        images[phase] = pixels(output)
        proof[phase] = info
    return images, {"render": proof, "scene_cap_pixels": capped}


def with_pixel_source(cli, original, basic, settings, inverse, profile, arm, folder, reverse):
    source = folder / "input.jpg"
    input_proof = jpeg_source(original, source)
    arms = {"matched": arm}
    if arm == "soft":
        arms["default-guess"] = "default"
    names = tuple(reversed(arms)) if reverse else tuple(arms)
    result, proof = {}, {}
    for name in names:
        hypothesis = arms[name]
        result[name], proof[name] = mapped(cli, source, settings[hypothesis], profile, inverse[hypothesis],
                                           folder / name, reverse)
    direct = folder / "direct"
    direct.mkdir()
    result["direct"], proof["direct"] = native_pair(cli, source, basic, direct, reverse)
    return result, {"input": input_proof, "paths": proof}


def prepare_and_replay(cli, name, raw, png, raw_proof, png_proof, basic, settings, inverse, profile, out, reverse):
    out.mkdir()
    order = tuple(reversed(CURVES)) if reverse else CURVES
    references, rendered, receipts = {}, {}, {}
    for curve in order:
        folder = out / curve
        folder.mkdir()
        if curve == "default":
            prepared = png / name / "16/source/input.png"
            check(prepared, png_proof["native"]["16"]["input"]["sha256"])
        else:
            archive = folder / "raw-truth"
            archive.mkdir()
            _, truth_receipt = native_pair(cli, raw, settings[curve], archive, reverse)
            for phase in PHASES:
                check_curve(archive / phase / "native.png", settings[curve][phase])
                stages = list(process_log(archive / phase / "cli.log"))
                if "sigmoid" not in stages or (phase == "on" and stages.index("atrous") > stages.index("sigmoid")):
                    raise ValueError(f"Wrong edit/curve order in the RAW control: {stages}")
            prepared, _ = export_original(cli, raw, settings[curve]["off"], folder / "raw-source", 16)
            check_curve(prepared, settings[curve]["off"])
        rendered[curve], info = with_pixel_source(cli, prepared, basic, settings, inverse, profile, curve, folder, reverse)
        references[curve] = raw_proof if curve == "default" else (archive, truth_receipt["render"])
        receipts[curve] = info
    return rendered, receipts, references


def summarize(assets, original, expected, out, name):
    answers = {arm: {phase: finish_spatial(original, frames[phase], STRENGTH) for phase in PHASES}
               for arm, frames in assets.items()}
    masks = regions_for(name, original, expected)
    score = {arm: output_metrics(original, expected, frames, masks) for arm, frames in answers.items()}
    losses = {}
    for arm, values in score.items():
        losses[arm] = [[phase, region] for phase, rows in score["direct"]["results"].items()
                       for region in score["direct"]["passing_regions"] if passed_image({region: rows[region]})
                       and not passed_image({region: values["results"][phase][region]})]
    receipt = {}
    for arm, values in score.items():
        off_mae = values["results"]["off"]["whole"]["mae"]
        receipt[arm] = {"scores": values, "off_mae": off_mae,
                        "full_pass": bool(values["joint"] and off_mae <= .5),
                        "new_failed_regions_vs_direct": losses[arm],
                        "hashes": {p: save(out / f"{arm}-{p}.png", answers[arm][p]) for p in PHASES}}
    return receipt, answers


def run(base, cli, parent, png, previous, table, out, reverse):
    start = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, parent, png, previous, table, out)):
        raise ValueError("Native renderer needs absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    profile = working_profile(base)
    png_source = checked_json(png / "results.json", PNG_SHA)["cases"]
    raw_source = checked_json(parent / "results.json", PARENT_SHA)["targets"]
    default_proof = checked_json(previous / "results.json", CALIBRATION_SHA)["calibration"]
    inverse_table = previous / "calibration/inverse.npy"
    check(inverse_table, default_proof["inverse"])

    out.mkdir()
    _, _, edit = read_source(base, out)
    basic = {p: contrast_only(*edit, p == "on") for p in PHASES}
    order = module_orders(table)["native"]
    default = {p: declared_curve(basic[p], order).replace(PARAMS.encode("ascii"), DEFAULT_PARAMS.encode("ascii"))
               for p in PHASES}
    soft = {p: soft_curve(default[p]) for p in PHASES}
    soft_inverse, soft_proof = calibration(cli, soft["off"], profile, out / "calibration-soft")
    if soft_proof["inverse"] == default_proof["inverse"]:
        raise ValueError("Requested alternative did not change the calibrated curve")
    settings = {"default": default, "soft": soft}
    inverse = {"default": np.load(inverse_table, allow_pickle=False), "soft": soft_inverse}
    paths = source_files(base)
    names = tuple(reversed(CASES)) if reverse else CASES
    rendered = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {name: pool.submit(prepare_and_replay, cli, name, paths[name], png,
                                   (parent / name / "raw", raw_source[name]["native"]["raw"]["render"]), png_source[name],
                                   basic, settings, inverse, profile, out / name, reverse) for name in names}
        for name in names:
            rendered[name] = tasks[name].result()

    results, board = {}, {}
    for name in names:
        all_arms, proof, raw_refs = rendered[name]
        results[name] = {}
        for curve, arms in all_arms.items():
            folder = out / name / curve
            raw_folder, raw_proof = raw_refs[curve]
            original, raw_on = [checked_rgb(raw_folder / f"{p}.png", raw_proof[p]["pixels_sha256"]) for p in PHASES]
            if any(frame.shape != original.shape for images in arms.values() for frame in images.values()):
                raise ValueError(f"JPEG replay changed output dimensions: {name} {curve}")
            expected = finish_spatial(original, raw_on, STRENGTH)
            receipt, pictures = summarize(arms, original, expected, folder, name)
            row = {"reference_raw": raw_proof, "paths": proof[curve], "arms": receipt}
            results[name][curve] = row
            board[f"{name}/{curve}"] = {"input": original, "direct JPEG": pictures["direct"]["on"],
                                        **({"wrong curve": pictures["default-guess"]["on"]} if curve == "soft" else {}),
                                        "matched curve": pictures["matched"]["on"], "RAW answer": expected}
            print(name, curve, {arm: (round(v["off_mae"], 4), v["full_pass"]) for arm, v in receipt.items()}, flush=True)
    elapsed = monotonic() - start
    if elapsed > 600:
        raise TimeoutError("Exceeded fixed ten-minute budget")
    evidence = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "source": PNG_SHA,
                "raw_source": PARENT_SHA, "default_calibration_source": CALIBRATION_SHA,
                "calibration": {"default": default_proof, "soft": soft_proof},
                "board": panel(out / "compare.png", dict(sorted(board.items()))), "cases": results}
    (out / "results.json").write_text(json.dumps(evidence, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print(f"Completed in {elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "parent", "png", "previous", "table", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
