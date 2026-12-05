"""Learn a reference base from one or many edits and compare real two-image outputs."""

from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch
from torch import nn

import probe_gros_capture_opposed_grades as gros
import probe_mit_raw_crossed_opposed as mit
from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for
from probe_signature_portrait_opposed_grades import PHASES, passed_image
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, save
from probe_warmth_development_workbench import Picture, read_export
from spatial_render import finish_spatial


HERE = Path(__file__).parent
PROTOCOL = HERE / "many-edit-base-reconstruction-protocol.md"
PAIR_SHA = "4c2ef7d16fb8c91933a517e510eed69420c95833623b6131f5dea1516a073c3c"
PREPARATION_SHA = "da0b2162eea340fb75c2a1cfb62066658865a72873bbf951a01202add692603f"
SEED, UPDATES, BATCH = 20261205, 300, 24
SIZE = 64
ARMS = ("one-edit", "many-edits")
FAMILIES = ("gros", "mit")
SOURCES = {
    "gros": ("gros-capture-opposed-prepare-a", "cc762b0e804814baa95ccba8332223bc1f740f91904a37dabc4d4d818a877675",
             "gros-capture-opposed-run-a", "af8180c64ae142af366f1e27dcb94c6ea825c728e2bbf71ef994e016ba0a1aba"),
    "mit": ("mit-raw-crossed-opposed-prepared-a", "8d6c991507df4220cf7aac5dd57d0999aec50fac39aaecc085ad8e585b2aea88",
            "mit-raw-crossed-opposed-run-a", "55807241ba28ff9c57f12b0099c0b921714910ef1e58c3aab0942dbd96ec2fdd"),
}


def write_json(path, value):
    path.write_bytes((json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def crop_size(image, limit):
    scale = min(1., limit / max(image.size))
    return tuple(max(16, round(size * scale)) for size in image.size)


def prepare(base, out):
    training = base / "tst100k"
    pairs = checked_json(training / "reference-original-coverage-v1/cohort-training-coverage-v2.json", PAIR_SHA)["pairs"]
    folder = training / "cohort-training-coverage-v2"
    records = checked_json(folder / "srgb-v1/manifest.json", PREPARATION_SHA)["files"]
    files = {item["original_path"]: item for item in records}
    grouped = defaultdict(list)
    for pair in pairs:
        grouped[pair["original"]].append(pair)
    photos, references, groups = [], [], []
    skipped = 0
    out.mkdir()
    for original, rows in sorted(grouped.items()):
        if len(rows) < 2:
            continue
        source = files[original]
        path = folder / source["prepared_path"]
        if digest(path) != source["sha256"]:
            raise ValueError("Frozen source frame changed")
        with Image.open(path) as photo:
            original_size = photo.size
            thumbnail = np.asarray(photo.convert("RGB").resize(crop_size(photo, 128), Image.Resampling.BILINEAR))
            expected = np.asarray(photo.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BILINEAR))
        edited = []
        hashes = []
        for row in sorted(rows, key=lambda item: item["reference_sha256"]):
            variant = folder / files[row["reference"]]["prepared_path"]
            if digest(variant) != row["reference_sha256"]:
                raise ValueError("Frozen edited frame changed")
            with Image.open(variant) as image:
                if image.size != original_size:
                    raise ValueError("Changed prepared pair dimensions")
                small = np.asarray(image.convert("RGB").resize(crop_size(image, 128), Image.Resampling.BILINEAR))
                _, accepted = admit(thumbnail, small)
                if accepted:
                    edited.append(np.asarray(image.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BILINEAR)))
                    hashes.append(row["reference_sha256"])
                else:
                    skipped += 1
        if len(edited) < 2:
            continue
        groups.append({"original_sha256": source["sha256"], "references_sha256": hashes,
                       "start": len(references), "stop": len(references) + len(edited)})
        photos.append(expected)
        references.extend(edited)
    if len(groups) < 96:
        raise ValueError(f"Only {len(groups)} structurally eligible original groups")
    bank = out / "bank.npz"
    np.savez_compressed(bank, originals=np.stack(photos), references=np.stack(references))
    write_json(out / "bank.json", {"source": PAIR_SHA, "preparation": PREPARATION_SHA,
                                   "bank_sha256": digest(bank), "groups": groups, "rejected_alignment": skipped})
    print(f"Prepared {len(groups)} original groups, {len(references)} edited versions; {skipped} alignment rejections", flush=True)


def basis(rgb):
    r, g, b = rgb.unbind(1)
    return torch.stack([torch.ones_like(r), r, g, b, r*r, g*g, b*b, r*g, r*b, g*b], dim=1)


