"""Run Lee et al.'s published global histogram-analogy model on frozen development pairs."""

from argparse import ArgumentParser
from hashlib import sha1
import importlib
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace
import warnings

import numpy as np
from PIL import Image
import torch

from probe_dgpst_self_calibrated_color import reference_for_score, relative_grade
from probe_ordinary_local_response import (
    MANIFEST_SHA, PRESERVATION, admit, checked_json, checked_record, checked_rgb, digest,
    finish_spatial, inputs, json_to, panel, passed_image, save,
)
from probe_shared_luma_coordinate import read_reference
from probe_warmth_development_workbench import STRENGTH
from score_dgpst_author_portrait import CASES, NEGATIVE
from segment import Segmenter


RELEASE = "680165a7c7d7c231896b963917c7ed32b8f10dea"
PROTOCOL = Path(__file__).with_name("histogram-analogy-preflight-protocol.md")
WEIGHTS = {
    "latest_net_C_A.pth": "44385f71ba357640a115a7d51e9ac662a22405e60cacc65578c1736878781294",
    "latest_net_G_A.pth": "4fbcbfcba2de26530fc281dd34900dd19ea026d77560ebaad7ecec16f86ae547",
}
UNUSED_IMPORTS = ("import cv2", "import torchfile", "import seaborn as sns", "import matplotlib.pyplot as plt")


def author_model(asset):
    source = asset / "source"
    receipt = checked_json(asset / "source-receipt.json", "bdf0970aaae3240daeb1b532773de14e7a93255f1e640200d3782291b841324b")
    if receipt["commit"] != RELEASE or len(receipt["files"]) != 34:
        raise ValueError("Unexpected author source revision")
    for row in receipt["files"]:
        path = source / row["path"]
        raw = path.read_bytes()
        payload = f"blob {len(raw)}\0".encode() + raw
        if len(raw) != row["size"] or sha1(payload).hexdigest() != row["sha"]:
            raise ValueError(f"Author blob changed: {row['path']}")
    weights = asset / "weights"
    for name, sha in WEIGHTS.items():
        if digest(weights / name) != sha:
            raise ValueError(f"Unexpected checkpoint: {name}")
    sys.path.insert(0, str(source))
    # Preserve the author graph and preparation. The offline adapter bypasses
    # imports only used by training or visualization and uses safe weight loading.
    base = importlib.import_module("models.base_model")
    if Path(base.__file__).resolve() != source / "models/base_model.py":
        raise ImportError("The wrong models package was resolved")

    def load_strict(self, network, label, epoch, ckpt_name=None):
        name = f"{ckpt_name or epoch}_net_{label}.pth"
        if name not in WEIGHTS:
            raise ValueError(f"Unexpected weight request {name}")
        network.load_state_dict(torch.load(weights / name, map_location="cpu", weights_only=True), strict=True)

    base.BaseModel.load_network = load_strict
    spec = importlib.util.find_spec("models.colorhistogram_model")
    wrapper = importlib.util.module_from_spec(spec)
    upstream = Path(spec.origin).read_text(encoding="utf-8")
    lines = [line for line in upstream.splitlines() if line.strip() not in UNUSED_IMPORTS]
    if len(upstream.splitlines()) - len(lines) != len(UNUSED_IMPORTS):
        raise ValueError("Unexpected wrapper imports")
    exec(compile("\n".join(lines), spec.origin, "exec"), wrapper.__dict__)
    model = wrapper.ColorHistogram_Model()
    model.initialize(SimpleNamespace(batchSize=1, fineSize=256, l_bin=8, ab_bin=64, img_type="lab",
                                     ngf=64, network="iccv_submitted", network_H="basic",
                                     norm="instance", no_dropout=True, init_type="normal", gpu_ids=[0],
                                     isTrain=False, checkpoints_dir=str(weights), which_epoch="latest",
                                     which_direction="AtoB", is_SR=False))
    normalize = importlib.import_module("data.base_dataset").get_transform_lab(model.opt)
    return model, normalize


def to_rgb8(image):
    return image.detach().mul(255.).add(.5).clamp(0, 255).to(torch.uint8).permute(1, 2, 0).cpu().numpy()


def render(model, transform, target, reference):
    a, b = (transform(Image.fromarray(value)).unsqueeze(0) for value in (target, reference))
    captured = {}

    def record_crop(_layer, _inputs, output):
        pad = model.pad
        captured["full"] = output[-1][..., pad:-pad, pad:-pad].detach()

    hook = model.IRN.register_forward_hook(record_crop)
    try:
        model.set_input({"A": a, "B": b, "A_map": torch.zeros_like(a), "B_map": torch.zeros_like(b), "A_paths": "target"})
        model.test()
    finally:
        hook.remove()
    full = captured["full"]
    native = model.out
    if not torch.isfinite(full).all() or not torch.equal(native, full[..., :-model.pad, :-model.pad]):
        raise ValueError("The original crop does not match the corrected crop at shared coordinates")
    converter = sys.modules["util.util"].tensor2im
    standard, fixed = (to_rgb8(converter(image, "lab")) for image in (native, full))
    np.testing.assert_array_equal(standard, fixed[:-model.pad, :-model.pad])
    expanded = np.asarray(Image.fromarray(fixed).resize((target.shape[1], target.shape[0]), Image.Resampling.LANCZOS))
    return standard, fixed, finish_spatial(target, expanded, STRENGTH)


