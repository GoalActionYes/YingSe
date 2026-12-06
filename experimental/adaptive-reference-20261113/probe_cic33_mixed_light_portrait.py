"""Qualify a published mixed-light portrait and replay three verified figure roles in YingSe."""

from argparse import ArgumentParser
from pathlib import Path
from subprocess import check_output
import json
import sys
from time import monotonic, sleep

import cv2
import numpy as np
from PIL import Image
from pypdf import PdfReader

from probe_jianying_course_paired import digest, request, serving


PROTOCOL = Path(__file__).with_name("cic33-mixed-light-portrait-protocol.md")
CANDIDATE = "c50a7a88d266cc84f4afcad01506c173f6de5f56"
PDF = "bb1e153d29283c2e3e8cc6e882719a64e17d135e85a79b4d26972138d60162dc"
TARGET = "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2"
FIGURES = {
    "figure10": (3, 2, "IM75.jpg", "a2f4abb3f3b1447c7c497d1aea6b81130308b8f256c447358233725f7b1db5da"),
    "figure11": (3, 3, "IM76.jpg", "7ca91249a248b8e1a444f25d40dc1b8a8b343691b60c00f169ccc8eab302b6f3"),
    "figure13": (4, 1, "IM83.jpg", "c60ae9c8446bafdab1af2c210e1f88da569f42380eb0889bf8a3e9e770635414"),
}
PANELS = {
    "mixed": ("figure13", (5, 3, 176, 178), ((61, 65), (123, 64))),
    "edited": ("figure13", (359, 3, 534, 178), ((417, 65), (480, 64))),
    "daylight": ("figure11", (443, 3, 550, 142), ((472, 54), (522, 49))),
    "mixed_from_diagram": ("figure10", (270, 63, 402, 198), ((307, 113), (363, 113))),
}
COMMON_PANEL = (27, 14, 116, 128)
FACE_AREAS = {
    "face": (28, 24, 115, 128),
    "left_cheek": (34, 63, 62, 92),
    "right_cheek": (87, 63, 113, 92),
    "nose_and_mouth": (57, 69, 87, 126),
}
RESULT_AREAS = {
    "left_cheek": (446, 317, 477, 350), "right_cheek": (550, 317, 582, 350),
    "left_screen": (154, 206, 206, 267), "right_screen": (816, 206, 868, 267),
}


def crop(image, box):
    left, top, right, bottom = box
    return image[top:bottom, left:right]


def aligned_face(img, box, eyes):
    p0, p1 = (complex(*coords) for coords in eyes)
    desired0, desired1 = complex(46, 52), complex(97, 52)
    gain = (desired1 - desired0) / (p1 - p0)
    shift = desired0 - gain * (p0 - complex(*box[:2]))
    matrix = np.array([[gain.real, -gain.imag, shift.real], [gain.imag, gain.real, shift.imag]])
    panel = crop(img, box)
    coverage = cv2.warpAffine(np.ones(panel.shape[:2], dtype=np.float32), matrix, (144, 160),
                              flags=cv2.INTER_LINEAR)
    if not np.all(crop(coverage, COMMON_PANEL) == 1):
        raise ValueError("The common field still contains pixels outside a source panel")
    return cv2.warpAffine(panel, matrix, (144, 160), flags=cv2.INTER_LINEAR)


def load_figures(source, out):
    if digest(source / "paper.pdf") != PDF:
        raise ValueError("The publisher PDF changed")
    reader = PdfReader(source / "paper.pdf")
    figures, captures = {}, {}
    for name, (page, index, filename, expected) in FIGURES.items():
        image = reader.pages[page].images[index]
        asset = out / filename
        asset.write_bytes(image.data)
        if image.name != filename or digest(asset) != expected or image.image.mode != "RGB":
            raise ValueError("The published figure object changed")
        figures[name] = np.asarray(image.image)
    for name, (figure, box, eyes) in PANELS.items():
        face = aligned_face(figures[figure], box, eyes)
        path = out / f"{name}.png"
        Image.fromarray(crop(face, COMMON_PANEL)).save(path)
        captures[name] = face
    return captures


