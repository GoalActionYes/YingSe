"""Compare a pinned external spatial renderer against frozen REPID results."""
from argparse import ArgumentParser, Namespace
from hashlib import sha1, sha256
from pathlib import Path
import shutil
import sys
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import measure
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save


RESULTS = "aabfdaa2da58d78c1d8c3d748c08d9118b372873480f4dd619863ae8cfb3eea9"
CHECKPOINT = "e284b6c1380f8de042b17d524b34bbd0d51a65922f403b5edcb248d32c81fdcd"
UPSTREAM = {
    "LICENSE": "d042a8abaa838cfdff285763d3676f9b909602a6",
    "dataset.py": "0e523bfdacae9cb379eadacbe44fd79bb0691bb6",
    "model.py": "6004eff77d4b0954b4d31941b8ca50d20644e433",
    "predict.py": "3924b927b004a6147a392578cebfe70abad86937",
    "utils/__init__.py": "8c75baaea8738bf5cc6c442d2950c85f5074816c",
    "utils/losses.py": "798c22e458f8a15b1c78313814188261f017e3dc",
    "utils/metrics.py": "038c6be50d9527cf338ace6252033d1316aa3607",
}
ZONES = ("whole", "face", "pale")
ARMS = ("original", "stable-on", "13-on", "half", "cubic")
PROTOCOL = Path(__file__).with_name("metadc-repid-dark-detail-protocol.md")


def prepare(parent, inputs, previous):
    inputs.mkdir()
    rows = {key: (row["source"], row["target"], "plus25")
            for key, row in previous["pairs"].items()}
    rows.update({f"identity-{target}": ("1831", target, "original") for target in ("4383", "4639")})
    receipts = {}
    for key, (reference, target, after) in rows.items():
        folder = inputs / key
        folder.mkdir()
        sources = {"input": f"{target}-original", "before": f"{reference}-original",
                   "after": f"{reference}-{after}"}
        for role, name in sources.items():
            source = parent / "inputs" / f"{name}.png"
            if digest(source) != previous["inputs"][name]["png"]:
                raise ValueError(f"Changed frozen input: {source}")
            shutil.copyfile(source, folder / f"{key}_{role}.png")
        receipts[key] = {role: previous["inputs"][name]["png"] for role, name in sources.items()}
    return receipts


def run_upstream(source, inputs, outputs, key_set, steps):
    for name, identity in UPSTREAM.items():
        data = (source / name).read_bytes()
        if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != identity:
            raise ValueError(f"Changed upstream file: {name}")
    weights = source / "weights" / "meta_model_ft.pth"
    data = weights.read_bytes()
    if len(data) != 1_982_040 or sha256(data).hexdigest() != CHECKPOINT:
        raise ValueError("Changed upstream checkpoint")
    if not torch.cuda.is_available():
        raise RuntimeError("The preset fitting budget requires the existing CUDA GPU")
    sys.path.insert(0, str(source))
    from predict import main

    torch.set_num_threads(4)
    torch.manual_seed(20261203)
    torch.use_deterministic_algorithms(True, warn_only=True)
    torch.cuda.reset_peak_memory_stats()
    begin = monotonic()
    main(Namespace(dataset_path=str(inputs), output_path=str(outputs), steps=steps, batch_size=512,
                   window_size=13, lr=.001, load_meta=str(weights), gpu=0, overwrite=False))
    elapsed = monotonic() - begin
    if elapsed > 600:
        raise TimeoutError(f"Upstream comparison exceeded ten minutes: {elapsed:.2f} s")
    outputs_by_key = {key: outputs / f"{key}_retouched.png" for key in key_set}
    if not all(path.is_file() for path in outputs_by_key.values()):
        raise RuntimeError("Upstream did not finish every frozen direction")
    print(f"Upstream fit and render: {elapsed:.2f} s, {torch.cuda.max_memory_allocated()} CUDA bytes", flush=True)
    return outputs_by_key


def blend(base, full):
    return np.rint(.2 * base + .8 * full).astype(np.uint8)


def score(grade, base, truth, mask):
    row = measure(grade, base, truth, mask)
    src, dst = base[mask], grade[mask]
    valid = (src > 0) & (src < 255)
    row.update(new_zero=float(np.mean(valid & (dst == 0))), new_255=float(np.mean(valid & (dst == 255))))
    fraction = row["new_endpoint_channel_fraction"]
    if not np.isclose(row["new_zero"] + row["new_255"], fraction):
        raise ValueError("Endpoint counters do not cover the existing metric")
    return row


