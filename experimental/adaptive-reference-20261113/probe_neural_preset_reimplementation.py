"""Screen the published DY112 Neural Preset reimplementation on fixed development samples."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace
from typing import Any

import numpy as np
from PIL import Image
import torch

from probe_gros_video_light_compare import STYLES, load, score
from probe_reference_clipped_chroma import GROS_RECEIPT, GROS_ROOT, clipping
from probe_target_mirror_chroma import digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("neural-preset-reimplementation-protocol.md")
COMMIT = "5992c5b48a189051a11813b9b8095229cb032ce2"
ASSETS = {
    "LICENSE": "f08b7f85a3994a1bf493dbb8af377b725f6fb77cc082ed8025ac1f6a5c23d884",
    "models/efficientnet.py": "65dd99c1965738e5cc990a3e485c6a057027623a49dc492f3bee1aac6e23fe64",
    "models/neural_styler_v1.py": "a63733fa71959dc12afc783cb0e877a6e307feb5dc96715c4be9ed30c1566bf8",
    "utils/efficientnet_utils.py": "d4bfb7031e4cab00dddedfe5f203098415846b9aa57ccefadeaa7ff1423921cf",
    "best.ckpt": "39f5c14af0aa4140695781c8c52f13add3836da271b61a8fd6ade9fd4fddc5ff",
}
METADATA_GLOBALS = (
    "omegaconf.base.ContainerMetadata", "omegaconf.base.Metadata",
    "omegaconf.dictconfig.DictConfig", "omegaconf.listconfig.ListConfig", "omegaconf.nodes.AnyNode",
)
STRENGTH = .8


class MetadataOnly:
    """Accept inert pickled configuration state without importing its original classes."""


def model_from(assets):
    for relative, sha in ASSETS.items():
        if digest(assets / relative) != sha:
            raise ValueError(f"Unexpected upstream asset identity: {relative}")
    sys.path.insert(0, str(assets.resolve()))
    from models.neural_styler_v1 import neural_styler

    fixed_metadata = [(MetadataOnly, name) for name in METADATA_GLOBALS]
    with torch.serialization.safe_globals([*fixed_metadata, Any, list, int, dict, defaultdict]):
        raw = torch.load(assets / "best.ckpt", map_location="cpu", weights_only=True)["state_dict"]
    if not all(key.startswith("net.") and torch.isfinite(tensor).all() for key, tensor in raw.items()):
        raise ValueError("Expected only finite network tensors")
    settings = SimpleNamespace(model=SimpleNamespace(k=16, style_encoder="efficientnet-b0"))
    model = neural_styler(settings).eval()
    model.load_state_dict({name.removeprefix("net."): tensor for name, tensor in raw.items()}, strict=True)
    return model


def to_tensor(rgb):
    return torch.from_numpy(rgb).permute(2, 0, 1).contiguous()[None].float() / 255


def thumbnail(rgb):
    return to_tensor(np.array(Image.fromarray(rgb).resize((256, 256), Image.Resampling.BILINEAR)))


def apply_matrices(pixels, whitening, coloring):
    channels = pixels.flatten(2)
    return torch.bmm(coloring, torch.bmm(whitening, channels)).reshape_as(pixels)


@torch.inference_mode()
def render(model, target, reference, strength, verify=False):
    content, style = thumbnail(target), thumbnail(reference)
    _, white = model.get_r_and_d(content)
    color, _ = model.get_r_and_d(style)
    white, color = (model.transform_p @ matrix @ model.transform_q for matrix in (white, color))
    if verify:
        _, upstream = model(content, style)
        torch.testing.assert_close(apply_matrices(content, white, color), upstream, rtol=0, atol=0)
    native = apply_matrices(to_tensor(target), white, color)[0].permute(1, 2, 0).numpy()
    if not np.isfinite(native).all():
        raise ValueError("Non-finite render")
    rgb8 = np.clip(native * 255, 0, 255).astype(np.uint8)
    return finish_spatial(target, rgb8, strength)


def mean_error(actual, expected):
    return round(float(np.abs(actual.astype(np.int16) - expected).mean()), 6)


def controls(model, out):
    ramp = np.tile(np.linspace(24, 193, 96, dtype=np.uint8), (64, 1))
    target = np.stack([ramp, ramp[:, ::-1], np.roll(ramp, 20, axis=1)], axis=-1)
    single_grade = np.rint(target * np.array([1.12, .97, .86])).astype(np.uint8)
    identity = render(model, target, target, 1., verify=True)
    uniform = render(model, target, single_grade, 1.)
    panel(out / "controls.png", {"identity": {"target": target, "output": identity},
                                 "unified grade": {"target": target, "reference": single_grade, "output": uniform}})
    return {"raw_identity_mae": mean_error(identity, target), "raw_identity_exact": np.array_equal(identity, target),
            "same_image_bypass_required": not np.array_equal(identity, target),
            "uniform_mae": mean_error(uniform, single_grade)}


def cases(model, out, name, target, states, strength):
    predicted = {}
    for phase, guide in states.items():
        path = out / f"{name}-{phase}.png"
        predicted[phase] = load(path, save(path, render(model, target, guide, strength)))
    return predicted


def compare_jianying(model, base, out):
    from probe_gmm_l2_cross_scene import PORTRAIT_INPUTS
    from probe_jianying_portrait_strength import SIZE, cheek_warmth, measure_responses, sample

    source = base / "jianying-native-cross-scene-20261207"
    historical = base / "jianying-course-aligned-fallback-20261207/portrait"
    inputs = {key: load(source / name, sha) for key, (name, sha) in PORTRAIT_INPUTS.items()}
    target = inputs.pop("target")
    raw = sample((source / PORTRAIT_INPUTS["target"][0]).read_bytes(), SIZE)
    prediction = cases(model, out, "jianying", target, inputs, 1.)
    rows = {key: sample((out / f"jianying-{key}.png").read_bytes(), SIZE) for key in inputs}
    response = measure_responses(raw, rows["cyan"], rows["warm"])
    cool = -sum(response["cyan_vs_bypass"][zone]["red_minus_blue"] for zone in ("left_cheek", "right_cheek")) / 2
    warmth = cheek_warmth(response)
    pale = [abs(response["cyan_vs_bypass"][zone]["red_minus_blue"]) for zone in ("left_screen", "right_screen")]
    clip = max(rows[phase][zone]["clipping"] - raw[zone]["clipping"] for phase in rows for zone in raw)
    views = {key: {"target": target, "reference": guide, "Yingse": load(historical / f"{key}-100.png"),
                   "candidate": prediction[key]} for key, guide in inputs.items()}
    panel(out / "jianying-comparison.png", views)
    return {"cool": cool, "warm": warmth, "pale": pale, "new_region_clipping": clip, "response": response,
            "passed": (0 <= cool <= 35.21 * .75 and abs(warm - 10.47) <= 2 and
                       all(a <= b for a, b in zip(pale, (9.93, 5.07), strict=True)) and clip <= .01)}


def compare_gros(model, base, out, reverse):
    from probe_openstill_look_intake import apply_table, read_tables

    origin = base / GROS_ROOT
    receipt = origin / "results.json"
    if digest(receipt) != GROS_RECEIPT:
        raise ValueError("Unexpected Gros receipt identity")
    history = json.loads(receipt.read_bytes())
    target = load(origin / "input-target.png")
    phases = ("off", *STYLES)
    grades, guides, baseline = {}, {}, {}
    for name in sorted(history["scores"], reverse=reverse):
        guides[name] = {key: load(origin / f"input-{name}-{key}.png") for key in phases}
        grades[name] = cases(model, out, f"gros-{name}", target, guides[name], STRENGTH)
        baseline[name] = {key: load(origin / f"output-{name}-{key}.png", history["rendered_sha256"][name][key])
                          for key in phases}
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    expected = {s: finish_spatial(target, apply_table(target, tables[s]), STRENGTH) for s in STYLES}
    measurements = score(target, expected, grades)
    if score(target, expected, baseline) != history["scores"]:
        raise AssertionError("Historical measurements did not reproduce")
    passed, regressions, views = {}, [], {}
    for name, zones in measurements.items():
        passed[name] = True
        for zone, values in zones.items():
            old = history["scores"][name][zone]
            passed[name] &= values["off_mae"] <= 3
            if values["off_mae"] > old["off_mae"] + 1:
                regressions.append(f"{name}/off/{zone}")
            for style, reading in values["styles"].items():
                passed[name] &= reading["absolute_mae"] <= 3
                if reading["response_percent"] is not None:
                    passed[name] &= 75 <= reading["response_percent"] <= 125 and reading["edit_delta_mae"] <= 3
                if reading["absolute_mae"] > old["styles"][style]["absolute_mae"] + 1:
                    regressions.append(f"{name}/{style}/{zone}")
        for style in ("off", "golden-hour"):
            views[f"{name}/{style}"] = {"reference": guides[name][style], "Yingse": baseline[name][style],
                                      "candidate": grades[name][style], "expected": expected.get(style, target)}
    panel(out / "gros-comparison.png", dict(sorted(views.items())))
    endpoints = {name: {s: clipping(baseline[name][s], frame) for s, frame in frames.items()}
                 for name, frames in grades.items()}
    return {"measurements": measurements, "passed": passed, "regressions": sorted(regressions), "new_endpoints": endpoints}


def compare_authors(model, base, out, reverse):
    from probe_authored_portrait_axis_limits import cohort
    from probe_canon_authored_cross_scene import reference_pairs
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image

    donors = dict(reference_pairs(base))
    evidence, views = {}, {}
    for name, target, native, baseline, masks, _ in sorted(cohort(base), key=lambda r: r[0], reverse=reverse):
        grades = cases(model, out, f"author-{name}", target, donors[name], STRENGTH)
        expected = finish_spatial(target, native, STRENGTH)
        scores = evaluate(name, target, expected, grades, masks)["regions"]
        old = evaluate(name, target, expected, baseline, masks)["regions"]
        regressions = [f"{phase}/{zone}" for phase, values in scores.items() for zone, reading in values.items()
                       if reading["available"] and old[phase][zone]["available"]
                       and reading["mae"] > old[phase][zone]["mae"] + 1]
        endpoints = {phase: clipping(baseline[phase], frame) for phase, frame in grades.items()}
        evidence[name] = {"measurements": scores, "baseline": old, "regressions": regressions,
                          "new_endpoints": endpoints, "passed": all(passed_image(row) for row in scores.values())}
        for phase, frame in grades.items():
            views[f"{name}/{phase}"] = {"reference": donors[name][phase], "Yingse": baseline[phase],
                                        "candidate": frame, "expected": target if phase == "unchanged" else expected}
    panel(out / "authors-comparison.png", dict(sorted(views.items())))
    return evidence


def run(base, assets, out, reverse):
    started = monotonic()
    torch.set_num_threads(2)
    model = model_from(assets)
    out.mkdir()
    control = controls(model, out)
    portrait = compare_jianying(model, base, out)
    gros = compare_gros(model, base, out, reverse)
    authors = compare_authors(model, base, out, reverse)
    endpoints = [value for phases in gros["new_endpoints"].values() for value in phases.values()]
    endpoints += [value for case in authors.values() for value in case["new_endpoints"].values()]
    counts = {"gros": sum(gros["passed"].values()), "authors": sum(case["passed"] for case in authors.values())}
    eligible = (portrait["passed"] and counts["gros"] >= 3 and counts["authors"] >= 3 and max(endpoints) <= .01
                and not gros["regressions"] and not any(case["regressions"] for case in authors.values())
                and control["raw_identity_exact"] and control["uniform_mae"] <= 3)
    result = {"assets": ASSETS, "upstream_commit": COMMIT, "protocol": digest(PROTOCOL), "controls": control,
              "portrait": portrait, "gros": gros, "authors": authors, "passed": counts, "eligible": eligible,
              "max_new_endpoint_fraction": max(endpoints),
              "output_sha256": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("The fixed comparison exceeded its preregistered budget")
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(counts, "eligible", eligible, f"{elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "assets", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
