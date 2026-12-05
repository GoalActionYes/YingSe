"""Screen an exposure histogram weighted by shared chromaticity, with ordinary inputs."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_bg_real_channel_replay import infer
from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import COHORT
from probe_equalizer_hue_replay import regions_for
from probe_equalizer_reference_identifiability import load_archive
from probe_luma_chroma_decouple import LUMA, encoded, linear
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from region_histogram import weighted_histogram
from spatial_render import SpatialEngine, finish_spatial


PROTOCOL = Path(__file__).with_name("shared-chromaticity-luma-protocol.md")
PRESSURE_FOLDER = "equalizer-reference-identifiability-20261205-a"
PRESSURE_SHA = "47bcf0e9ce84c51f2640beab5b40bd019a30d9b233cc250df2777277965bbca5"
ARMS = ("13", "target-y", "shared-y")
CELLS = 12
MIN_PIXELS = 128
MIN_SHARE = .4
MIN_GROUPS = 3


def group_chromaticities(tensor):
    rgb = linear(tensor[0].permute(1, 2, 0).cpu().numpy().astype(float) * 255)
    total = rgb.sum(axis=-1)
    fractions = np.divide(rgb[..., ::2], total[..., None], out=np.zeros_like(rgb[..., ::2]), where=total[..., None] > 0)
    two = np.minimum((fractions * CELLS).astype(np.intp), CELLS - 1)
    key = two[..., 0] * CELLS + two[..., 1]
    key[total < .015] = CELLS ** 2
    return key


def with_luma_only(left, right):
    return torch.cat((left[:, :1], right[:, 1:]), dim=1)


def shared_luma(content, guide, yc, ys):
    query, reference = group_chromaticities(content), group_chromaticities(guide)
    target_counts = np.bincount(query.ravel(), minlength=CELLS**2 + 1)
    ref_counts = np.bincount(reference.ravel(), minlength=CELLS**2 + 1)
    shared = (target_counts >= MIN_PIXELS) & (ref_counts >= MIN_PIXELS)
    shared[-1] = False
    matched = shared[query]
    mass = float(matched.mean())
    groups = int(shared.sum())
    if groups < MIN_GROUPS or mass < MIN_SHARE:
        return None, {"route": "fallback", "shared_mass": mass, "groups": groups}
    ratios = np.divide(target_counts, ref_counts, out=np.zeros_like(target_counts, dtype=float), where=shared)
    weights = ratios[reference]
    weights /= weights.max()
    weighted_reference = weighted_histogram(ys.cpu(), torch.from_numpy(weights.astype(np.float32))[None, None])
    luminance = weighted_reference[:, :1] * mass
    if not matched.all():
        unshared = torch.from_numpy((~matched).astype(np.float32))[None, None]
        luminance += weighted_histogram(yc.cpu(), unshared)[:, :1] * (1. - mass)
    torch.testing.assert_close(luminance.sum(), torch.tensor(1.), rtol=1e-6, atol=1e-6)
    return luminance.to(ys.device), {"route": "shared", "shared_mass": mass, "groups": groups}


@torch.inference_mode()
def render(engine, target, reference):
    if np.array_equal(target, reference):
        return dict.fromkeys(ARMS, target.copy()), {"route": "identity"}
    content, guide = engine.analysis(target), engine.analysis(reference)
    convert = engine.api["srgb_to_ycbcr"]
    histogram = engine.api["batch_histogram_1D"]
    low = engine.api["TF"].resize(content, (64, 64), antialias=True)
    yc, ys = convert(content), convert(guide)
    hc, hs = histogram(yc), histogram(ys)
    normal = infer(engine, target, low, hc, hs)
    replaced = infer(engine, target, low, hc, with_luma_only(hc, hs))
    weighted, metadata = shared_luma(content, guide, yc, ys)
    candidate = normal if weighted is None else infer(engine, target, low, hc, with_luma_only(weighted, hs))
    return {"13": normal, "target-y": replaced, "shared-y": candidate}, metadata


def exposure(frame, stop):
    return np.rint(encoded(linear(frame) * 2. ** stop)).astype(np.uint8)


def trials():
    pairs = [(f"{t}-from-{r}-{label}", t, r, label)
             for t in COHORT for r in COHORT if t.split("-")[0] != r.split("-")[0]
             for label in ("grass", "snow")]
    pairs.extend((("first-from-second-author", "first", "second", "snow"),
                  ("second-from-first-author", "second", "first", "grass"),
                  ("home-from-first-author", "home", "first", "grass"),
                  ("home-from-second-author", "home", "second", "snow")))
    for target, source in (("copyroom-0", "living-0"), ("living-0", "home"), ("home", "first")):
        for label in ("bright", "dark"):
            pairs.append((f"{target}-from-{source}-{label}", target, source, label))
    return pairs


def result_for(arms, original, expected, masks):
    return {method: output_metrics(original, expected,
            {"off": arms["off"][method], "on": arms["on"][method]}, masks) for method in ARMS}


def run(base, out, reverse):
    start = monotonic()
    states, _ = load_archive(base)
    out.mkdir()
    torch.set_num_threads(4)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Wrong baseline checkpoint")
    order = sorted(trials(), reverse=reverse)
    images, cases, boards = {}, {}, {}
    for name, target, source, label in order:
        original, other = states[target]["off"], states[source]
        identity, _ = render(engine, original, original)
        for frame in identity.values():
            np.testing.assert_array_equal(frame, original)
        if label in ("bright", "dark"):
            strength = .5 if label == "bright" else -.5
            edited_ref = exposure(other["off"], strength)
        else:
            edited_ref = other[label]
        images[name] = {}
        cases[name] = {"routing": {}, "files": {}, "target": target, "reference": source, "label": label}
        for phase, reference in (("off", other["off"]), ("on", edited_ref)):
            outputs, route = render(engine, original, reference)
            images[name][phase] = outputs
            cases[name]["routing"][phase] = route
            cases[name]["files"][phase] = {method: save(out / f"{name}-{phase}-{method}.png", frame)
                                          for method, frame in outputs.items()}

    witness = base / PRESSURE_FOLDER
    prior = checked_json(witness / "results.json", PRESSURE_SHA)
    record = prior["scores"]["bounded"]
    reference = checked_rgb(witness / "bounded-common-reference.png",
                            record["outputs"]["common-reference"]["reference"])
    target = checked_rgb(witness / "bounded-target.png",
                         digest(witness / "bounded-target.png"))
    np.testing.assert_array_equal(target, states[record["target"]]["off"])
    frames, pressure_route = render(engine, target, reference)
    old = checked_rgb(witness / "13" / "cases" / "bounded" / "common-reference.png",
                      record["outputs"]["common-reference"]["output"])
    np.testing.assert_array_equal(frames["13"], old)
    pressure_files = {method: save(out / f"pressure-{method}.png", frame) for method, frame in frames.items()}
    pressure_arms = {method: [float(np.abs(np.subtract(frame, target, dtype=np.int16)).mean()),
                              float(np.abs(np.subtract(frame, target, dtype=np.int16) @ LUMA).mean())]
                     for method, frame in frames.items()}

    for name, target_name, _, label in order:
        original = states[target_name]["off"]
        if label in ("bright", "dark"):
            strength = .5 if label == "bright" else -.5
            expected = finish_spatial(original, exposure(original, strength), STRENGTH)
        else:
            expected = finish_spatial(original, states[target_name][label], STRENGTH)
        areas = regions_for(target_name, original, expected)
        results = result_for(images[name], original, expected, areas)
        cases[name].update({"scores": results, "edited_pixels": int(areas["edited"].sum())})
        boards[name] = dict(original=original, **images[name]["on"], expected=expected)
    boards["pressure"] = {"original": target, **frames}
    print("Pressure comparison:", pressure_arms, pressure_route, flush=True)
    print("Joint passes:", {method: sum(case["scores"][method]["joint"] for case in cases.values())
                             for method in ARMS}, flush=True)
    print("Exposure projection:", {method: [row["scores"][method]["results"]["response"]["whole"]["projection"]
                                           for row in sorted(cases.values(), key=lambda item: (item["target"], item["label"]))
                                           if row["label"] in ("bright", "dark")] for method in ARMS}, flush=True)
    result = {"checkpoint": CHECKPOINT, "protocol": digest(PROTOCOL), "script": digest(Path(__file__)),
              "pressure": {"prior": PRESSURE_SHA, "route": pressure_route, "files": pressure_files,
                           "errors": pressure_arms}, "cases": cases,
              "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    duration = monotonic() - start
    print(f"Completed in {duration:.2f}s", flush=True)
    if duration > 360:
        raise TimeoutError("Outside fixed development budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
