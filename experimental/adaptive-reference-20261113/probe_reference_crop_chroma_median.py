"""Test median chroma histograms from one reference, using the frozen 13 workbench."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont, ImageOps

from background_intervention import target_regions
from probe_global_warm_light_look_overlap import cohorts, mae, score
from probe_gros_local_editor_channel import serving
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)
from spatial_render import PreparedSpatial, finite_output
from independent_coco import digest

REAL = ("gros", "mit")
STATES = ("base-off", "captured-off", "base-on", "captured-on")
SHIRT = ("identity", "background_magenta_100", "background_green_100")


def path_picture(path):
    return Picture(path, digest(path))


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf8")


def median_chroma(full, patches):
    median = torch.stack([full, *patches]).median(dim=0).values
    chroma = median[:, 1:]
    total = chroma.sum(dim=-1, keepdim=True)
    pooled = torch.where(total > 0, chroma / total.clamp_min(1e-8), full[:, 1:])
    return torch.cat([full[:, :1], pooled], dim=1)


def candidate_prepare(engine, ordinary):
    @torch.inference_mode()
    def prepare(target, reference):
        if np.array_equal(target, reference):
            return ordinary(target, reference)
        start = monotonic()
        target_tensor, ref_tensor = engine.analysis(target), engine.analysis(reference)
        hist = engine.api["batch_histogram_1D"]
        ycc = engine.api["srgb_to_ycbcr"]
        full = hist(ycc(ref_tensor))
        patches = [hist(ycc(ref_tensor[..., y:y+192, x:x+192]))
                   for y, x in ((0, 0), (0, 64), (64, 0), (64, 64))]
        combined = torch.cat([hist(ycc(target_tensor)), median_chroma(full, patches)], dim=1)
        low = engine.api["TF"].resize(target_tensor, (64, 64), antialias=True)
        grid = engine.api["lowpass"](engine.model.apply_grid(low, combined))
        finite_output(grid, (1, 13, 8, 16, 16))
        if engine.device.type == "cuda":
            torch.cuda.synchronize(engine.device)
        return PreparedSpatial(engine, grid.detach().clone(), {
            "analysis_seconds": monotonic() - start,
            "analysis_size": [256, 256],
            "original_dimensions": [target.shape[1], target.shape[0]],
            "checkpoint_sha256": engine.checkpoint_sha,
            "reference_pool": "four 192x192 corner windows plus full, median chroma only",
        })
    return prepare


def cases_for(archive, shirt):
    cases = {}
    for name in REAL:
        folder = archive / "inputs" / name
        cases[name] = Case(path_picture(folder / "target.png"),
                           {role: path_picture(folder / f"{role}.png") for role in STATES}, {})
    cases["shirt"] = Case(path_picture(shirt / "target.png"), {
        role: path_picture(shirt / f"{role}-reference.png") for role in SHIRT
    }, {})
    return cases


def image(path):
    with Image.open(path) as im:
        return np.array(im.convert("RGB"))


def read_arm(out, arm, case, roles, receipt):
    return {role: read_export(out / arm / "cases" / case / f"{role}.png", row["output"], tuple(row["shape"]))
            for role in roles for row in (receipt["outputs"][case][role],)}


def chart(path, title, rows):
    cell_w, cell_h = 330, 224
    canvas = Image.new("RGB", (4*cell_w+28, 63+cell_h*len(rows)), "#171b1e")
    draw = ImageDraw.Draw(canvas)
    regular = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 19)
    heading = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 26)
    draw.text((15, 13), title, fill="#f4f8f7", font=heading)
    for i, row in enumerate(rows):
        for j, (label, rgb) in enumerate(row):
            x, y = 15+j*cell_w, 61+i*cell_h
            draw.text((x, y), label, fill="#f4f8f7", font=regular)
            frame = ImageOps.contain(Image.fromarray(rgb), (cell_w-12, cell_h-36), Image.Resampling.LANCZOS)
            canvas.paste(frame, (x+(cell_w-12-frame.width)//2, y+29))
    canvas.save(path)


def verify_stats():
    shape = (1, 3, 128)
    full = torch.full(shape, 1/128)
    assert torch.equal(median_chroma(full, [full]*4), full)
    empty = torch.zeros(shape)
    assert torch.equal(median_chroma(full, [empty]*4), full)


def run(base, out, rescore=False):
    started = monotonic()
    verify_stats()
    torch.set_num_threads(4)
    archive = base / "global-warm-light-look-overlap-a"
    shirt = base / "background-intervention-20261116-v2" / "872-1268"
    cases = cases_for(archive, shirt)

    original_receipt = json.loads((archive / "exports.json").read_bytes())
    archived_inputs = json.loads((archive / "admission.json").read_bytes())
    shirt_receipt = json.loads((shirt.parent / "results.json").read_bytes())
    shirt_case = next(r for r in shirt_receipt["cases"] if r["pair"] == "872-1268")
    for name in REAL:
        assert cases[name].target.sha256 == archived_inputs[name]["target"]
        assert {role: pic.sha256 for role, pic in cases[name].references.items()} == archived_inputs[name]["inputs"]
    if rescore:
        receipts = json.loads((out / "exports-before-scoring.json").read_bytes())
    else:
        out.mkdir()
        receipts = {}
        for arm in ("13", "median"):
            arm_dir = out / arm
            arm_dir.mkdir()
            with serving(research13(arm_dir / "session")) as server:
                if arm == "median":
                    engine = server.store.engine
                    engine.prepare = candidate_prepare(engine, engine.prepare)
                receipt = export_cases(server, arm_dir, cases)
                record_routes(arm_dir / "session", receipt)
            assert all(entry["analysis"]["method"] == "grid"
                       for case in receipt["outputs"].values() for entry in case.values())
            assert len(receipt["identities"]) == 3
            for key, value in receipt["identities"].items():
                source = next(case.target for case in cases.values() if case.target.sha256 == key)
                assert np.array_equal(image(source.path), image(arm_dir / f"identity-{key}.png"))
            assert monotonic() - started < 300
            receipts[arm] = receipt
        dump(out / "exports-before-scoring.json", receipts)

    real = {}
    known = cohorts(base)
    for name in REAL:
        _, _, original, masks, _ = known[name]
        grade = image(archive / "analysis" / name / "expected.png")
        arms = {arm: read_arm(out, arm, name, STATES, receipt) for arm, receipt in receipts.items()}
        archived_max = max(mae(arms["13"][state], read_export(
            archive / "13" / "cases" / name / f"{state}.png",
            original_receipt["outputs"][name][state]["output"], original.shape)) for state in STATES)
        assert archived_max == 0, (name, archived_max)
        all_results = {arm: score(original, grade, frames, masks) for arm, frames in arms.items()}
        for arm, regions in all_results.items():
            for region, row in regions.items():
                for lamp in ("base", "captured"):
                    row["lights"][lamp]["on_absolute_mae"] = mae(arms[arm][lamp+"-on"][masks[region]], grade[masks[region]])
        real[name] = {"baseline_matches_archive": True, "regions": all_results,
                      "complete": all(row["passed"] for row in all_results["median"].values())}
        reference_images = {role: image(picture.path) for role, picture in cases[name].references.items()}
        chart(out / f"{name}-对照.png", "实拍人像与白幕" if name == "gros" else "实拍换灯与目标白墙", [
            [(label, rgb) for label, rgb in (("目标原片", original), ("期望暖调", grade),
                                         ("实拍基准参考", reference_images["base-off"]),
                                         ("实拍换灯参考", reference_images["captured-off"]))],
            *[[(f"{label}参考", reference_images[role]), ("期望目标", grade if role.endswith("-on") else original),
               ("13号", arms["13"][role]), ("候选", arms["median"][role])]
              for role, label in zip(STATES, ("原灯", "只换灯", "原灯加暖", "换灯后加暖"))]
        ])

    masks_path = base / "independent-coco" / "872-human-mask.png"
    assert digest(masks_path) == shirt_case["parents"][masks_path.name]
    original = image(cases["shirt"].target.path)
    with Image.open(masks_path) as im:
        person = np.array(im.convert("L").resize(original.shape[:2][::-1], Image.Resampling.NEAREST)) > 0
    masks = target_regions(original, person)
    variants = {role: image(pic.path) for role, pic in cases["shirt"].references.items()}
    saved_original = {row["name"]: row for row in shirt_case["variants"]}
    arms = {arm: read_arm(out, arm, "shirt", SHIRT, receipt) for arm, receipt in receipts.items()}
    historic = {}
    for role in SHIRT:
        path = shirt / f"{role}-adaptive.png"
        historic[role] = mae(arms["13"][role], image(path))
        assert historic[role] == 0, (role, historic[role])
        assert variants[role].shape == variants["identity"].shape
        archived = saved_original[role]["reference"]
        assert archived["sha256"] == cases["shirt"].references[role].sha256
    white = {}
    for role in SHIRT[1:]:
        white[role] = {}
        for region in ("person", "neutral_proxy"):
            roi = masks[region]
            white[role][region] = {arm: mae(frames[role][roi], frames["identity"][roi]) for arm, frames in arms.items()}
            white[role][region]["output_vs_original"] = {arm: mae(frames[role][roi], original[roi]) for arm, frames in arms.items()}
    white_pass = all(row["neutral_proxy"]["median"] <= .85*row["neutral_proxy"]["13"] and
                     row["person"]["median"] <= row["person"]["13"]+.3 for row in white.values())
    chart(out/"白球服-对照.png", "同一个目标，参考只更换背景颜色", [
        [("目标原片", original), ("参考未改背景", variants["identity"]), ("13号", arms["13"]["identity"]),
         ("候选", arms["median"]["identity"])],
        *[[(name, variants[role]), ("目标原片", original), ("13号", arms["13"][role]), ("候选", arms["median"][role])]
          for role, name in zip(SHIRT[1:], ("参考背景变品红", "参考背景变绿"))]
    ])
    elapsed = monotonic() - started
    assert elapsed < 300
    data = {"seconds": round(elapsed, 3), "rescore_only": rescore, "strength": .8,
            "protocol_sha256": digest(Path(__file__).with_name("reference-crop-chroma-median-protocol.md")),
            "checkpoint_sha256": "d8d8e6727a44100e6fedb11b605a17e33afc675de7448d4ebcf6d24d492ad4c9",
            "same_image_exact": True, "shirt_baseline_max_mae_vs_archive_by_role": historic, "shirt": white,
            "shirt_pass": white_pass, "real": real, "passed": white_pass and all(x["complete"] for x in real.values())}
    dump(out / "results.json", data)
    print(f"{elapsed:.1f}s, shirt={white_pass}, real={[(k,v['complete']) for k,v in real.items()]}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument('--rescore', action='store_true')
    args = parser.parse_args()
    run(args.base.resolve(), args.out.resolve(), args.rescore)
