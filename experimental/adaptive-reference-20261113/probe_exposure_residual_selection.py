"""Compare learned exposure residuals and luminance for the same candidate renders."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
import torch
from torchvision.transforms import Resize
from torchvision.transforms.functional import to_tensor

from probe_paired_style_axis_control import CONTROL, PARENT, PARENT_DIR, look_at
from probe_paired_style_response import (
    EXPORTS, REGIONS, author_sets, grade, put, read_photo, selected_sources, transform,
)
from probe_reference_relative_cast import json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, digest


PROTOCOL = Path(__file__).with_name("exposure-residual-selection-protocol.md")
BLOBS = {
    "FFA.py": "8729f20e0a57c529257ff669e6bf266c09874b40",
    "structure_model.py": "9e4793061da490267ddf27cfbc1aadfd036deb12",
    "wavelet_network.py": "485098e1d2b7dec5dae8c5a8e94b3851e9dbef3a",
    "wavelet_epoch_2_val_loss0.03022034629540784.pth": "c62c787331e62bf6d094fd9e91ecfdb5fa2a7096",
    "test1_high.jpg": "76920a8fa9b87ceb147f11ffc1044defde397120",
    "test_low.jpg": "bfe8053ffc92a1d752661300e546f2d7efd10973",
}
WEIGHT = "wavelet_epoch_2_val_loss0.03022034629540784.pth"
GRID = (-.14, -.07, 0., .07, .14)
QUANTILES = (.1, .3, .5, .7, .9)
ARMS = ("frozen", "zero", "luminance", "residual")


def load_network(assets):
    identity = {}
    for file, git_id in BLOBS.items():
        raw = (assets / file).read_bytes()
        if sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != git_id:
            raise ValueError(f"Official release file differs: {file}")
        identity[file] = sha256(raw).hexdigest()
    sys.path.insert(0, str(assets.resolve()))
    import wavelet_network
    if Path(wavelet_network.__file__).resolve() != (assets / "wavelet_network.py").resolve():
        raise ValueError("Loaded an unexpected exposure model")
    model = wavelet_network.Wavelet_Net()
    model.load_state_dict(torch.load(assets / WEIGHT, map_location="cpu", weights_only=True))
    return model.eval().cuda(), identity


class Readout:
    def __init__(self, model):
        self.model = model
        self.resize = Resize((256, 256))
        self.cache = {}

    @torch.inference_mode()
    def get(self, pixels):
        identity = (pixels.shape, sha256(pixels.tobytes()).hexdigest())
        if identity in self.cache:
            return self.cache[identity]
        rgb = self.resize(to_tensor(Image.fromarray(pixels))).unsqueeze(0)
        y = (rgb[0].permute(1, 2, 0).numpy() @ (WEIGHTS / 10000.))
        paired = torch.cat((rgb, rgb), dim=0).cuda()
        signed = -self.model(paired)
        if signed.shape != (2, 1, 256, 256) or not torch.isfinite(signed).all():
            raise ValueError("Invalid exposure residual")
        torch.testing.assert_close(signed[0], signed[1], rtol=0, atol=1e-5)
        measured = {
            "luminance": np.quantile(y, QUANTILES).tolist(),
            "residual": np.quantile(signed[0, 0].cpu().numpy(), QUANTILES).tolist(),
        }
        self.cache[identity] = measured
        return measured


def choose(readout, original, reference, predicted, reverse):
    if np.array_equal(original, reference):
        return {name: original.copy() for name in ARMS}, {"same": True}
    warmth, exposure = predicted
    options = sorted(set((*GRID, exposure)), reverse=reverse)
    frames = {ev: grade(original, (warmth, ev)) for ev in options}
    goal = readout.get(reference)
    readings = {ev: readout.get(frame) for ev, frame in frames.items()}
    selected = {"frozen": exposure, "zero": 0.}
    distances = {}
    for mode in ("luminance", "residual"):
        distances[mode] = {ev: float(np.abs(np.asarray(row[mode]) - goal[mode]).mean())
                           for ev, row in readings.items()}
        selected[mode] = min(options, key=lambda ev: (distances[mode][ev], abs(ev), ev))
    return {name: frames[ev] for name, ev in selected.items()}, {
        "warmth": warmth, "selected": selected, "reference_readouts": goal, "distances": distances,
    }


def sources(base):
    existing = selected_sources(base)
    references = {group: {name: {role: read_photo(*stamp) for role, stamp in states.items()}
                          for name, states in existing[group].items()}
                  for group in ("clemons09", "clemons10")}
    references["gros"] = {}
    for group in ("gros2", "gros3", "gros4"):
        for light, values in existing[group].items():
            off = read_photo(*values["off"])
            references["gros"][f"{group}-{light}"] = {
                "off": off, "on": transform(off, (.10, 0.)), "dark": transform(off, (0., -.14)),
            }
    author = {kind: {state: read_photo(*asset) for state, asset in states.items()}
              for kind, states in author_sets(base, existing["mairi"]["author_choice"]).items()}
    return references, author


def author_check(values, name, kind, zones, bounds):
    off, on = (values[role].astype(np.int32) for role in ("off", "on"))
    delta = on - off
    sign = 1 if kind == "warmth" else -1
    common = (((off >= 16) & (off <= 239)) & ((on >= 16) & (on <= 239))).all(axis=-1)
    report = {}
    for zone in zones:
        box = crop(delta, name, zone, bounds)
        selected = crop(common, name, zone, bounds)
        values = box[selected]
        measure = values[:, 0] - values[:, 2] if kind == "warmth" else values @ WEIGHTS / 10000
        score = float(np.median(measure)) if len(measure) else None
        coverage = float(selected.mean())
        report[zone] = {"direction_rgb8": score, "coverage": coverage,
                        "passed": score is not None and coverage >= .5 and sign * score >= 1}
    return report


def checks(scores):
    flags = {}
    for zone, row in scores.items():
        flags[f"{zone}/off"] = row["off_span"] <= 3
        flags[f"{zone}/coverage"] = row["common"] >= .5
        flags[f"{zone}/endpoint"] = row["max_endpoint"] <= 3
        for key, values in row["cases"].items():
            flags[f"{zone}/{key}/warm"] = values["warm"]["passed"]
            if values["dark"] is not None:
                flags[f"{zone}/{key}/dark"] = values["dark"]["passed"]
    return flags


def run(base, assets, out, reverse):
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    model, fingerprints = load_network(assets)
    readout = Readout(model)
    demos = {}
    for name in ("test1_high.jpg", "test_low.jpg"):
        with Image.open(assets / name) as image:
            demos[name] = readout.get(np.asarray(image.convert("RGB")))
    if demos["test1_high.jpg"]["residual"] == demos["test_low.jpg"]["residual"]:
        raise ValueError("Exposure readout failed the author's two fixture sanity check")
    study = json_from(base / PARENT_DIR / "results.json", PARENT)
    known = json.loads((base / "paired-style-axis-control-full-a/results.json").read_bytes())["data"]
    bounds = json_from(BOUNDS, REGIONS)
    target_ids = json_from(base / "clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    fixtures, authors = sources(base)
    plan = {"gros": ("clemons09", "clemons10"), "linus": ("clemons09", "clemons10", "gros")}
    results, exports, decisions, authenticity = {}, {}, {}, {}
    out.mkdir(exist_ok=False)
    for name, groups in sorted(plan.items(), reverse=reverse):
        original = read_photo(base / "portrait-white-balance-choice-a/inputs" / f"{name}.png", target_ids[name])
        same, _ = choose(readout, original, original, (.1, -.14), reverse)
        for image in same.values():
            np.testing.assert_array_equal(image, original)
        put(out / name / "same.png", original)
        results[name], exports[name], decisions[name], authenticity[name] = {}, {}, {}, {}
        for group in sorted(groups, reverse=reverse):
            images = {arm: {} for arm in ARMS}
            decisions[name][group], exports[name][group] = {}, {}
            rules = CONTROL["gros" if group == "gros" else "clemons"]
            for case, states in sorted(fixtures[group].items(), reverse=reverse):
                decisions[name][group][case], exports[name][group][case] = {}, {}
                for arm in ARMS:
                    images[arm][case] = {}
                for role, photo in sorted(states.items(), reverse=reverse):
                    predicted = study["inputs"][group][case][role]["native"]["paired"]
                    frames, decision = choose(readout, original, photo, predicted, reverse)
                    decisions[name][group][case][role] = decision
                    for arm, frame in frames.items():
                        path = out / name / group / arm / f"{case}-{role}.png"
                        output_sha = put(path, frame)
                        ref = known[name][group]["exports"].get("frozen" if arm == "frozen" else "exposure_known", {})
                        if arm in ("frozen", "zero") and (arm == "frozen" or group != "gros"):
                            row = ref[f"{case}-{role}"]
                            if output_sha != row.get("output", row.get("archive")):
                                raise ValueError(f"Frozen replay diverged: {path}")
                        images[arm][case][role] = frame
                        exports[name][group][case].setdefault(role, {})[arm] = output_sha
            expected = {role: grade(original, weight) for role, weight in rules.items()}
            zones = known[name][group]["scores"]["frozen"]["zones"]
            measurements = {}
            for arm, frames in images.items():
                # Canonicalize the order before invoking the historical scoring code.
                frames = {case: dict(sorted(row.items())) for case, row in sorted(frames.items())}
                measurements[arm] = {zone: look_at(frames, expected, original, name, zone, bounds)
                                     for zone in zones}
            flags = {arm: checks(values) for arm, values in measurements.items()}
            lost = sorted(key for key, passed in flags["luminance"].items() if passed and not flags["residual"][key])
            results[name][group] = {
                "passed": {arm: all(row["passed"] for row in zones.values()) for arm, zones in measurements.items()},
                "lost_luminance_checks": lost, "scores": measurements,
            }
        zones = ("cheek",) if name == "linus" else ("cheek_left", "cheek_right")
        for kind, states in sorted(authors.items(), reverse=reverse):
            candidates = {arm: {} for arm in ARMS}
            decisions[name][kind], exports[name][kind] = {}, {}
            for role, photo in sorted(states.items(), reverse=reverse):
                predicted = study["author"][kind][role]["native"]["paired"]
                frames, decision = choose(readout, original, photo, predicted, reverse)
                decisions[name][kind][role] = decision
                exports[name][kind][role] = {
                    arm: put(out / name / kind / arm / f"{role}.png", frame) for arm, frame in frames.items()
                }
                for arm, frame in frames.items():
                    candidates[arm][role] = frame
            authenticity[name][kind] = {
                arm: author_check(frames, name, kind, zones, bounds) for arm, frames in candidates.items()
            }
    scores = [row for result in results.values() for row in result.values()]
    totals = {name: sum(row["passed"][name] for row in scores) for name in ARMS}
    passed_authors = {
        arm: sum(all(z["passed"] for z in record[arm].values())
                 for targets in authenticity.values() for record in targets.values())
        for arm in ARMS
    }
    lost = sum(len(case["lost_luminance_checks"]) for case in scores)
    advance = totals["residual"] >= 4 and results["linus"]["gros"]["passed"]["residual"] and passed_authors["residual"] == 4 and lost == 0
    report = {"model_assets": fingerprints, "official_examples": demos, "protocol_sha256": digest(PROTOCOL),
              "parent_study_sha256": PARENT, "through_gate": totals, "authors_through_gate": passed_authors,
              "lost_luminance_checks": lost, "advance": advance,
              "decisions": decisions, "results": results, "authors": authenticity, "exports": exports}
    (out / "results.json").write_bytes((json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    print(json.dumps({"through_gate": totals, "author_gate": passed_authors, "lost": lost, "advance": advance}), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("assets", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
