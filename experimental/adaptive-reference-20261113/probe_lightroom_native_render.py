"""Measure native Lightroom and darktable grade differences and replay the JPEGs through YingSe."""

from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from xml.etree import ElementTree

import numpy as np
from PIL import Image, ImageOps

from probe_jianying_course_paired import COURSE, digest, request, serving


PROTOCOL = Path(__file__).with_name("lightroom-native-render-protocol.md")
SAME_CAPTURE = "05da3b1"
UPSTREAM = "ba81fa122dfacea0659d457eb3c14314f8fb2bf4"
INTAKE_SHA = "49729e0fa93c8193c81b2251bd90a6585a99258e2d7ada0cb14d1931d2717ef7"
CHECKPOINT = "d8d8e6727a44100e6fedb11b605a17e33afc675de7448d4ebcf6d24d492ad4c9"
EDITORS = {"lightroom": "cases", "darktable": "out/darktable"}
CASES = {"baseline": "01-baseline", "hsl": "17-hsl", "split": "18-split-toning"}
XMP = "{http://ns.adobe.com/camera-raw-settings/1.0/}"
OPERATIONS = {
    "hsl": {"HueAdjustmentRed": 30, "SaturationAdjustmentBlue": -50, "LuminanceAdjustmentYellow": 40},
    "split": {"SplitToningShadowHue": 220, "SplitToningShadowSaturation": 30, "SplitToningHighlightHue": 40,
              "SplitToningHighlightSaturation": 30, "SplitToningBalance": 20},
}
REGIONS = {
    "dark_fabric": (137, 212, 167, 234), "white_fabric": (188, 265, 238, 282),
    "chart_white": (556, 708, 565, 716), "chart_gray": (609, 708, 618, 716),
    "red_fabric": (482, 139, 500, 159), "blue_fabric": (235, 114, 266, 133),
    "yellow_thread": (705, 144, 719, 173),
}


def read_rgb(path):
    with Image.open(path) as ImageFile:
        image = ImageOps.exif_transpose(ImageFile)
        return np.array(image.convert("RGB"), dtype=np.uint8)


def input_files(source):
    receipt_path = source / "intake.json"
    if digest(receipt_path) != INTAKE_SHA:
        raise ValueError("The pinned source receipt changed")
    receipt = json.loads(receipt_path.read_bytes())
    if receipt["upstream_commit"] != UPSTREAM:
        raise ValueError("The published revision changed")
    for name, asset in receipt["assets"].items():
        data = (source / name).read_bytes()
        blob = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if len(data) != asset["size"] or digest(source / name) != asset["sha256"] or blob != asset["blob_sha1"]:
            raise ValueError(f"Published asset changed: {name}")
    xmp = {}
    for operation, expected in OPERATIONS.items():
        tree = ElementTree.parse(source / "cases" / f"{CASES[operation]}.xmp")
        attributes = {key.removeprefix(XMP): value for element in tree.iter()
                      for key, value in element.attrib.items() if key.startswith(XMP)}
        fields = {key: int(attributes[key]) for key in expected}
        if fields != expected:
            raise ValueError(f"Operation metadata changed: {operation}")
        xmp[operation] = {"fields": fields, "version": attributes["Version"],
                          "process_version": attributes["ProcessVersion"]}
    paths = {(editor, case): source / folder / f"{filename}.jpg"
             for editor, folder in EDITORS.items() for case, filename in CASES.items()}
    originals = {name: read_rgb(path) for name, path in paths.items()}
    for editor in EDITORS:
        shape = originals[editor, "baseline"].shape
        if any(originals[editor, case].shape != shape for case in CASES):
            raise ValueError(f"Dimensions changed within {editor}")
    return paths, originals, receipt, xmp


def region_color(image):
    height, width = image.shape[:2]
    records = {}
    for key, (x0, y0, x1, y1) in REGIONS.items():
        left, right = round(x0 * width / 1200), round(x1 * width / 1200)
        top, bottom = round(y0 * height / 800), round(y1 * height / 800)
        records[key] = np.mean(image[top:bottom, left:right], axis=(0, 1))
    return records