class BaseEstimator(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Sequential(nn.Conv2d(3, 16, 5, stride=2, padding=2), nn.GELU(),
                                     nn.Conv2d(16, 24, 3, stride=2, padding=1), nn.GELU(),
                                     nn.Conv2d(24, 24, 3, stride=2, padding=1), nn.GELU(),
                                     nn.AdaptiveAvgPool2d((4, 4)), nn.Flatten(), nn.Linear(384, 30))
        nn.init.zeros_(self.encoder[-1].weight)
        nn.init.zeros_(self.encoder[-1].bias)

    def weights(self, rgb):
        return .35 * self.encoder(rgb).reshape(-1, 3, 10).tanh()

    def forward(self, rgb):
        return rgb + torch.einsum("bck,bkhw->bchw", self.weights(rgb), basis(rgb))


def unit(rgb):
    return torch.from_numpy(np.array(rgb)).movedim(-1, -3).float().div_(255)


def train(bank_path, out, reverse):
    manifest = json.loads((bank_path / "bank.json").read_bytes())
    bank = bank_path / "bank.npz"
    if digest(bank) != manifest["bank_sha256"] or manifest["source"] != PAIR_SHA:
        raise ValueError("Changed frozen bank")
    groups = manifest["groups"]
    with np.load(bank, allow_pickle=False) as data:
        raw, edited = (unit(data[name]) for name in ("originals", "references"))
    rng = np.random.default_rng(SEED)
    draw = rng.integers(0, len(raw), size=(UPDATES, BATCH))
    identity = rng.random(size=draw.shape) < .25
    variants = rng.random(size=draw.shape)
    starts = np.array([row["start"] for row in groups])[draw]
    counts = np.array([row["stop"] - row["start"] for row in groups])[draw]
    train_record, models = {}, {}
    for arm in (ARMS[::-1] if reverse else ARMS):
        torch.manual_seed(SEED)
        model = BaseEstimator()
        optimizer = torch.optim.AdamW(model.parameters(), lr=.002)
        indices = starts if arm == "one-edit" else starts + np.floor(variants * counts).astype(np.int64)
        for step, group in enumerate(draw):
            expected = raw[group]
            input_view = torch.where(torch.from_numpy(identity[step])[:, None, None, None],
                                     expected, edited[indices[step]])
            loss = nn.functional.l1_loss(model(input_view), expected)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
        model.eval()
        models[arm] = model
        scalars = {key: digest_bytes(p.detach().numpy().tobytes()) for key, p in model.state_dict().items()}
        torch.save(model.state_dict(), out / f"{arm}.pt")
        train_record[arm] = {"steps": UPDATES, "last_loss": float(loss.detach()), "weights": scalars,
                             "different_edited_samples_seen": len(np.unique(indices[~identity]))}
        print(arm, "trained", train_record[arm]["last_loss"], flush=True)
    return models, {"arms": train_record, "training_originals": len(groups), "bank": manifest["bank_sha256"],
                    "rejected_alignment": manifest["rejected_alignment"]}


def digest_bytes(raw):
    from hashlib import sha256
    return sha256(raw).hexdigest()


@torch.inference_mode()
def predict_base(model, image):
    view = Image.fromarray(image).resize((SIZE, SIZE), Image.Resampling.BILINEAR)
    weights = model.weights(unit(view)[None])
    output = np.empty_like(image)
    for index in range(0, image.shape[0], 128):
        tile = unit(image[index:index+128])[None]
        result = tile + torch.einsum("bck,bkhw->bchw", weights, basis(tile))
        output[index:index+128] = result[0].clamp(0, 1).mul(255).round().byte().movedim(0, -1).numpy()
    return output


def inputs(base, family, reverse):
    prepared, source_sha, archive, archive_sha = SOURCES[family]
    root = base / prepared
    record = checked_json(root / "sources.json", source_sha)
    if family == "gros":
        pictures, cases = gros.pictures_and_cases(root, record, reverse)
        bounds = json.loads(gros.REGIONS.read_bytes())
    else:
        pictures = {name: {phase: Picture(root / f"{name}-{phase}.png", row["images"][phase]["sha256"])
                           for phase in PHASES} for name, row in record["images"].items()}
        cases = mit.cases_for(pictures, mit.COHORT[::-1] if reverse else mit.COHORT)
        by_room = json.loads((HERE / "mit-raw-crossed-opposed-regions.json").read_bytes())
        bounds = {key: by_room[key.rsplit("-", 1)[0]] for key in cases}
    prior = base / archive
    return pictures, cases, bounds, prior, checked_json(prior / "exports.json", archive_sha)["13"]


def output_case(cases, models, prior, exports, out):
    estimated, image_checks, records = {}, {}, {}
    for target, case in cases.items():
        original = pixels(case.target)
        records[target] = {}
        for arm, model in models.items():
            # The normal same-image branch precedes learning or transfer.
            identical = choose_render(original, original, model, original, None)[0]
            np.testing.assert_array_equal(identical, original)
            image_checks[target, arm] = save(out / f"{target}-{arm}-identity.png", identical)
        for key, ref in case.references.items():
            edited = pixels(ref)
            previous = exports["outputs"][target][key]
            if previous["reference"] != ref.sha256:
                raise ValueError("Archived output used a different reference")
            legacy = read_export(prior / "13/cases" / target / f"{key}.png", previous["output"], original.shape)
            records[target][key] = {}
            for arm, model in models.items():
                identity = (key, arm, ref.sha256)
                if identity not in estimated:
                    base = predict_base(model, edited)
                    estimated[identity] = dict(path=out / f"{key}-{arm}-base.png")
                    estimated[identity]["sha256"] = save(estimated[identity]["path"], base)
                estimate = estimated[identity]
                before = pixels(Picture(estimate["path"], estimate["sha256"]))
                frame, fit = choose_render(original, edited, model, legacy, before)
                path = out / f"{target}-from-{key}-{arm}.png"
                records[target][key][arm] = {"sha256": save(path, frame), "fit": fit,
                                             "base_sha256": estimate["sha256"]}
        print(f"Rendered {target}", flush=True)
    return records, estimated, image_checks


def choose_render(original, reference, model, fallback, before):
    if np.array_equal(original, reference):
        return original, {"route": "identity"}
    base = predict_base(model, reference) if before is None else before
    frame, check = replay(base, reference, original)
    route = "13-fallback" if frame is None else "learned-base"
    return fallback if frame is None else frame, dict(check, route=route)


def evaluate(pictures, cases, bounds, prior, baselines, outputs, estimates, out):
    scores, base_errors = {}, []
    for (key, arm, _), value in estimates.items():
        donor = key.rsplit("-", 1)[0]
        assumed = pixels(Picture(value["path"], value["sha256"]))
        actual = pixels(pictures[donor]["off"])
        reference = pixels(pictures[donor][key.rsplit("-", 1)[-1]])
        error = np.abs(assumed.astype(np.int16) - actual)
        direct = np.abs(reference.astype(np.int16) - actual)
        base_errors.append({"reference": key, "arm": arm, "estimation_mae": float(error.mean()),
                            "direct_reference_mae": float(direct.mean())})
    for target, case in cases.items():
        original = pixels(case.target)
        expected = {phase: finish_spatial(original, pixels(pictures[target][phase]), STRENGTH) for phase in PHASES}
        masks = areas_for(original, bounds[target])
        frames, stats = {}, {}
        for key, routes in outputs[target].items():
            base = read_export(prior / "13/cases" / target / f"{key}.png", baselines["outputs"][target][key]["output"], original.shape)
            frames[key] = {"13": base, "13-half": finish_spatial(original, base, .5)}
            for arm, entry in routes.items():
                frames[key][arm] = read_export(out / f"{target}-from-{key}-{arm}.png", entry["sha256"], original.shape)
            stats[key] = {arm: {region: measure(image, original, expected[key.rsplit("-", 1)[1]], mask)
                                for region, mask in masks.items()} for arm, image in frames[key].items()}
        increments = {}
        for key, group in frames.items():
            donor, phase = key.rsplit("-", 1)
            if phase == "off":
                continue
            increments[key] = {arm: {region: measure(image, original, expected[phase], mask, frames[f"{donor}-off"][arm])
                                     for region, mask in masks.items()} for arm, image in group.items()}
        scores[target] = {"absolute": stats, "increments": increments, "complete": {
            arm: all(passed_image(row[arm]) for row in (*stats.values(), *increments.values()))
            for arm in frames[next(iter(frames))]}}
    return scores, sorted(base_errors, key=lambda row: (row["reference"], row["arm"]))


def report_counts(run):
    counts = defaultdict(int)
    for target in run.values():
        for arm in target["complete"]:
            counts[arm] += bool(target["complete"][arm])
    return dict(counts)


def run(base, bank, out, reverse, *, trainer=train, protocol=PROTOCOL):
    started = monotonic()
    out.mkdir()
    models, receipt = trainer(bank, out, reverse)
    families = {}
    for name in (FAMILIES[::-1] if reverse else FAMILIES):
        pictures, cases, bounds, prior, baseline = inputs(base, name, reverse)
        folder = out / name
        folder.mkdir()
        outputs, estimates, identities = output_case(cases, models, prior, baseline, folder)
        write_json(folder / "exports.json", outputs)
        scores, base_errors = evaluate(pictures, cases, bounds, prior, baseline, outputs, estimates, folder)
        summary = report_counts(scores)
        families[name] = {"complete": summary, "scores": scores, "base_errors": base_errors,
                          "identities": {f"{target}/{arm}": h for (target, arm), h in identities.items()},
                          "output_receipt": digest(folder / "exports.json")}
        print(name, summary, flush=True)
        if monotonic() - started > 480:
            raise TimeoutError("Fixed trial exceeded eight minutes")
    write_json(out / "results.json", {"protocol": digest(protocol), "training": receipt, "families": families})
    print(f"Trial {monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    prep = actions.add_parser("prepare")
    prep.add_argument("base", type=Path)
    prep.add_argument("out", type=Path)
    trial = actions.add_parser("run")
    for field in ("base", "bank", "out"):
        trial.add_argument(field, type=Path)
    trial.add_argument("--reverse", action="store_true")
    args = vars(parser.parse_args())
    operation = args.pop("action")
    (prepare if operation == "prepare" else run)(**args)
