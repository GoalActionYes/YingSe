"""Compare authored window- and wall-based white balance through both workbenches."""

from argparse import ArgumentParser
from hashlib import sha1
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageOps
import torch

from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_portrait_author_tonal_edits import LINUS, measure_chroma
from probe_portrait_published_edits import diagnose_alignment, source_areas, stats
from probe_target_mirror_chroma import STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13, stable
from spatial_render import finish_spatial
from triplet_color import to_srgb


HOST = "https://d2x313g9lpht1q.cloudfront.net/original/3X"
SOURCE = "https://discuss.pixls.us/t/an-open-source-portrait-mairi/220"
ASSETS = {
    "camera": ("7/4/749382af89345215ac6fc4315c2bf6909329dfaf", 91427,
               "4398262c2c084c2ce6d193dd7380f9fedea88c3139be126ddbc42f98bc90b1e8"),
    "window": ("4/c/4c80eb671cfc9324d0bd4f658688f4b28eed57dd", 91924,
               "7b42f9732a093e43c3fd5598eea91f80b27e323171b27aafe597d1832cdfb495"),
    "wall": ("c/7/c7d0e0c49f9602df5ca6b7d7433692cceb9a4f25", 92153,
             "731c631c8a6ed41cbdcb44b4cb35c23d55acb9918e090e256236693a97563739"),
}
BUDGET = 240


def sources(folder):
    photos, records = {}, {}
    for role, (suffix, size, fingerprint) in ASSETS.items():
        path = folder / f"{role}.jpg"
        if path.stat().st_size != size or digest(path) != fingerprint:
            raise ValueError(f"Changed frozen authored image: {role}")
        if sha1(path.read_bytes()).hexdigest() != suffix.split("/")[-1]:
            raise ValueError(f"Authored file failed the CDN hash: {role}")
        with Image.open(path) as image:
            if image.format != "JPEG":
                raise ValueError("Expected an original published JPEG")
            ready, preparation = to_srgb(ImageOps.exif_transpose(image).convert("RGB"))
            photos[role] = np.asarray(ready)
            records[role] = dict(url=f"{HOST}/{suffix}.jpeg", bytes=size, sha256=fingerprint,
                                 width=ready.width, height=ready.height, preparation=preparation)
    return photos, records


def aligned(row):
    return (row["same_coordinates"] and row["gradient_cosine"] >= .95
            and max(map(abs, row["shift"])) <= .5 and row["phase_response"] >= .5)


def common_interior(*images):
    return np.logical_and.reduce([np.all((img >= 16) & (img <= 239), axis=-1) for img in images])


def endpoint_measurement(neutral, warm):
    interior = common_interior(neutral, warm)
    measured = stats(neutral, warm, {"common": interior})["common"] if interior.any() else None
    return interior, dict(coverage=float(interior.mean()), rgb=measured,
                          chroma=measure_chroma(neutral, warm, {"common": interior})["common"])


def mae(expected, actual):
    return float(np.abs(np.subtract(expected, actual, dtype=np.int16)).mean())


