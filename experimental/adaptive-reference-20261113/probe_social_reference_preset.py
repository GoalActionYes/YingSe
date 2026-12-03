"""Measure whether the same published Lightroom preset survives a change of source platform."""
from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_commons_authored_portrait_replay import admit
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, read_export, record_routes, research13
from reference_color_app.media import decode_image


ROOT = Path(__file__).resolve().parent
TARGET_SHA = "aabfdaa2da58d78c1d8c3d748c08d9118b372873480f4dd619863ae8cfb3eea9"
COMMIT = "1b8fd5fef32969a7ba4d5b593afb6a1e78d0d10e"
STATES = {"original.jpg": "base", "ST-WG.jpg": "gold", "ST-CN01.jpg": "cinematic"}
SOURCES = ("FB", "TL", "TW")
TARGETS = ("4383", "4639")
REGIONS = ("whole", "face", "pale")
PROTOCOL = ROOT / "social-reference-preset-protocol.md"
MANIFEST = ROOT / "social-reference-preset-inputs.json"


def thumbnail(array, longest=768):
    if max(array.shape[:2]) <= longest:
        return array
    height, width = array.shape[:2]
    scale = longest / max(height, width)
    return np.asarray(Image.fromarray(array).resize((round(width * scale), round(height * scale)),
                                                    Image.Resampling.LANCZOS))


def prepare(source, out):
    assets = json.loads(MANIFEST.read_bytes())
    expected = {(channel, state) for channel in ("PRE", *SOURCES) for state in STATES}
    if assets["commit"] != COMMIT or {(row["platform"], row["name"]) for row in assets["files"]} != expected:
        raise ValueError("Unexpected published asset list")
    identities, decoded, refs = {}, {}, {}
    for entry in assets["files"]:
        group, filename = entry["platform"], entry["name"]
        path = source / group / filename
        payload = path.read_bytes()
        git_blob = sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
        if git_blob != entry["blob"] or len(payload) != entry["bytes"]:
            raise ValueError(f"Unexpected public file: {path}")
        role = f"{group}-{STATES[filename]}"
        with Image.open(path) as original:
            if original.format != "JPEG":
                raise ValueError(f"Unexpected encoded format: {path}")
            identities[role] = {"jpeg_sha256": digest(path), "bytes": len(payload),
                                "icc_embedded": bool(original.info.get("icc_profile")),
                                "app11_segments": sum(kind == "APP11" for kind, _ in original.applist)}
        frame = decode_image(path)
        decoded[role], refs[role] = frame, Picture(path, identities[role]["jpeg_sha256"])
        identities[role]["shape"] = list(frame.shape)

    geometry, eligible = {}, []
    for group in SOURCES:
        checks = geometry[group] = {}
        for state in STATES.values():
            old = thumbnail(decoded[f"PRE-{state}"])
            variant = thumbnail(decoded[f"{group}-{state}"])
            result, matches = admit(old, variant)
            checks[state] = {**result, "admitted": matches}
        if all(row["admitted"] for row in checks.values()):
            eligible.append(group)
    admitted = ["PRE", *eligible]
    native = {key: value for key, value in refs.items() if key.split("-", 1)[0] in admitted}
    controls = out / "resized"
    controls.mkdir()
    for group in eligible:
        for state in STATES.values():
            size = tuple(decoded[f"{group}-{state}"].shape[1::-1])
            before = Image.fromarray(decoded[f"PRE-{state}"])
            pixels = np.asarray(before.resize(size, Image.Resampling.LANCZOS))
            key = f"resize-{group}-{state}"
            file = controls / f"{key}.png"
            native[key] = Picture(file, save(file, pixels))
    return native, decoded, identities, geometry, eligible


def export(server, root, cases):
    """Send the original file bytes with their matching suffix through the public endpoint."""
    assets = {}
    deadline = monotonic() + 360
    receipt = dict(outputs={}, identities={}, targets={})

    def uploaded(picture):
        if picture.sha256 not in assets:
            if digest(picture.path) != picture.sha256:
                raise ValueError(f"Changed input: {picture.path}")
            response = request(server, "/api/media", picture.path.read_bytes(), "image" + picture.path.suffix)
            assets[picture.sha256] = response["id"]
        return assets[picture.sha256]

    for key, case in cases.items():
        folder = root / "cases" / key
        folder.mkdir(parents=True)
        target = uploaded(case.target)
        receipt["targets"][key] = case.target.sha256
        _, check = actual_png(server, target, target, root / f"identity-{case.target.sha256}.png")
        receipt["identities"][case.target.sha256] = check
        rows = receipt["outputs"][key] = {}
        for name, picture in case.references.items():
            if monotonic() > deadline:
                raise TimeoutError("Exceeded 360-second workbench budget")
            frame, checksum = actual_png(server, target, uploaded(picture), folder / f"{name}.png")
            rows[name] = {"reference": picture.sha256, "output": checksum, "shape": list(frame.shape)}
        print(f"{key}: {len(rows)} cross-content exports", flush=True)
    record_routes(root / "session", receipt)
    return receipt


