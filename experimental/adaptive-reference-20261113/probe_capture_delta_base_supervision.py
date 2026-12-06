"""Test an explicit real-light difference loss with the existing base estimator."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch
from torch.nn import functional as F

from probe_authored_portrait_axis_limits import cohort
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_many_edit_base_reconstruction import BaseEstimator, choose_render, digest_bytes, predict_base, unit
from probe_commons_authored_portrait_replay import fit_replay
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save


PROTOCOL = Path(__file__).with_name("capture-delta-base-supervision-protocol.md")
SEED = 20261206
UPDATES = 80
BANK = "many-edit-base-bank-20261205"
BANK_SHA = "87740eeb7033005d6d1aa0c458f3891eb1f8305f7441b4d4673b53a919ed722a"
SYNC = "equalizer-matched-light-native-20261205-a"
SYNC_SHA = "547bdb2ca0cc6c70a82ed5032dfc207574a349db0115dc875a0f3226095520e0"
CHECKPOINT = "same-capture-base-consistency-20261205-a/paired-consistency.pt"
CHECKPOINT_SHA = "97e9146cb3f1ef0de80067c1a1a98b2b4fb7a5a80f282809afde4f7bd22dca89"
ARMS = {"absolute": 0., "capture-delta": 1.}
LIGHTS = ("ambient", "lamp")
STATES = ("off", "grass", "snow")


def read_sources(base):
    bank = base / BANK
    docket = checked_json(bank / "bank.json", BANK_SHA)
    if digest(bank / "bank.npz") != docket["bank_sha256"]:
        raise ValueError("Changed photo bank")
    with np.load(bank / "bank.npz", allow_pickle=False) as data:
        clean, edited = unit(data["originals"]), unit(data["references"])
    sync = base / SYNC
    record = checked_json(sync / "manifest.json", SYNC_SHA)
    train, held = tuple(record["train"]), tuple(record["holdout"])
    if set(train) & set(held):
        raise ValueError("Scene crossed train and holdout")

    def small(name):
        photo = checked_rgb(sync / f"{name}.png", record["outputs"][name]["sha256"])
        return np.array(Image.fromarray(photo).resize((64, 64), Image.Resampling.BILINEAR))

    source = {scene: unit(np.asarray([[small(f"{scene}-{light}-{state}") for state in STATES]
                                     for light in LIGHTS])) for scene in (*train, *held)}
    return clean, edited, docket["groups"], torch.stack([source[scene] for scene in train]), {x: source[x] for x in held}


def initialize(base):
    path = base / CHECKPOINT
    if digest(path) != CHECKPOINT_SHA:
        raise ValueError("Changed original training checkpoint")
    model = BaseEstimator()
    model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True), strict=True)
    return model


def learn(base, sources, out, reverse):
    clean, edited, group, photos, _ = sources
    rng = np.random.default_rng(SEED)
    shape = (UPDATES, 8)
    draw = rng.integers(0, len(clean), shape)
    start = np.array([row["start"] for row in group])[draw]
    counts = np.array([row["stop"] - row["start"] for row in group])[draw]
    first = (rng.random(shape) * counts).astype(np.int64)
    second = (first + 1 + (rng.random(shape) * (counts - 1)).astype(np.int64)) % counts
    rooms = np.stack([rng.permutation(len(photos))[:2] for _ in range(UPDATES)])
    controls = dict.fromkeys(ARMS)
    found = {}
    for method in reversed(ARMS) if reverse else ARMS:
        model = initialize(base)
        optimizer = torch.optim.AdamW(model.parameters(), lr=.0006)
        for step, ids in enumerate(draw):
            x = torch.cat((edited[start[step] + first[step]], edited[start[step] + second[step]]))
            y = torch.cat((clean[ids], clean[ids]))
            capture = photos[rooms[step], :, :2]
            known = capture[:, :, 0:1].expand_as(capture)
            predicted = model(torch.cat((x, capture.flatten(0, 2))))
            from_edit = predicted[:len(x)]
            from_capture = predicted[len(x):].reshape(capture.shape)
            t_loss = F.l1_loss(from_edit, y) + F.l1_loss(*from_edit.chunk(2))
            c_loss = F.l1_loss(from_capture, known)
            delta = F.l1_loss(from_capture[:, 1] - from_capture[:, 0], known[:, 1] - known[:, 0])
            optimizer.zero_grad(set_to_none=True)
            (t_loss + c_loss + ARMS[method] * delta).backward()
            optimizer.step()
        model.eval()
        saved = model.state_dict()
        torch.save(saved, out / f"{method}.pt")
        controls[method] = {"tst": float(t_loss.detach()), "capture": float(c_loss.detach()),
                            "delta": float(delta.detach()), "weights": {k: digest_bytes(v.detach().numpy().tobytes())
                                                                         for k, v in saved.items()}}
        found[method] = model
    return {"trained_arms": controls, "batch_ids": digest_bytes(np.concatenate((draw, start+first, start+second, rooms), axis=1).tobytes())}, found


@torch.inference_mode()
def score_capture(models, withheld):
    result = {}
    for room, frames in withheld.items():
        known = frames[:, 0]
        switch = known[1] - known[0]
        result[room] = {}
        for name, model in models.items():
            prediction = model(frames.flatten(0, 1)).clamp(0., 1.).reshape(frames.shape)
            field = prediction - prediction[:, 0:1]
            edit = frames - frames[:, 0:1]
            result[room][name] = {
                "raw_mae_rgb8": float((prediction[:, 0] - known).abs().mean() * 255),
                "switch_mae_rgb8": {state: float(((prediction[1, i] - prediction[0, i]) - switch).abs().mean() * 255)
                                    for i, state in enumerate(STATES)},
                "style_absorbed_projection": {state: float((field[:, i] * edit[:, i]).sum() / edit[:, i].square().sum())
                                              for i, state in enumerate(STATES) if i and edit[:, i].square().sum() > 0},
            }
    return result


def run(base, out, reverse):
    start = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    out.mkdir()
    sources = read_sources(base)
    receipt, learned = learn(base, sources, out, reverse)
    methods = {"frozen": initialize(base).eval(), **learned}
    held = score_capture(methods, sources[-1])
    prior = checked_json(base / BASELINE / "results.json", BASELINE_SHA)
    cases, states = build_inputs(base, prior)
    cases = {key: value for key, value in cases.items() if value["kind"] in ("author", "capture")}
    predicted = {}
    for key in sorted(cases, reverse=reverse):
        case = cases[key]
        original = case["target"]
        np.testing.assert_array_equal(choose_render(original, original, 255-original, (None, {}))[0], original)
        outputs = {name: {} for name in sorted(methods)}
        for label, current in case["states"].items():
            for name, model in sorted(methods.items()):
                estimated = predict_base(model, current)
                base_sha = save(out / f"{key}-{label}-{name}-base.png", estimated)
                frame, status = choose_render(original, current, case["baseline"][label], fit_replay(estimated, current))
                outputs[name][label] = {"base_sha256": base_sha, "route": status,
                                        "sha256": save(out / f"{key}-{label}-{name}.png", frame)}
        predicted[key] = outputs
    json_to(out / "predictions.json", dict(sorted(predicted.items())))
    authors = {name: (start, end, masks) for name, start, end, _, masks, _ in cohort(base)}
    reports, boards = {}, {}
    for key, case in sorted(cases.items()):
        original = case["target"]
        expected, masks = truth(base, states, case, authors)
        frames = {"13": case["baseline"]}
        boards[key] = {"13": case["baseline"]["on"]}
        for arm, phases in predicted[key].items():
            frames[arm] = {label: checked_rgb(out / f"{key}-{label}-{arm}.png", row["sha256"])
                           for label, row in phases.items()}
            boards[key][arm] = frames[arm]["on"]
        boards[key]["expected"] = expected
        reports[key] = {arm: output_metrics(original, expected, variant, masks) for arm, variant in frames.items()}
    json_to(out / "evidence.json", {"protocol_sha256": digest(PROTOCOL), "training": receipt, "holdout": held,
                                  "predictions_sha256": digest(out / "predictions.json"),
                                  "cases": reports, "board_sha256": panel(out / "compare.png", boards)})
    elapsed = monotonic() - start
    print(f"Trained two arms and rendered {len(cases)} comparison directions in {elapsed:.2f}s", flush=True)
    if elapsed > 180:
        raise TimeoutError("Development budget exceeded")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
