"""Compare an authored film recipe across two RAW portraits using normal exports."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from probe_commons_authored_portrait_replay import admit, pixels, replay
from probe_lutbench_shared_look_coverage import measure
from probe_rawmakase_warm_portraits import areas_for, compare_frames, imported_exports
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, Case, Picture
from spatial_render import finish_spatial


SUBJECTS = ("home", "statue")
PHASES = ("off", "on")
PROTOCOL = Path(__file__).with_name("pixls-creator-gold200-protocol.md")
REGIONS = Path(__file__).with_name("pixls-creator-gold200-regions.json")


def prepare(source, output):
    receipt = json.loads((source / "receipt.json").read_bytes())
    output.mkdir()
    metadata = {}
    for name in SUBJECTS:
        pngs = {}
        pairs = {}
        for phase in PHASES:
            a, b = (receipt["rounds"][round_key][name][phase] for round_key in ("a", "b"))
            shape = (a["height"], a["width"], 4)
            if shape != (b["height"], b["width"], 4) or a["state"] != b["state"]:
                raise ValueError(f"Changed render state between rounds: {name}/{phase}")
            frames = []
            for label, row in (("a", a), ("b", b)):
                folder = output / label
                folder.mkdir(exist_ok=True)
                src = source / label / row["file"]
                if digest(src) != row["sha256"]:
                    raise ValueError(f"Changed RGBA: {src.name}")
                rgba = np.fromfile(src, np.uint8).reshape(shape)
                if (rgba[..., 3] != 255).any():
                    raise ValueError(f"Non-opaque output: {src.name}")
                frame = rgba[..., :3].copy()
                frames.append(frame)
                pngs.setdefault(label, {})[phase] = save(folder / f"{name}-{phase}.png", frame)
            rounds_diff = frames[0].astype(np.int16) - frames[1]
            pairs[phase] = {"max_repeat_error": int(np.abs(rounds_diff).max()),
                            "repeat_mae": float(np.abs(rounds_diff).mean())}
        alignment = {}
        for label in ("a", "b"):
            before, after = [pixels(Picture(output / label / f"{name}-{phase}.png", pngs[label][phase])) for phase in PHASES]
            geometry, admitted = admit(before, after)
            alignment[label] = {"metrics": geometry, "admitted": admitted}
        metadata[name] = {"pngs": pngs, "repeat": pairs, "alignment": alignment}
    json_to(output / "sources.json", {"receipt_sha256": digest(source / "receipt.json"),
                                      "recipe": receipt["recipe"], "photos": metadata})
    print(json.dumps(metadata, indent=2), flush=True)


def run(prepared, output, repeat):
    torch.set_num_threads(4)
    manifest = json.loads((prepared / "sources.json").read_bytes())
    bounds = json.loads(REGIONS.read_bytes())
    order = SUBJECTS[::-1] if repeat == "b" else SUBJECTS
    photos = manifest["photos"]
    if not all(photos[name]["alignment"][repeat]["admitted"] for name in order):
        raise ValueError("Registration failed; see the saved source diagnostics")
    pictures = {name: {phase: Picture(prepared / repeat / f"{name}-{phase}.png",
                                     photos[name]["pngs"][repeat][phase]) for phase in PHASES}
                for name in order}
    cases = {name: Case(pictures[name]["off"], {f"{other}-{phase}": pictures[other][phase]
                                              for other in order if other != name for phase in PHASES}, {})
             for name in order}
    output.mkdir()
    receipts = imported_exports(output, cases)
    json_to(output / "exports.json", receipts)

    results, boards = {}, {}
    for name, case in cases.items():
        (other,) = (key for key in order if key != name)
        original = pixels(case.target)
        expected = finish_spatial(original, pixels(pictures[name]["on"]), STRENGTH)
        regions = areas_for(original, bounds[name])
        rows, strips = compare_frames(output, name, case, original, expected, regions, receipts)
        results.update(rows)
        frame, fit = replay(pixels(pictures[other]["off"]), pixels(pictures[other]["on"]), original)
        for phase in PHASES:
            label = f"{name}-from-{other}-{phase}"
            truth = expected if phase == "on" else original
            diagnostic = frame if phase == "on" else original
            record = {"fit": fit if phase == "on" else {"accepted": True, "identity": True}}
            if diagnostic is not None:
                scores = {zone: measure(diagnostic, original, truth, mask) for zone, mask in regions.items()}
                record.update(regions=scores, passed=passed_image(scores),
                              sha256=save(output / f"{label}-paired.png", diagnostic))
            results[label]["paired_diagnostic"] = record
        boards.update(strips)
    panel_hash = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "results.json", {"source": manifest, "protocol_sha256": digest(PROTOCOL),
                                      "versions": {"stable": STABLE_SHA, "13": CHECKPOINT},
                                      "strength": STRENGTH, "region_sha256": digest(REGIONS),
                                      "panel_sha256": panel_hash, "cases": dict(sorted(results.items()))})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("source", type=Path)
    prep.add_argument("output", type=Path)
    execute = commands.add_parser("run")
    execute.add_argument("prepared", type=Path)
    execute.add_argument("output", type=Path)
    execute.add_argument("--repeat", choices=("a", "b"), default="a")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.source, args.output)
    else:
        run(args.prepared, args.output, args.repeat)
