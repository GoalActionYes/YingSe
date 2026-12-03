"""Cross existing authored portrait targets with two independent published flash comparisons."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms
from pypdf import PdfReader
import torch

from probe_fuji_classic_chrome import areas, geometry
from probe_gros_local_editor_channel import serving
from probe_lutbench_shared_look_coverage import measure
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, STABLE_SHA, export_cases, read_export, research13, stable
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("commons-softbox-crossed-protocol.md")
ORIGINALS = {
    "morrowless-softbox.jpg": "b8c954ffed1a8d7244d017d7616010874f86b2421d756ade2bd4a2366b991c9a",
    "murmann-author.pdf": "86c04dd1e17f8d046c8c866c01dd664fbbce1c78ac124464f7ef615a5396de41",
    "murmann-bounce.pdf": "d9174321e2807b2b006790ecb941949c608201246e5bb10f1247822669f1f301",
}
FIGURE = "a29e0775a9f3f44b682ae5f25c9bf2d9a7beea6d6e17f075279e1aa14cd18018"
CROPS = {
    "outdoor": {"base": (0, 324, 2592, 3888), "lit": (2592, 324, 5184, 3888)},
    "curtain": {"base": (0, 0, 491, 328), "lit": (501, 0, 992, 328)},
}
PRIOR_SHA = "320022fc33066230ecbcf15468e365f1b4fc768933cc3131ed59b3fa1e76f6b9"
EXPORT_SHA = "ae3f7f0c8072062dfaf4458336c89a92c7ec27f644e24490f58100cc7af858d2"
MODELS = {"1.3": STABLE_SHA, "13": CHECKPOINT}


def photos(source, out):
    out.mkdir(parents=True)
    for name, identity in ORIGINALS.items():
        if digest(source / name) != identity:
            raise ValueError(f"Changed source: {name}")
    author = PdfReader(source / "murmann-author.pdf").pages[6].images
    library = PdfReader(source / "murmann-bounce.pdf").pages[7].images
    key = ("/Fm1", "/Im0")
    extracted, corroborating = author[key], library[key]
    if extracted.data != corroborating.data or extracted.image.size != (993, 380):
        raise ValueError("Embedded panels differ across the author and MIT copies")
    native = out / "curtain-publication.jpg"
    native.write_bytes(extracted.data)
    if digest(native) != FIGURE:
        raise ValueError("Changed embedded Figure 10")
    with Image.open(source / "morrowless-softbox.jpg") as file:
        icc = ImageCms.ImageCmsProfile(BytesIO(file.info["icc_profile"]))
        outdoor = ImageCms.profileToProfile(file, icc, ImageCms.createProfile("sRGB"), outputMode="RGB")
    frames, pictures, verified = {}, {}, {}
    for family, montage in (("outdoor", outdoor), ("curtain", extracted.image)):
        if montage.mode != "RGB":
            raise ValueError(f"Expected RGB in {family}")
        frames[family], pictures[family] = {}, {}
        for role, box in CROPS[family].items():
            pixels = np.asarray(montage.crop(box))
            path = out / f"{family}-{role}.png"
            pictures[family][role] = Picture(path, save(path, pixels))
            frames[family][role] = pixels
        skin = {role: int(areas(frame, "portrait")["face_skin"].sum()) for role, frame in frames[family].items()}
        if min(skin.values()) < 128:
            raise ValueError(f"Missing measurable face region in {family}")
        info = geometry({"off": frames[family]["base"], "on": frames[family]["lit"]})
        for key, frame in frames[family].items():
            print("source", family, key, frame.shape, skin[key], flush=True)
        verified[family] = {"registration": info, "skin_pixels": skin, "crops": CROPS[family]}
    return frames, pictures, verified


def read_refs(prior, exports, archive, pictures, reverse):
    cases = {}
    targets = sorted(prior["results"], reverse=reverse)
    for name in targets:
        old_identity = exports["13"]["targets"][name]
        source = archive / "inputs" / f"{name}-off.png"
        cases[name] = Case(Picture(source, old_identity), {
            f"{family}-{role}": picture for family, states in pictures.items() for role, picture in states.items()
        }, {})
    return cases


def drift(before, after, mask):
    return float(np.abs(np.subtract(before[mask], after[mask], dtype=np.int16)).mean())


def score_regions(photo, desired, mapped, masks):
    off, on = mapped["base"], mapped["lit"]
    return {zone: {"base_rgb8": drift(off, photo, mask), "lit_rgb8": drift(on, photo, mask),
                   "switch_rgb8": drift(on, off, mask),
                   "switch_vs_author": measure(on, photo, desired, mask, before=off)}
            for zone, mask in masks.items()}


def evaluate(out, archive, frames, cases, receipts, old, prior):
    results = {}
    for name, case in sorted(cases.items()):
        photo = checked_rgb(case.target.path, case.target.sha256)
        desired = read_export(archive / f"{name}-expected-80.png", prior["results"][name]["scores"]["expected_80_sha256"],
                               photo.shape)
        masks = areas(photo, "portrait")
        if any(int(mask.sum()) != prior["pair_registration"][name]["mask_pixels"][zone]
               for zone, mask in masks.items()):
            raise ValueError(f"Changed old measurement regions: {name}")
        results[name] = {}
        actual = {}
        for mode, receipt in receipts.items():
            target = receipt["targets"][name]
            identity = read_export(out / mode / f"identity-{target}.png", receipt["identities"][target], photo.shape)
            np.testing.assert_array_equal(identity, photo)
            actual[mode] = {
                role: read_export(out / mode / "cases" / name / f"{role}.png", row["output"], photo.shape)
                for role, row in receipt["outputs"][name].items()
            }
        actual["13 half"] = {role: finish_spatial(photo, rgb, .5) for role, rgb in actual["13"].items()}
        old_scores = prior["results"][name]["scores"]
        for family, lights in frames.items():
            measured = {
                mode: score_regions(photo, desired, {role: mapped[f"{family}-{role}"] for role in lights}, masks)
                for mode, mapped in actual.items()
            }
            half = {role: save(out / f"{name}-{family}-{role}-half.png", actual["13 half"][f"{family}-{role}"])
                    for role in lights}
            boards = {role: {"capture reference": frame, "target": photo, "stable": actual["1.3"][f"{family}-{role}"],
                             "13": actual["13"][f"{family}-{role}"], "desired (keep target)": photo}
                      for role, frame in lights.items()}
            author_file = old["13"]["outputs"][name]["on"]
            author_render = read_export(archive / "13" / "cases" / name / "on.png", author_file["output"], photo.shape)
            boards["author edit"] = {"target": photo, "13": author_render, "desired 80%": desired}
            image = panel(out / f"{name}-{family}-compare.png", boards)
            results[name][family] = {"arms": measured, "half_sha256": half, "board_sha256": image}
        results[name]["authored"] = {mode: {"joint_passed": old_scores[mode]["joint_passed"],
                                             "increment": old_scores[mode]["increment"]}
                                    for mode in actual}
    return results


def run(base, source, out, reverse):
    start = monotonic()
    torch.set_num_threads(2)
    archive = base / "ai-flash-portrait-a"
    prior = checked_json(archive / "results.json", PRIOR_SHA)
    old = checked_json(archive / "exports.json", EXPORT_SHA)
    if prior["strength"] != STRENGTH or len(prior["results"]) != 6 or prior["checkpoint_sha256"] != MODELS:
        raise ValueError("Changed source baseline")
    images, pictures, source_record = photos(source, out / "references")
    cases = read_refs(prior, old, archive, pictures, reverse)
    receipts = {}
    for name, factory in (("1.3", stable), ("13", research13)):
        workbench = out / name
        workbench.mkdir()
        with serving(factory(workbench)) as server:
            receipts[name] = export_cases(server, workbench, cases)
    json_to(out / "renders.json", receipts)
    results = evaluate(out, archive, images, cases, receipts, old, prior)
    if monotonic() - start > 180:
        raise TimeoutError("Workbenches exceeded 180 second budget")
    json_to(out / "results.json", {"protocol_sha256": digest(PROTOCOL), "driver_sha256": digest(Path(__file__)),
                                  "models": MODELS, "strength": STRENGTH, "source": source_record,
                                  "source_sha256": ORIGINALS, "figure_sha256": FIGURE, "prior": PRIOR_SHA,
                                  "cases": results})
    print("outputs", sum(len(case.references) for case in cases.values()) * len(receipts),
          f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base.absolute(), args.source.absolute(), args.out.absolute(), args.reverse)