def section(captures, left, right, diagnose_alignment):
    checks = {}
    for name, box in FACE_AREAS.items():
        before, after = (crop(captures[key], box) for key in (left, right))
        result = diagnose_alignment(before, after)
        result["passed"] = result["same_coordinates"] and max(map(abs, result["shift"])) <= 1
        checks[name] = result
    return checks


def median_delta(before, after, box, aligned):
    old, new = (crop(image, box).astype(np.int16) for image in (before, after))
    return np.median(new - old, axis=(0, 1)) if aligned else np.median(new, axis=(0, 1)) - np.median(old, axis=(0, 1))


def vectors(before, after, areas, aligned=True):
    return {name: median_delta(before, after, box, aligned).tolist() for name, box in areas.items()}


def export(server, source, ref, output):
    mapping = request(server, "/api/analyze", dict(target_id=source, reference_id=ref))["mapping_id"]
    job = request(server, "/api/export", dict(mapping_id=mapping, media_id=source, strength=.8, kind="png"))
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() >= deadline:
            raise TimeoutError("Normal PNG export did not finish")
        sleep(.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(job["error"])
    output.write_bytes(request(server, job["result_url"]))
    with Image.open(output) as image:
        return np.array(image.convert("RGB"))


def compare_exports(out, target, reverse):
    from spatial_workbench import make_spatial_workbench
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    names = ["daylight", "mixed", "edited"]
    if reverse:
        names.reverse()
    with serving(server):
        original = request(server, "/api/media", target.read_bytes(), "target.png")["id"]
        identity = export(server, original, original, out / "same-target.png")
        with Image.open(target) as image:
            np.testing.assert_array_equal(identity, np.asarray(image.convert("RGB")))
        results = {}
        for name in names:
            ref = request(server, "/api/media", (out / f"{name}.png").read_bytes(), f"{name}.png")["id"]
            results[name] = export(server, original, ref, out / f"target-from-{name}.png")
    return {
        "mixed_vs_daylight": vectors(results["daylight"], results["mixed"], RESULT_AREAS),
        "edit_vs_mixed": vectors(results["mixed"], results["edited"], RESULT_AREAS),
        "hashes": {file.name: digest(file) for file in sorted(out.glob("target-from-*.png"))},
        "identity": digest(out / "same-target.png"),
    }


def run(source, target, candidate, out, reverse):
    revision = check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
    if revision != CANDIDATE or digest(target) != TARGET:
        raise ValueError("The frozen candidate or independent development target changed")
    sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(candidate))
    from audit_opposed_capture_edit_admission import measure
    from probe_portrait_published_edits import diagnose_alignment

    cv2.setNumThreads(1)
    out.mkdir(exist_ok=False, parents=True)
    faces = load_figures(source, out)
    pairs = (("mixed", "daylight"), ("mixed", "edited"), ("mixed", "mixed_from_diagram"))
    geometry = {right: section(faces, left, right, diagnose_alignment) for left, right in pairs}
    geometry_pass = {key: all(row["passed"] for row in result.values()) for key, result in geometry.items()}
    protocol = {"source": "https://doi.org/10.2352/CIC.2025.33.1.5",
                "pdf": PDF, "figure_sha": FIGURES, "panels": PANELS, "common_panel": COMMON_PANEL, "source_areas": FACE_AREAS,
                "output_areas": RESULT_AREAS, "target": TARGET,
                "protocol_sha256": digest(PROTOCOL), "candidate": revision}
    paired = {}
    for name, box in FACE_AREAS.items():
        original = crop(faces["mixed"], box).astype(np.int16)
        daylight = crop(faces["daylight"], box).astype(np.int16)
        edited = crop(faces["edited"], box).astype(np.int16)
        paired[name] = measure(original, daylight, edited, daylight,
                               geometry_pass["daylight"] and geometry_pass["edited"])
    response = compare_exports(out, target, reverse)
    results = {"identities": protocol, "geometry": geometry, "geometry_pass": geometry_pass,
               "capture_vs_edit": paired, "actual_yingse_exports": response}
    (out / "evidence.json").write_text(json.dumps(results, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                      encoding="utf-8")
    print(json.dumps(geometry_pass), response["mixed_vs_daylight"], response["edit_vs_mixed"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("source", "target", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