def direction(a, b):
    a_length, b_length = np.linalg.norm(a), np.linalg.norm(b)
    error = float(np.abs(a - b).mean())
    informative = max(a_length, b_length) / np.sqrt(3) >= 3
    cosine = float(a @ b / (a_length * b_length)) if min(a_length, b_length) > 0 else None
    ratio = float(a_length / b_length) if b_length else None
    return {"observed": a.tolist(), "expected": b.tolist(), "mean_rgb8_error": error,
            "direction_cosine": cosine, "amplitude_ratio": ratio, "signal": bool(informative),
            "passed": bool(informative and error <= 3 and cosine is not None and cosine >= .90
                           and ratio is not None and .75 <= ratio <= 1.25)}


def delta(edited, before):
    return {name: after - before[name] for name, after in edited.items()}


def photo_in_app(server, original, reference, target_level):
    mapping = request(server, "/api/analyze", dict(target_id=original, reference_id=reference))
    mid = mapping["mapping_id"]
    record = server.store.get_mapping_record(mid)
    job = request(server, "/api/export", dict(mapping_id=mid, media_id=original, strength=target_level, kind="png"))
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("YingSe PNG export exceeded 90 seconds")
        sleep(.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(job["error"])
    metadata = record["diagnostics"]
    route = {"aligned": bool(metadata.get("certified_aligned", {}).get("accepted")),
             "engine": metadata.get("engine")}
    if replay := metadata.get("same_capture_replay"):
        route["replay_accepted"] = bool(replay.get("accepted"))
        route["replay_reason"] = replay.get("reason")
    return request(server, job["result_url"]), route


def render(course, paths, original, out, reverse, same_capture):
    revision = subprocess.check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    expected = SAME_CAPTURE if same_capture else COURSE
    if not revision.startswith(expected):
        raise ValueError("Unexpected workbench checkout")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    from spatial_render import finish_spatial
    if same_capture:
        from same_capture_workbench import make_candidate
        server = make_candidate(out / "app-data")
    else:
        from spatial_workbench import make_spatial_workbench
        server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    if server.store.engine.checkpoint_sha != CHECKPOINT:
        server.server_close()
        raise ValueError("The frozen 13 checkpoint changed")
    cases = [(target, ref, case) for target in EDITORS for ref in EDITORS for case in CASES]
    if reverse:
        cases.reverse()
    rows = {}
    with serving(server):
        ids = {name: request(server, "/api/media", path.read_bytes(), path.name)["id"]
               for name, path in paths.items()}
        for target, ref, case in cases:
            tag = f"{target}-from-{ref}-{case}"
            data, route = photo_in_app(server, ids[target, "baseline"], ids[ref, case], .8)
            file = out / f"{tag}.png"
            file.write_bytes(data)
            image = read_rgb(file)
            baseline = original[target, "baseline"]
            wanted = finish_spatial(baseline, original[target, case], .8)
            if case == "baseline" and target == ref:
                np.testing.assert_array_equal(image, baseline)
            observed = delta(region_color(image), region_color(baseline))
            expected = delta(region_color(wanted), region_color(baseline))
            rows[tag] = {
                "route": route, "png_sha256": digest(file),
                "frame_rgb8_mae": float(np.abs(image.astype(np.int16) - wanted).mean()),
                "regional": {key: direction(observed[key], expected[key]) for key in REGIONS}
            }
            print(f"{tag} has RGB8 MAE {rows[tag]['frame_rgb8_mae']:.3f} (route {route})", flush=True)
    return rows, revision


def run(source, course, out, reverse, same_capture):
    paths, originals, intake, xmp = input_files(source)
    sample = {key: region_color(image) for key, image in originals.items()}
    native = {}
    for operation in OPERATIONS:
        lr, dt = [delta(sample[editor, operation], sample[editor, "baseline"]) for editor in EDITORS]
        native[operation] = {key: direction(dt[key], lr[key]) for key in REGIONS}
    out.mkdir(parents=True, exist_ok=False)
    rows, version = render(course, paths, originals, out, reverse, same_capture)
    report = {"protocol_sha256": digest(PROTOCOL), "source": intake, "operations": xmp,
              "regions": REGIONS, "course_sha": version, "checkpoint": CHECKPOINT,
              "native_darktable_vs_lightroom_relative_to_own_baselines": native,
              "product_exports": rows}
    (out / "evidence.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("source", "course", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--same-capture", action="store_true")
    run(**vars(parser.parse_args()))
