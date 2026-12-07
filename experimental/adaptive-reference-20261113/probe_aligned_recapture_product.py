"""Measure the course impact of existing same-frame certificates on known recaptures."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import sys
from pathlib import Path
from subprocess import check_output
from unittest.mock import patch

import numpy as np
from PIL import Image

from probe_jianying_course_paired import digest, request, serving
from probe_s24_native_cube import download


COURSE = "ac6469f0d8b686759817fdfadee4974fb98077ac"
STRENGTH = .8
Y = np.array((.2126, .7152, .0722))


def analyze(cases, source, out, reverse):
    from spatial_workbench import make_spatial_workbench
    from spatial_store import fit_aligned

    order = list(reversed(cases)) if reverse else list(cases)
    decision = {name: {} for name in cases}
    for route in ("native", "forced-grid"):
        server = make_spatial_workbench(out / route, enhanced=True, monochrome_reference=True)
        with serving(server):
            fitter = fit_aligned if route == "native" else lambda *_args, **_kwargs: {"accepted": False, "reason": "control"}
            with patch("spatial_store.fit_aligned", fitter):
                for name in order:
                    media = []
                    for role in ("target", "reference"):
                        file = source / f"{name}-{role}.png"
                        if digest(file) != cases[name]["inputs"][file.name]:
                            raise ValueError(f"Input changed: {file.name}.")
                        media.append(request(server, "/api/media", file.read_bytes(), file.name)["id"])
                    reply = request(server, "/api/analyze", {"target_id": media[0], "reference_id": media[1]})
                    assumed_fixed = route == "native"
                    if reply["fixed_cube_supported"] != assumed_fixed:
                        raise ValueError(f"The expected route changed: {name} / {route}.")
                    download(server, reply["mapping_id"], media[0], out / f"{name}-{route}.png")
                    decision[name][route] = {"offers_fixed_cube": bool(reply["fixed_cube_supported"])}
    return decision


def compare(cases, source, out, decisions):
    from probe_aligned_cubic_fine_residual import fine_residual
    from probe_target_mirror_chroma import panel

    def read(path):
        with Image.open(path) as image:
            return np.array(image.convert("RGB"))

    scores, pictures = {}, {}
    for name, row in cases.items():
        original, target_style = (read(source / f"{name}-{role}.png") for role in ("target", "reference"))
        native, spatial = (read(out / f"{name}-{arm}.png") for arm in ("native", "forced-grid"))
        levels = original @ Y
        pale = (np.ptp(original, axis=-1) <= 20) & (levels >= 40) & (levels <= 220)
        expected = original if row["group"] == "negatives" else np.rint(original * .2 + target_style * .8).astype(np.uint8)
        errors = {}
        for style, image in (("native", native), ("forced-grid", spatial)):
            difference = np.abs(image.astype(np.int16) - expected)
            errors[style] = {"whole": float(difference.mean()),
                             "pale": float(difference[pale].mean()) if pale.sum() >= 256 else None}
        scores[name] = {"group": row["group"], "errors": errors,
                        "pale_pixels": int(pale.sum()), "route": decisions[name],
                        "source_fine_residual": fine_residual(original, target_style),
                        "native_to_grid_mae": float(np.abs(native.astype(np.int16) - spatial).mean())}
        label = name if not name.startswith("CHROMA") else "CHROMA white recapture"
        pictures[label] = {"target": original, "reference": target_style,
                          "native fixed": native, "ordinary grid": spatial, "expected": expected}
    panel(out / "comparison.png", pictures)
    return scores


def run(source, course, out, reverse):
    root = course.resolve()
    if check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip() != COURSE:
        raise ValueError("The replay must use the recorded course build.")
    sys.path.insert(0, str(root / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(root))
    receipt = source / "inputs.json"
    fixtures = json.loads(receipt.read_bytes())["rows"]
    if len(fixtures) != 5 or sum(v["group"] == "negatives" for v in fixtures.values()) != 3:
        raise ValueError("Unexpected recapture or authored controls.")
    out.mkdir()
    decisions = analyze(fixtures, source, out, reverse)
    scores = compare(fixtures, source, out, decisions)
    result = {"course": COURSE, "inputs": sha256(receipt.read_bytes()).hexdigest(), "cases": scores,
              "hashes": {p.name: digest(p) for p in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    for name, row in scores.items():
        print(name, row["errors"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("course", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
