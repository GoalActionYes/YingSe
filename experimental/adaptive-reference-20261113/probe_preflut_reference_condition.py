"""Evaluate a pinned public preference LUT with real authored reference controls."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_authored_portrait_axis_limits import cohort
from probe_authored_reference_original_axes import originals
from probe_canon_authored_cross_scene import reference_pairs
from probe_colour_density_ratio import evaluate
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, panel, save
from probe_warmth_development_workbench import STRENGTH
from reference_color_app.media import ffmpeg_path
from spatial_render import finish_spatial


REVISION = "91fc667abc84a32dec5b2ff15e4aca9994c3cb75"
WEIGHTS_SHA = "63e4fbc12d3bd770f99fc4160412a9fcfc2ab24032a47a132580457bbf167519"
PROTOCOL = Path(__file__).with_name("preflut-reference-condition-protocol.md")
ARMS = ("ordinary-pair", "known-before-after")
PHASES = ("unchanged", "authored")


def render(source, base, output, reverse):
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    weights = source / "weights/preflut.pt"
    if revision != REVISION or digest(weights) != WEIGHTS_SHA:
        raise ValueError("Public model source or weights differ from the frozen experiment")
    sys.path.insert(0, str((source / "code/src").resolve()))
    from preflut.runtime import edit, load_model, read_image, save_image, write_cube
    from preflut.metrics.resize import resize_metric_tensors

    torch.set_num_threads(2)
    device = torch.device("cuda")
    model, decoder, checkpoint = load_model(weights, device)
    settings = checkpoint["inference"]
    subjects = originals(base)
    refs = dict(reference_pairs(base))
    records = {}
    for name in sorted(subjects, reverse=reverse):
        folder = output / name
        folder.mkdir()
        inputs = {
            "target": save(folder / "target.png", subjects[name]),
            **{phase: save(folder / f"reference-{phase}.png", refs[name][phase]) for phase in PHASES},
        }
        files = {"target": folder / "target.png", **{phase: folder / f"reference-{phase}.png" for phase in PHASES}}
        query = read_image(files["target"], 0)[None].to(device)
        condition = resize_metric_tensors(query, size=512)[0]
        endpoints = {
            key: read_image(path, settings["query_size"])[None, None].to(device)
            for key, path in files.items()
        }
        jobs = {
            **{(arm, phase): (phase, "target" if arm == "ordinary-pair" else "unchanged")
               for arm in ARMS for phase in PHASES},
            ("identity", "unchanged"): ("target", "target"),
        }
        renders = {}
        with torch.inference_mode():
            for (arm, phase), (preferred, nonpreferred) in sorted(jobs.items(), reverse=reverse):
                pair = resize_metric_tensors(endpoints[preferred], endpoints[nonpreferred],
                                             size=settings["reference_size"])
                profile = model.encode_references(*pair)
                result, lut, strength = edit(model, decoder, profile, query, .7, condition)
                key = f"{arm}-{phase}"
                png, cube = (folder / f"{key}.{suffix}" for suffix in ("png", "cube"))
                save_image(result[0], png)
                write_cube(lut, cube)
                renders[key] = {"result_sha256": digest(png), "cube_sha256": digest(cube),
                                "effective_strength": strength.item()}
        records[name] = {"input_sha256": inputs, "renders": renders}
    return records, {"weights": WEIGHTS_SHA, "revision": revision,
                     "inference": settings, "device": str(device), "precision": "fp32", "gate_scale": .7}


def pixels(path):
    with Image.open(path) as frame:
        return np.array(frame.convert("RGB"))


def score(base, output):
    cases, views = {}, {}
    for name, original, authored, baseline, regions, paired in cohort(base):
        expected = finish_spatial(original, authored, STRENGTH)
        folder = output / name
        methods = {"13": baseline, "prior-paired": dict(unchanged=original, authored=paired)}
        for arm in ARMS:
            methods[arm] = {phase: pixels(folder / f"{arm}-{phase}.png") for phase in PHASES}
        identity = pixels(folder / "identity-unchanged.png")
        cases[name] = {"identity_mae": float(np.abs(identity.astype(np.int16) - original).mean())}
        for arm, frames in methods.items():
            rows = evaluate(name, original, expected, frames, regions)["regions"]
            gates = {phase: passed_image(zones) for phase, zones in rows.items()}
            cases[name][arm] = {"scores": rows, "passes": {**gates, "joint": all(gates.values())}}
        for phase in PHASES:
            views[f"{name} / {phase}"] = {
                "target": original, "13": baseline[phase],
                "ordinary": methods["ordinary-pair"][phase], "true pair": methods["known-before-after"][phase],
                "desired": expected if phase == "authored" else original,
            }
    return cases, panel(output / "comparison.png", views)


def verify_cube(output):
    folder = output / "repid-0804"
    filter_chain = ("format=rgb24,format=gbrp,zscale=rangein=full:range=full:dither=none,format=gbrpf32le,"
                    "lut3d=file=ordinary-pair-authored.cube:interp=trilinear,"
                    "zscale=rangein=full:range=full:dither=none,format=gbrp")
    result = "ordinary-pair-authored-ffmpeg.png"
    subprocess.run([str(ffmpeg_path()), "-v", "error", "-n", "-nostdin", "-filter_threads", "1",
                    "-i", "target.png", "-vf", filter_chain, "-frames:v", "1", "-threads", "1",
                    "-pix_fmt", "rgb24", result], cwd=folder, check=True, timeout=35)
    difference = np.abs(pixels(folder / result).astype(np.int16) - pixels(folder / "ordinary-pair-authored.png"))
    return {"sha256": digest(folder / result), "mae_rgb8": float(difference.mean()),
            "max_rgb8": int(difference.max()), "passes": int(difference.max()) <= 1}


def run(source, base, output, reverse):
    start = monotonic()
    output.mkdir(parents=True, exist_ok=False)
    records, model = render(source, base, output, reverse)
    cases, board = score(base, output)
    cube = verify_cube(output)
    report = {"protocol_sha256": digest(PROTOCOL), "model": model, "prediction": records,
              "cases": cases, "cube_replay": cube, "board_sha256": board}
    (output / "results.json").write_text(json.dumps(
        report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    if monotonic() - start > 180:
        raise TimeoutError("Exceeded the fixed 180-second comparison budget")
    print({arm: sum(case[arm]["passes"]["joint"] for case in cases.values()) for arm in ARMS})
    print("CUBE readback", cube)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("source", "base", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.source, args.base, args.output, args.reverse)
