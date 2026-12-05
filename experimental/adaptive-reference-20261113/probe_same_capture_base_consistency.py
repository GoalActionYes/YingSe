"""Compare base prediction consistency on identical same-capture training batches."""

from argparse import ArgumentParser
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.nn import functional as F

import probe_many_edit_base_reconstruction as previous


PROTOCOL = Path(__file__).with_name("same-capture-base-consistency-protocol.md")
BANK_MANIFEST = "87740eeb7033005d6d1aa0c458f3891eb1f8305f7441b4d4673b53a919ed722a"
ARMS = {"paired-control": 0., "paired-consistency": 1.}


def train(bank_path, out, reverse):
    manifest = previous.checked_json(bank_path / "bank.json", BANK_MANIFEST)
    bank = bank_path / "bank.npz"
    if previous.digest(bank) != manifest["bank_sha256"]:
        raise ValueError("Changed frozen training pixels")
    with np.load(bank, allow_pickle=False) as data:
        originals, edited = (previous.unit(data[name]) for name in ("originals", "references"))

    groups = manifest["groups"]
    rng = np.random.default_rng(previous.SEED)
    shape = (previous.UPDATES, previous.BATCH // 2)
    draw = rng.integers(0, len(originals), size=shape)
    starts = np.array([row["start"] for row in groups])[draw]
    counts = np.array([row["stop"] - row["start"] for row in groups])[draw]
    first = (rng.random(shape) * counts).astype(np.int64)
    offset = 1 + (rng.random(shape) * (counts - 1)).astype(np.int64)
    second = starts + (first + offset) % counts
    first = starts + first
    identity = rng.random(shape) < .5
    batches = np.stack([draw, np.where(identity, -1, first), second])

    models, receipts = {}, {}
    for arm in (reversed(ARMS) if reverse else ARMS):
        torch.manual_seed(previous.SEED)
        model = previous.BaseEstimator()
        optimizer = torch.optim.AdamW(model.parameters(), lr=.002)
        for step, indices in enumerate(draw):
            original = originals[indices]
            first_view = torch.where(torch.from_numpy(identity[step])[:, None, None, None],
                                     original, edited[first[step]])
            views = torch.cat((first_view, edited[second[step]]))
            predicted = model(views)
            expected = torch.cat((original, original))
            reconstruction = F.l1_loss(predicted, expected)
            agreement = F.l1_loss(*predicted.chunk(2))
            loss = reconstruction + ARMS[arm] * agreement
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()

        models[arm] = model.eval()
        torch.save(model.state_dict(), out / f"{arm}.pt")
        receipts[arm] = {"steps": previous.UPDATES, "consistency_weight": ARMS[arm],
                         "last_reconstruction": float(reconstruction.detach()),
                         "last_pair_disagreement": float(agreement.detach()),
                         "weights": {name: previous.digest_bytes(value.detach().numpy().tobytes())
                                     for name, value in model.state_dict().items()}}
        print(arm, json.dumps({key: value for key, value in receipts[arm].items() if key != "weights"}),
              flush=True)
    return models, {"arms": receipts, "bank": manifest["bank_sha256"], "training_originals": len(groups),
                    "batches_sha256": previous.digest_bytes(batches.astype("<i8").tobytes()),
                    "training_original_views": int(identity.sum()),
                    "distinct_edits_seen": len(np.unique(np.concatenate((first[~identity], second.ravel()))))}


if __name__ == "__main__":
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "bank", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--reverse", action="store_true")
    previous.run(**vars(parser.parse_args()), trainer=train, protocol=PROTOCOL)