def fit_rgb_gain(neutral, warm, interior):
    y, x = np.ogrid[:neutral.shape[0], :neutral.shape[1]]
    selected = (x//16 + y//16) % 2 == 0
    fit, check = interior & selected, interior & ~selected
    log_ratio = np.log(linear_rgb(warm[fit]) / linear_rgb(neutral[fit]))
    gain = np.exp(np.median(log_ratio, axis=0))
    fitted = encode(linear_rgb(neutral[check])*gain)
    error, identity = mae(warm[check], fitted), mae(warm[check], neutral[check])
    return gain, dict(gain=gain.tolist(), fit_pixels=int(fit.sum()), check_pixels=int(check.sum()),
                      held_out_mae=error, identity_mae=identity, admitted=error <= 2. and error < identity)


def warmth_projection(neutral, warm, target, expected, masks):
    predicted = np.subtract(warm, neutral, dtype=np.int16)
    model = np.subtract(expected, target, dtype=np.int16)
    actual = predicted[..., 0] - predicted[..., 2]
    desired = model[..., 0] - model[..., 2]
    out = {}
    for label, mask in masks.items():
        response, cue = actual[mask].astype(float), desired[mask].astype(float)
        if np.abs(cue).mean() >= 1.:
            projection = float((response @ cue) / (cue @ cue))
        else:
            projection = None
        out[label] = dict(reference_gain_projection=projection,
                          predicted_rb_mae=float(np.abs(response-cue).mean()),
                          proxy_rb_abs=float(np.abs(cue).mean()))
    return out


def make_cases(base, out, references):
    _, _, gros, masks, _ = cohorts(base)["gros"]
    linus = read_export(base / "portrait-published-edits-a/linus/first.png", LINUS, (2200, 1866, 3))
    targets = {"gros": (gros, masks), "linus": (linus, source_areas(linus))}
    work = out / "inputs"
    work.mkdir()
    ref = {role: Picture(work / f"{role}.png", save(work / f"{role}.png", pixels))
           for role, pixels in references.items()}
    cases = {family: Case(Picture(work / f"{family}.png", save(work / f"{family}.png", pixels)), ref, {})
             for family, (pixels, _) in targets.items()}
    return cases, targets


def compare_cases(out, targets, refs, receipts, gain=None):
    comparisons = {}
    for family, (target, masks) in targets.items():
        box = {"target": {"original": target}, "reference": refs}
        record, versions = {}, {}
        expected = (finish_spatial(target, encode(linear_rgb(target)*gain), STRENGTH)
                    if gain is not None else None)
        if expected is not None:
            box["target"]["gain proxy"] = expected
        for version, outputs in receipts.items():
            target_hash = outputs["targets"][family]
            same_name = out / version / f"identity-{target_hash}.png"
            same = read_export(same_name, outputs["identities"][target_hash], target.shape)
            np.testing.assert_array_equal(same, target)
            frames = {role: read_export(out / version / "cases" / family / f"{role}.png", row["output"], target.shape)
                      for role, row in outputs["outputs"][family].items()}
            versions[version] = frames
        common = common_interior(*(frames[role] for frames in versions.values() for role in ("window", "wall")))
        coverage = {zone: float(common[mask].mean()) for zone, mask in masks.items()}
        shared = {zone: common & mask for zone, mask in masks.items() if coverage[zone] >= .5}
        for version, frames in versions.items():
            original, changed = frames["window"], frames["wall"]
            item = dict(window_to_wall=stats(original, changed, masks),
                        chroma=measure_chroma(original, changed, masks),
                        common_rgb=stats(original, changed, shared),
                        common_chroma=measure_chroma(original, changed, shared))
            if expected is not None:
                item["proxy"] = warmth_projection(original, changed, target, expected, masks)
            if "camera" in frames:
                item["camera_to_window"] = stats(frames["camera"], original, masks)
            box[version] = frames
            record[version] = item
        comparisons[family] = dict(board=panel(out / f"{family}.png", box), versions=record, common_coverage=coverage)
    return comparisons


def run(base, source, out):
    start = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("This comparison requires the existing 80 percent strength")
    photos, identity = sources(source)
    out.mkdir()
    pairs = {role: diagnose_alignment(photos["window"], photos[role]) for role in ("wall", "camera")}
    pair_measured, accepted = None, False
    if aligned(pairs["wall"]):
        interior, pair_measured = endpoint_measurement(photos["window"], photos["wall"])
        accepted = (pair_measured["coverage"] >= .5
                    and pair_measured["chroma"]["signed_red_blue"] >= .005)
    study = dict(author_source=SOURCE, assets=identity, geometry=pairs, source_delta=pair_measured,
                 admitted=accepted, comparison={})
    if accepted:
        gain, holdout = fit_rgb_gain(photos["window"], photos["wall"], interior)
        study["held_out_gain_fit"] = holdout
        refs = {role: img for role, img in photos.items() if role != "camera" or aligned(pairs["camera"])}
        cases, targets = make_cases(base, out, refs)
        receipts = {}
        for version, launch in (("stable", stable), ("13", research13)):
            folder = out / version
            folder.mkdir()
            with serving(launch(folder / "session")) as server:
                receipts[version] = export_cases(server, folder, cases)
                record_routes(folder / "session", receipts[version])
        json_to(out / "exports.json", receipts)
        study["exports"] = digest(out / "exports.json")
        study["comparison"] = compare_cases(out, targets, refs, receipts, gain if holdout["admitted"] else None)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Authored-white-balance probe exceeded its run budget")
    study["script"] = digest(Path(__file__))
    study["protocol"] = digest(Path(__file__).with_name("portrait-white-balance-choice-protocol.md"))
    json_to(out / "results.json", study)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for param in ("base", "source", "out"):
        parser.add_argument(param, type=Path)
    args = parser.parse_args()
    start = monotonic()
    run(args.base, args.source, args.out)
    print(f"Elapsed: {monotonic()-start:.2f} seconds")