def assess(frames, areas, group):
    states, fits = {}, {}
    for state in STATES.values():
        prior, platform = frames[f"PRE-{state}"], frames[f"{group}-{state}"]
        resized = frames[f"resize-{group}-{state}"]
        variant, baseline = platform.astype(np.int16), prior.astype(np.int16)
        limited = resized.astype(np.int16)
        states[state] = {name: {
            "native_to_pre": float(np.abs(variant[mask] - baseline[mask]).mean()),
            "resized_to_pre": float(np.abs(limited[mask] - baseline[mask]).mean()),
            "native_to_resized": float(np.abs(variant[mask] - limited[mask]).mean()),
        } for name, mask in areas.items()}
        if state != "base":
            fits[state] = {}
            for name, mask in areas.items():
                ideal = baseline[mask].astype(np.float64) - frames["PRE-base"][mask]
                actual = variant[mask].astype(np.float64) - frames[f"{group}-base"][mask]
                strength = float(np.abs(ideal).mean())
                numerator = np.sum(ideal * actual)
                projection = float(numerator / np.sum(ideal * ideal)) if strength >= 1 else None
                fits[state][name] = {"pre_effect_mae": strength, "response_projection": projection}
    bounded = all(row["native_to_pre"] <= 3 for state in states.values() for row in state.values())
    pure_scale = [
        f"{state}:{zone}" for state, rows in states.items() for zone, row in rows.items()
        if row["native_to_pre"] > 3 and row["resized_to_pre"] > 3 and row["native_to_resized"] <= 1
    ]
    any_effect = all(any(row["response_projection"] is not None for row in scale.values())
                     for scale in fits.values())
    kept_style = all(value is None or .75 <= value <= 1.25 for scale in fits.values()
                     for value in (row["response_projection"] for row in scale.values()))
    return dict(rgb8_mae=states, style_response=fits, all_drift_bounded=bounded, supported=any_effect,
                all_style_projected=kept_style, reproduced_by_resize=pure_scale)


def metrics(out, archive, refs, cases, receipt, platforms):
    results, boards = {}, {}
    for key, case in cases.items():
        original = checked_rgb(case.target.path, case.target.sha256)
        identity = checked_rgb(refs / f"identity-{case.target.sha256}.png",
                               receipt["identities"][case.target.sha256])
        saved = receipt["outputs"][key]
        folder = refs / "cases" / key
        frames = {name: read_export(folder / f"{name}.png", row["output"], original.shape)
                  for name, row in saved.items()}
        with np.load(archive / f"1831-to-{key}" / "areas.npz") as source:
            masks = {name: source[name] for name in REGIONS}
        same_image = np.array_equal(original, identity)
        outcomes = {}
        for group in platforms:
            tested = assess(frames, masks, group)
            tested["passed"] = (same_image and tested["all_drift_bounded"]
                                and tested["supported"] and tested["all_style_projected"])
            outcomes[group] = tested
        boards[key] = {state: {"original": original, **{
            source: frames[f"{source}-{state}"] for source in ("PRE", *platforms)
        }} for state in STATES.values()}
        results[key] = {"same_image": same_image, "platforms": outcomes}
    saved = {name: panel(out / f"target-{name}-compare.png", frames) for name, frames in boards.items()}
    return results, saved


def run(base, source, out, reverse=False):
    torch.set_num_threads(4)
    out.mkdir()
    bench = out / "bench"
    bench.mkdir()
    images, decoded, inputs, geometry, eligible = prepare(source, out)
    archive = base / "repid-held-targets-a"
    known = checked_json(archive / "results.json", TARGET_SHA)
    roles = dict(sorted(images.items(), reverse=reverse))
    targets = reversed(TARGETS) if reverse else TARGETS
    cases = {key: Case(Picture(archive / "inputs" / f"{key}-original.png",
                               known["inputs"][f"{key}-original"]["png"]), roles, {}) for key in targets}
    with serving(research13(bench / "session")) as server:
        receipt = export(server, bench, cases)
    json_to(out / "render-receipt.json", receipt)
    scored, comparisons = metrics(out, archive, bench, cases, receipt, eligible)
    ref_board = {state: {name: thumbnail(decoded[f"{name}-{state}"], 320)
                         for name in ("PRE", *SOURCES)} for state in STATES.values()}
    json_to(out / "results.json", dict(inputs=inputs, geometry=geometry, eligible=eligible, scores=scored,
                                      render_receipt=digest(out / "render-receipt.json"),
                                      reference_panel=panel(out / "reference-inputs.png", ref_board),
                                      comparisons=comparisons, protocol=digest(PROTOCOL),
                                      input_manifest=digest(MANIFEST)))
    print("Eligible published profiles:", eligible, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