def generate(base, out, model, transform, order, start):
    receipts, same = {}, {}
    for key, original, old, proof in inputs(base, order):
        if monotonic() - start > 180:
            raise TimeoutError("Fixed development comparison exceeded the predeclared runtime")
        group, token = key.split("/", 1)
        reference = read_reference(base, group, token, proof["reference"])
        path = out / key
        path.mkdir(parents=True)
        native, fixed, exported = render(model, transform, original, reference)
        photos = {"original": original, "13": old["13"]["on"], "stable": old["stable"]["on"], "lee": exported}
        records = {name: save(path / f"{name}.png", photo) for name, photo in photos.items()}
        state = {"author_crop": save(path / "native.png", native),
                 "corrected_crop": save(path / "fixed.png", fixed), "native_dimensions": native.shape[:2],
                 "fixed_dimensions": fixed.shape[:2]}
        receipts[key] = {"inputs": proof, "photos": records, "native": state}
        scene = group + "/" + token.split("/")[0]
        if scene not in same:
            control = render(model, transform, original, original)[2]
            exact = np.array_equal(control, original)
            same[scene] = {"sha256": save(out / ("identity-" + scene.replace("/", "-") + ".png"), control),
                           "exact": exact, "mae": float(np.abs(control.astype("int16") - original).mean())}
        print(key, flush=True)
    json_to(out / "predictions.json", {"cases": dict(sorted(receipts.items())), "same": dict(sorted(same.items()))})
    return receipts


def assess(base, out, receipts):
    segmenter = Segmenter()
    gallery_root = base / "sage-gallery-source-20261205"
    published = {row["file"]: row["sha256"] for row in checked_json(gallery_root / "manifest.json", MANIFEST_SHA)}
    repid = checked_record(base, "repid_report")["pairs"]
    cases, display = {}, {}
    try:
        for name, row in sorted(receipts.items()):
            group, token = name.split("/", 1)
            images = {arm: checked_rgb(out / name / f"{arm}.png", sha) for arm, sha in row["photos"].items()}
            original = images.pop("original")
            masks, goal = reference_for_score(base, gallery_root, published, repid, segmenter, group, token, original)
            scores = {arm: relative_grade(image, original, goal, masks, group == "gallery")
                      for arm, image in images.items()}
            geometry, accepted = admit(original, images["lee"])
            prior, candidate = (scores[arm]["regions"] for arm in ("13", "lee"))
            lost = sorted(zone for zone in prior if passed_image({zone: prior[zone]})
                          and not passed_image({zone: candidate[zone]}))
            bad = {zone: candidate[zone]["mae"] - prior[zone]["mae"] for zone in sorted(PRESERVATION & prior.keys())
                   if prior[zone]["available"] and candidate[zone]["mae"] - prior[zone]["mae"] >= 1.}
            cases[name] = {"scores": scores, "structure": geometry, "structure_passed": accepted,
                           "lost": lost, "regressed": bad}
            display[name] = {"original": original, **images, "author target": goal}
    finally:
        segmenter.close()
    return cases, panel(out / "compare.png", display)


def run(base, asset, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    torch.backends.cudnn.benchmark = False
    torch.use_deterministic_algorithms(True)
    warnings.filterwarnings("ignore", message=".*nn.functional.upsample.*is deprecated.*")
    out.mkdir()
    model, transform = author_model(asset.resolve())
    receipts = generate(base, out, model, transform, sorted(CASES, reverse=reverse), start)
    rows, image = assess(base, out, receipts)
    passed = {arm: [key for key, row in rows.items() if row["scores"][arm]["joint"]
                    and (arm != "lee" or row["structure_passed"])] for arm in ("lee", "13", "stable")}
    newly = sorted(set(passed["lee"]).difference(passed["13"], passed["stable"]))
    problems = [key for key, row in rows.items() if row["lost"] or row["regressed"]]
    advance = (len(newly) >= 2 and any(key.startswith("repid/") and key not in NEGATIVE for key in newly)
               and not problems and all(key in passed["lee"] for key in NEGATIVE))
    seconds = monotonic() - start
    if seconds > 180:
        raise TimeoutError("The fixed development runtime exceeded 180 seconds")
    json_to(out / "results.json", {"passes": passed, "newly": newly, "problems": problems, "advance": advance,
                                   "cases": rows, "board": image, "predictions": digest(out / "predictions.json"),
                                   "driver": digest(Path(__file__)), "protocol": digest(PROTOCOL),
                                   "revision": RELEASE, "weights": WEIGHTS})
    print(passed, newly, problems, advance, round(seconds, 2), flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("asset", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    run(**vars(cli.parse_args()))