def grade_checks(scores):
    checks = {}
    old, new, truth = (scores[arm] for arm in ("cubic", "spatial", "desired"))
    best = min(scores[arm]["whole"]["mae"] for arm in ("stable-on", "13-on", "half"))
    checks["whole_gain"] = new["whole"]["mae"] <= best - .25
    for zone in ZONES:
        checks[f"{zone}_absolute"] = new[zone]["mae"] <= 3
        response = new[zone]["projection"]
        checks[f"{zone}_response"] = response is None or .75 <= response <= 1.25
        checks[f"{zone}_relative"] = new[zone]["mae"] <= old[zone]["mae"] + .25
    old_excess, new_excess = {}, {}
    for zone in old:
        key = "new_endpoint_channel_fraction"
        old_excess[zone] = max(0, old[zone][key] - truth[zone][key])
        new_excess[zone] = max(0, new[zone][key] - truth[zone][key])
        checks[f"{zone}_endpoint"] = new_excess[zone] <= old_excess[zone] + .005
    return checks, old_excess, new_excess


def evaluate(parent, out, previous, frames):
    results, boards = {}, {}
    for key, old in previous["pairs"].items():
        folder = parent / key
        base = checked_rgb(folder / "original.png", old["files"]["original"])
        truth = checked_rgb(folder / "desired.png", old["desired_png"])
        with np.load(folder / "areas.npz") as regions:
            areas = {name: regions[name] for name in regions.files}
        all_frames = {arm: checked_rgb(folder / f"{arm}.png", old["files"][arm]) for arm in ARMS}
        all_frames.update(spatial=frames[key], desired=truth)
        scores = {label: {zone: score(frame, base, truth, mask) for zone, mask in areas.items()}
                  for label, frame in all_frames.items()}
        for zone in areas:
            for metric in ("mae", "new_endpoint_channel_fraction"):
                if not np.isclose(scores["cubic"][zone][metric], old["scores"]["cubic"][zone][metric]):
                    raise ValueError(f"Existing scoring input did not reproduce: {key}, {zone}, {metric}")
        checks, old_excess, new_excess = grade_checks(scores)
        results[key] = dict(scores=scores, checks=checks, old_excess=old_excess, new_excess=new_excess,
                            areas=digest(folder / "areas.npz"))
        boards[key] = {arm: all_frames[arm] for arm in ("original", "13-on", "cubic", "spatial", "desired")}
    negatives = {}
    for key in ("4383", "4639"):
        source = parent / f"1831-to-{key}"
        base = checked_rgb(source / "original.png", previous["pairs"][f"1831-to-{key}"]["files"]["original"])
        changed = frames[f"identity-{key}"]
        with np.load(source / "areas.npz") as areas:
            negatives[key] = {zone: measure(changed, base, base, areas[zone]) for zone in ZONES}
        boards[f"no edit {key}"] = {"original": base, "spatial": changed}
    old_total = sum(row["old_excess"]["face"] for key, row in results.items() if key.endswith("4639"))
    new_total = sum(row["new_excess"]["face"] for key, row in results.items() if key.endswith("4639"))
    passed = all(all(row["checks"].values()) for row in results.values())
    passed &= all(zone["mae"] <= 3 for row in negatives.values() for zone in row.values())
    passed &= new_total <= old_total / 2
    return dict(cases=results, no_reference_edit=negatives, old_dark_excess=old_total,
                new_dark_excess=new_total, passed=passed, panel=panel(out / "compare.png", boards))


def run(parent, source, out, steps):
    out.mkdir()
    previous = checked_json(parent / "results.json", RESULTS)
    inputs = out / "input"
    receipts = prepare(parent, inputs, previous)
    paths = run_upstream(source, inputs, out / "raw", receipts, steps)
    frames, hashes = {}, {}
    for key, path in paths.items():
        base = checked_rgb(inputs / key / f"{key}_input.png", receipts[key]["input"])
        with Image.open(path) as image:
            full = np.asarray(image.convert("RGB"))
        if full.shape != base.shape:
            raise ValueError(f"Changed target dimensions: {key}")
        frames[key] = blend(base, full)
        hashes[key] = {"raw": digest(path), "blended": save(out / f"{key}.png", frames[key])}
    receipt = out / "render-receipt.json"
    json_to(receipt, dict(inputs=receipts, predictions=hashes, steps=steps,
                          model=CHECKPOINT, protocol=digest(PROTOCOL)))
    scores = evaluate(parent, out, previous, frames)
    json_to(out / "results.json", dict(receipt=digest(receipt), **scores))
    print(f"Complete diagnostic gate: {scores['passed']}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("parent", "source", "out"):
        parser.add_argument(name, type=lambda path: Path(path).resolve())
    parser.add_argument("--steps", type=int, choices=(10, 100), default=10)
    run(**vars(parser.parse_args()))
