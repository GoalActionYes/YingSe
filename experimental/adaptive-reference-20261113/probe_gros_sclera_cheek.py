"""Compare diffuse eye whites and registered cheeks under real lights and edits."""
from argparse import ArgumentParser
from hashlib import file_digest, sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("outputs/adaptive-reference-20261113")
ARCHIVE = ROOT / "gros-portrait-light-input-v3"
REGIONS = Path(__file__).with_name("gros-portrait-light-regions.json")
ANNOTATIONS = Path(__file__).with_name("gros-sclera-cheek-regions.json")
INTAKE = Path("docs/research/2026-11-20-gros-portrait-light-intake-evidence.json")
CUBE = ROOT / "arri-second-film-assets-v1/second-film.cube"
CUBE_SHA = "ef7a8ed92baf4109236131bbb51b3a55a9bbeaff980577f2df845d418096a30a"
SIDES = ("left", "right")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def text_digest(path):
    return sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def input_image(key, identity):
    path = ARCHIVE / f"{key}.jpg"
    if digest(path) != identity["sha256"]:
        raise ValueError(f"Source changed: {key}")
    with Image.open(path) as image:
        return image.convert("RGB")


def native(rectangle):
    return tuple(round(value * 6.75) for value in rectangle)


def eye_box(center):
    x, y = native(center)
    return x - 75, y - 42, x + 75, y + 42


def preview(regions, inputs, output):
    sheet = Image.new("RGB", (960, 1720), "white")
    draw = ImageDraw.Draw(sheet)
    for row, key in enumerate(sorted(inputs)):
        person, light = key.split("-")
        original = input_image(key, inputs[key])
        for col, center in enumerate(regions[person][light]["eyes"]):
            x, y = 22 + col * 480, 20 + row * 284
            crop = original.crop(eye_box(center)).convert("L")
            sheet.paste(crop.resize((450, 252), Image.Resampling.NEAREST), (x, y))
            draw.text((x + 345, y + 257), f"{key} {SIDES[col]}", fill="black")
            for offset in range(0, 150, 10):
                draw.text((x + offset * 3, y - 13), str(offset), fill="black")
            for offset in range(0, 84, 10):
                draw.text((x - 18, y + offset * 3), str(offset), fill="black")
    sheet.save(output)


def linear(rgb):
    value = rgb.astype(np.float64) / 255
    return np.where(value <= .04045, value / 12.92, ((value + .055) / 1.055) ** 2.4)


def assay(pixels):
    flat = pixels.reshape(-1, 3)
    usable = flat[((flat >= 8) & (flat <= 247)).all(axis=1)]
    fraction = len(usable) / len(flat)
    score = None
    if len(usable) >= 20 and fraction >= .9:
        rgb = linear(usable)
        score = float(np.median(100 * np.log(rgb[:, 0] / rgb[:, 2])))
    return {"count": len(flat), "usable": len(usable), "rb": score}


def warm(rgb):
    value = linear(rgb) * np.exp([.05, 0, -.05])
    encoded = np.where(value <= .0031308, 12.92 * value, 1.055 * value ** (1 / 2.4) - .055)
    return np.rint(np.clip(encoded, 0, 1) * 255).astype(np.uint8)


def render_film(rgb, processors, converted, quantize):
    view, inverse, film = processors
    log = converted(rgb.astype(np.float32) / 255, inverse)
    restored = quantize(converted(log, view))
    if np.abs(restored.astype(np.int16) - rgb).max() > 1:
        raise ValueError("Invalid display round trip")
    return quantize(converted(converted(log, film), view))


def compare(before, after):
    pairs = [(before[region]["rb"], after[region]["rb"]) for region in ("cheek", "eye")]
    if any(value is None for values in pairs for value in values):
        return None
    cheek, eye = (new - old for old, new in pairs)
    residual = cheek - eye
    return {"cheek": cheek, "eye": eye, "residual": residual,
            "retained": residual / cheek if abs(cheek) >= 2 else None}


def measure(regions, inputs, output):
    from probe_arri_sdr_renderability import transforms
    from probe_arri_shared_look import converted, quantize

    if digest(CUBE) != CUBE_SHA:
        raise ValueError("Frozen Film B changed")
    processors = transforms(CUBE)
    annotations = read(ANNOTATIONS)
    output.mkdir()
    data, written = {}, {}
    for key, identity in sorted(inputs.items()):
        person, light = key.split("-")
        guide = regions[person][light]
        frame = input_image(key, identity)
        data[key] = {}
        for side, center in zip(SIDES, guide["eyes"], strict=True):
            origin_x, origin_y, end_x, end_y = eye_box(center)
            x0, y0, x1, y1 = annotations[key][side]
            if not (0 <= x0 < x1 <= end_x - origin_x and 0 <= y0 < y1 <= end_y - origin_y):
                raise ValueError(f"Annotation outside eye crop: {key} {side}")
            eye_rect = (origin_x + x0, origin_y + y0, origin_x + x1, origin_y + y1)
            eye = np.array(frame.crop(eye_rect))
            cheek = np.array(frame.crop(native(guide[f"cheek_{side}"])))
            raw = {"cheek": cheek, "eye": eye}
            edits = {
                "raw": raw,
                "local": {"cheek": warm(cheek), "eye": eye},
                "film": {name: render_film(rgb, processors, converted, quantize) for name, rgb in raw.items()},
            }
            scores = {}
            for edit, patches in edits.items():
                scores[edit] = {}
                for name, rgb in patches.items():
                    path = output / f"{key}-{side}-{edit}-{name}.png"
                    Image.fromarray(rgb).save(path)
                    written[path.name] = digest(path)
                    scores[edit][name] = assay(rgb)
            data[key][side] = scores
    edits = {key: {side: {edit: compare(scores["raw"], scores[edit])
                         for edit in ("local", "film")}
                   for side, scores in entry.items()}
             for key, entry in data.items()}
    people = sorted({key.split("-")[0] for key in inputs})
    lights = {person: {side: compare(data[f"{person}-cold"][side]["raw"],
                                     data[f"{person}-warm"][side]["raw"])
                       for side in SIDES}
              for person in people}
    report = {"inputs": {key: row["sha256"] for key, row in inputs.items()},
              "annotations_sha256_lf": text_digest(ANNOTATIONS), "original_regions_sha256_lf": text_digest(REGIONS),
              "film_b_sha256": CUBE_SHA, "patch_sha256": written,
              "measurements": data, "lighting": lights, "edits": edits}
    (output / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    inputs = read(INTAKE)["photos"]
    (preview if args.preview else measure)(read(REGIONS), inputs, args.output)
