"""Compare a fixed-daylight studio capture change with fixed native warmer and cooler edits."""
from argparse import ArgumentParser
import json
from pathlib import Path
from shutil import copyfile

from audit_opposed_capture_edit_admission import measure, read_rgb
from probe_signature_portrait_opposed_grades import PHASES, prepare
from probe_target_mirror_chroma import digest, json_to
from warm_capture_preflight import read_inputs, registration


SOURCES = {
    "cineo": "3d513f65d7fa76197a233d5144e00ca302556f9365da658862a7cadf29120e45",
    "vortex": "ab6357885cd51724256dc2658280c252b61806c3d9c5f37842fcbcbdfdc8cfa3",
}
AREAS = {
    "cineo": {
        "portrait_a_left": (694, 216, 716, 239), "portrait_a_right": (784, 217, 805, 240),
        "portrait_b_left": (1232, 269, 1258, 295), "portrait_b_right": (1339, 267, 1358, 287),
        "mid_gray": (1181, 610, 1270, 739), "white_strip": (1040, 559, 1130, 575),
    },
    "vortex": {
        "portrait_a_left": (714, 241, 736, 264), "portrait_a_right": (796, 240, 817, 263),
        "portrait_b_left": (1252, 242, 1277, 267), "portrait_b_right": (1350, 244, 1372, 265),
        "mid_gray": (1181, 610, 1270, 739), "white_strip": (1040, 559, 1130, 575),
    },
}
CENTERS = {"portrait_a": (719, 193), "portrait_b": (1258, 244), "card": (1170, 650)}


def crop(frame, light, area):
    height, width = frame.shape[:2]
    x0, y0, x1, y1 = AREAS[light][area]
    return frame[round(y0 * height / 878):round(y1 * height / 878),
                 round(x0 * width / 1560):round(x1 * width / 1560)]


def run(root, presets, renderer, out, reverse):
    jpeg_inputs = out.with_name(out.name + "-input")
    jpeg_inputs.mkdir()
    inputs = []
    for key, expected in SOURCES.items():
        source = root / f"{key}.jpg"
        if digest(source) != expected:
            raise ValueError(f"Unexpected published bytes: {key}")
        copyfile(source, jpeg_inputs / source.name)
        inputs.append(dict(key=key, file=source.name, bytes=source.stat().st_size, sha256=expected))
    for phase in PHASES[1:]:
        filename = f"{phase.title()}.xmp"
        copyfile(presets / filename, jpeg_inputs / filename)
    json_to(jpeg_inputs / "sources.json", inputs)

    captures, _ = read_inputs(root / "cineo.jpg", root / "vortex.jpg")
    first, second = captures.values()
    if first.shape != (878, 1560, 3):
        raise ValueError("Unexpected source size")
    landmarks = {
        name: registration(first[y-32:y+33, x-32:x+33], second[y-32:y+33, x-32:x+33])
        for name, (x, y) in CENTERS.items()
    }
    whole = registration(first, second)
    prepare(jpeg_inputs, renderer, out, reverse, cohort=tuple(SOURCES))

    evidence = json.loads((out / "sources.json").read_bytes())
    photos = {
        light: {
            phase: read_rgb(out / f"{light}-{phase}.png", entry["images"][phase]["sha256"])
            for phase in PHASES
        }
        for light, entry in evidence["images"].items()
    }
    if not all(entry["alignment"][phase]["admitted"] for entry in evidence["images"].values()
               for phase in PHASES[1:]):
        raise ValueError("A grade pair changes the same-image registration")

    rows = {}
    for a, b in (("cineo", "vortex"), ("vortex", "cineo")):
        for key in AREAS[a]:
            landmark = "card" if key in {"mid_gray", "white_strip"} else key.rsplit("_", 1)[0]
            registered = (whole["passed"] and landmarks[landmark]["passed"]
                          and AREAS[a][key] == AREAS[b][key])
            for phase in PHASES[1:]:
                images = [crop(photos[light][state], light, key) for light, state in (
                    (a, "off"), (b, "off"), (a, phase), (b, phase)
                )]
                rows[f"{a}-to-{b}:{key}:{phase}"] = measure(*images, registered)
    report = dict(whole=whole, landmarks=landmarks, window_centers=CENTERS, rectangles=AREAS,
                  development=evidence, scores=rows,
                  totals=dict(regional_or_pixel=sum(x["passes"] for x in rows.values()),
                              pixel=sum(x["pixel_admitted"] for x in rows.values()), tested=len(rows)))
    json_to(out / "qualification.json", report)
    print(report["totals"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("root", "presets", "renderer", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(**vars(args))
