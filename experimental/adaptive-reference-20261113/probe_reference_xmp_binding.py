"""Compare actual exports when the reference JPEG's visible pixels lack or disagree with XMP."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from audit_variable_lighting_author_warmth import standard_xmp
from probe_darktable_author_wheel_cube import read_cube
from probe_darktable_author_wheel_portability import color_row, REGION_FILE, score_target
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_rawmakase_warm_portraits import areas_for
from probe_target_mirror_chroma import checked_rgb, digest, json_to, save
from probe_warmer_author_choice import access
from probe_warmth_development_workbench import research13
from spatial_render import finish_spatial
from triplet_color import to_srgb


ROLES = ("complex", "simple")
CAPTURE_SHA = "998d75cf4f312535ef445f13cadd825850f6b55bde2ebad08b17245ba6768e1a"
PORTABILITY_RECEIPT = "a8c7327bf971a63cb7db03edf3bf3bf97d7cd03f974daef2bce0acaf483059ea"
CUBE_RECEIPT = "fa0cd8938a74c4cac4c1cd869a46e2b20fef475de0578d73935236fd8734166b"


def replace_packet(jpeg, segment=b""):
    try:
        _, start, end = standard_xmp(jpeg)
    except ValueError:
        start = end = 2
    return jpeg[:start] + segment + jpeg[end:]


def decoded(jpeg):
    with Image.open(BytesIO(jpeg)) as photo:
        rgb, _ = to_srgb(photo)
        return np.asarray(rgb)


def signature(packet):
    _, params, blend = color_row(packet)
    return sha256(params + blend).hexdigest()


def bank_role(jpeg, roles):
    if b"HasExtendedXMP" in jpeg or b"http://ns.adobe.com/xmp/extension/" in jpeg:
        return None, "extended-packet"
    try:
        packet, _, _ = standard_xmp(jpeg)
    except ValueError:
        return None, "no-standard-packet"
    try:
        selected = roles.get(signature(packet))
    except (ValueError, KeyError):
        return None, "no-compatible-record"
    return (selected, "known-settings") if selected else (None, "unknown-settings")


def mean_error(first, second):
    return float(np.abs(first.astype(np.int16) - second.astype(np.int16)).mean())


def run(base, out, reverse=False):
    source = base / "warmer-author-choice-source"
    portable = base / "darktable-author-wheel-20261204-c"
    cubes = base / "darktable-author-wheel-cube-20261204-f"
    access(source)
    if digest(cubes / "evidence.json") != CUBE_RECEIPT or digest(portable / "evidence.json") != PORTABILITY_RECEIPT:
        raise ValueError("Changed frozen replay receipts")
    warm_path = base / "gros-capture-opposed-prepare-a-source/p2-warm.jpg"
    if digest(warm_path) != CAPTURE_SHA:
        raise ValueError("Changed warm-lit camera control")
    warm = warm_path.read_bytes()
    jpgs = {role: (source / f"portrait-{role}.jpg").read_bytes() for role in ROLES}
    segments, identities = {}, {}
    for role, jpeg in jpgs.items():
        packet, start, end = standard_xmp(jpeg)
        segments[role] = jpeg[start:end]
        identities[signature(packet)] = role
    if len(identities) != 2:
        raise ValueError("Two distinct known color balance settings are required")
    inputs = {
        **{role: (jpeg, None) for role, jpeg in jpgs.items()},
        **{f"{role}-stripped": (replace_packet(jpeg), role) for role, jpeg in jpgs.items()},
        "simple-with-complex-record": (replace_packet(jpgs["simple"], segments["complex"]), "simple"),
        "warm-capture": (warm, None),
        "warm-with-simple-record": (replace_packet(warm, segments["simple"]), "warm-capture"),
        **{f"popanz-{role}": ((source / f"warm-{role}.jpg").read_bytes(), None) for role in ("base", "edit")},
    }

    native = json.loads((portable / "evidence.json").read_bytes())["native"]
    cube_receipt = json.loads((cubes / "evidence.json").read_bytes())
    target_path = portable / "raw-off.png"
    original = checked_rgb(target_path, native["raw-off"]["png_sha256"])
    areas = areas_for(original, json.loads(REGION_FILE.read_bytes())["home"])
    baseline_ref = {
        role: finish_spatial(original, checked_rgb(portable / f"raw-{role}.png", native[f"raw-{role}"]["png_sha256"]), .8)
        for role in ROLES
    }
    out.mkdir()
    for name, (jpeg, _) in inputs.items():
        (out / f"{name}.jpg").write_bytes(jpeg)
    replay = {}
    for role, cube_sha in cube_receipt["cube_sha256"].items():
        cube = cubes / f"Tim-{role}-sRGB-80.cube"
        if digest(cube) != cube_sha:
            raise ValueError("Changed local replay table")
        replay[role] = read_cube(cube, original)

    measured, automatic, chosen = {}, {}, {}
    order = tuple(inputs)[::-1] if reverse else tuple(inputs)
    with serving(research13(out / "state")) as server:
        target_id = request(server, "/api/media", target_path.read_bytes(), "target.png")["id"]
        for name in order:
            jpeg, equivalent = inputs[name]
            pixels = decoded(jpeg)
            if equivalent:
                np.testing.assert_array_equal(pixels, decoded(inputs[equivalent][0]))
            reference_id = request(server, "/api/media", jpeg, f"{name}.jpg")["id"]
            automatic[name], old_sha = actual_png(server, target_id, reference_id, out / f"{name}-13.png")
            role, status = bank_role(jpeg, identities)
            chosen[name] = automatic[name] if role is None else replay[role]
            chosen_sha = save(out / f"{name}-xmp-route.png", chosen[name])
            measured[name] = dict(
                jpeg_sha256=sha256(jpeg).hexdigest(), decoded_rgb_sha256=sha256(pixels.tobytes()).hexdigest(),
                pixels_equivalent_to=equivalent, settings_role=role, reason=status,
                ordinary_png_sha256=old_sha, route_png_sha256=chosen_sha,
            )
    for name, row in measured.items():
        equivalent = row["pixels_equivalent_to"]
        if equivalent:
            if row["ordinary_png_sha256"] != measured[equivalent]["ordinary_png_sha256"]:
                raise ValueError(f"XMP-only change altered the old 13 output: {name}")
            row["route_difference_from_pixel_equivalent_rgb8"] = mean_error(chosen[name], chosen[equivalent])
    grades = {role: chosen[role] for role in ROLES}
    scores = score_target(original, baseline_ref, grades, areas)
    wrong = chosen["simple-with-complex-record"]
    expected = baseline_ref["simple"]
    neutral = {name: mean_error(wrong[mask], expected[mask]) for name, mask in areas.items()}
    evidence = dict(cases=measured, grade_scores=scores, wrong_version_error_rgb8=neutral,
                    recipe_source_count=1, checkpoint_sha256=server.store.engine.checkpoint_sha,
                    portable_reference_sha256=PORTABILITY_RECEIPT, cube_receipt_sha256=CUBE_RECEIPT)
    print({name: row["settings_role"] for name, row in measured.items()}, flush=True)
    print("Native color outcome:", scores["passed"], "wrong version:", neutral, flush=True)
    json_to(out / "results.json", evidence)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.resolve(), args.output.resolve(), args.reverse)
