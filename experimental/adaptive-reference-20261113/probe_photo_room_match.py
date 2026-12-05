"""Run Photo Room's published two-image color math on frozen authored photographs."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
from subprocess import run
import sys
from time import monotonic

import numpy as np
from PIL import Image


REVISION = "f78507c1011648337af6ec97c66e90bb4e9331f1"
BLOBS = {
    "LICENSE": "c54b79fa66c52b4529a989da4da2ffe3bf9bfbe0",
    "colormix.py": "bff0c30cd1e127b46b894b5ea16284a065aae4b6",
    "colour.py": "0875f852cf8bc636752b7791c74c134cb303e960",
    "fastops.py": "10cf97069ae5efda34daf31549181552ce799ff9",
    "matchlook.py": "8a316b91f97bbcb22bdf4a5874ee0f87de3fcf42",
    "render_kernels.py": "6b09ad6c60e9c2201ac4bc225eeaa2b2a1462aac",
    "tonecurve.py": "904f0477464b04880584ef540401a102aaa6d7b0",
}
PHASES = ("unchanged", "authored")
ARMS = ("photo-room", "curves-and-sat")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_sources(upstream):
    source = {}
    for name, blob in BLOBS.items():
        data = (upstream / name).read_bytes()
        if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != blob:
            raise ValueError(f"Changed pinned source file {name}")
        source[name] = {"bytes": len(data), "git_blob": blob, "sha256": sha256(data).hexdigest()}
    return source


def native(upstream, target_path, reference_path, output):
    sys.path.insert(0, str(upstream.resolve()))
    import matchlook

    if Path(matchlook.__file__).resolve().parent != upstream.resolve():
        raise RuntimeError("Photo Room import came from a different checkout")
    with Image.open(target_path) as image:
        target = np.asarray(image.convert("RGB"), dtype=np.float32) / 255
    reference = matchlook.load_image(reference_path)
    result = matchlook.derive(target, reference)
    values = result["values"]
    without_wheels_or_bands = {key: value for key, value in values.items()
                               if key in ("tone_curve", "saturation")}
    file_ids = {}
    for arm, params in zip(ARMS, (values, without_wheels_or_bands), strict=True):
        enhanced = matchlook.render(target, params)
        if enhanced.shape != target.shape or not np.isfinite(enhanced).all():
            raise ValueError("Invalid Photo Room render")
        pixels = np.rint(np.clip(enhanced, 0, 1) * 255).astype(np.uint8)
        path = output / f"native-{arm}.png"
        Image.fromarray(pixels).save(path)
        file_ids[arm] = digest(path)
    print(json.dumps({"author_result": result, "native_pngs": file_ids},
                     allow_nan=False, sort_keys=True))


def explore(base, upstream, output, reverse):
    from probe_authored_reference_original_axes import originals
    from probe_canon_authored_cross_scene import reference_pairs
    from probe_target_mirror_chroma import checked_rgb, json_to, save
    from probe_warmth_development_workbench import STRENGTH
    from spatial_render import finish_spatial

    source = check_sources(upstream)
    output.mkdir()
    deadline = monotonic() + 120
    references = dict(reference_pairs(base))
    targets = originals(base)
    predictions = {}
    for name in sorted(targets, reverse=reverse):
        original = targets[name]
        case = output / name
        case.mkdir()
        target_path = case / "target.png"
        original_hash = save(target_path, original)
        predictions[name] = {"target": original_hash, "states": {}}
        states = {**references[name], "identity": original}
        for state in sorted(states, reverse=reverse):
            directory = case / state
            directory.mkdir()
            reference_path = directory / "reference.png"
            reference_hash = save(reference_path, states[state])
            command = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--native",
                       str(upstream), str(target_path), str(reference_path), str(directory)]
            result = run(command, capture_output=True, text=True, encoding="utf-8", check=False,
                         timeout=max(1, deadline - monotonic()))
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or f"Photo Room exited {result.returncode}")
            receipt = json.loads(result.stdout)
            finishes = {}
            for arm, sha in receipt["native_pngs"].items():
                native_pixels = checked_rgb(directory / f"native-{arm}.png", sha)
                frame = finish_spatial(original, native_pixels, STRENGTH)
                finishes[arm] = {"png": save(directory / f"{arm}.png", frame),
                                 "change_from_target": float(np.abs(frame.astype(np.int16) - original).mean())}
            predictions[name]["states"][state] = {
                "reference": reference_hash, **receipt, "finishes": finishes,
            }
        print(name, "native and 80 percent renders saved", flush=True)
    json_to(output / "predictions.json", predictions)
    score(base, output, source, predictions)
    if monotonic() > deadline:
        raise TimeoutError("The experiment exceeded its fixed 120 second replay budget")


def score(base, output, source, predictions):
    from probe_authored_portrait_axis_limits import MANIFESTS, cohort
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image
    from probe_target_mirror_chroma import checked_rgb, json_to, panel
    from probe_warmth_development_workbench import STRENGTH
    from spatial_render import finish_spatial

    results, pictures = {}, {}
    for name, original, edited, baseline, regions, paired in cohort(base):
        expected = finish_spatial(original, edited, STRENGTH)
        receipt = predictions[name]["states"]
        frames = {"13": baseline, "full-pair": dict(unchanged=original, authored=paired)}
        for arm in ARMS:
            frames[arm] = {
                state: checked_rgb(output / name / state / f"{arm}.png", receipt[state]["finishes"][arm]["png"])
                for state in PHASES
            }
        results[name] = {}
        for arm, frame in frames.items():
            values = evaluate(name, original, expected, frame, regions)["regions"]
            passed = {phase: passed_image(regions) for phase, regions in values.items()}
            results[name][arm] = {"scores": values, "passed": {**passed, "joint": all(passed.values())}}
        if not results[name]["full-pair"]["passed"]["joint"]:
            raise ValueError("The archived full-pair positive control did not reproduce")
        for state in PHASES:
            pictures[f"{name} / {state}"] = {
                **{arm: value[state] for arm, value in frames.items()},
                "desired": original if state == "unchanged" else expected,
            }
        print(name, {arm: result["passed"] for arm, result in results[name].items()}, flush=True)
    json_to(output / "evidence.json", {
        "upstream_commit": REVISION, "source": source, "strength": STRENGTH, "manifests": MANIFESTS,
        "predictions": predictions, "cases": results, "board_sha256": panel(output / "compare.png", pictures),
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    if args.native and len(args.paths) == 4:
        native(*args.paths)
    elif not args.native and len(args.paths) == 3:
        explore(*args.paths, args.reverse)
    else:
        parser.error("Provide base, upstream and output, or --native with four worker paths")
