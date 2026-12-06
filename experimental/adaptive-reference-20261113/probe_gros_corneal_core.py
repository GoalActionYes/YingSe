"""Audit native eye reflection pixels before using them as a colour cue."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, JpegImagePlugin

from probe_gros_sclera_cheek import ARCHIVE, INTAKE, REGIONS, SIDES, eye_box, input_image, read


# Relative to the established eye crop; selected on the grayscale board.
CENTERS = {
    "01-cold": [(130, 40), (61, 35)],
    "01-warm": [(103, 36), (44, 34)],
    "02-cold": [(134, 54), (74, 49)],
    "02-warm": [(138, 47), (76, 35)],
    "03-cold": [(84, 37), (66, 38)],
    "03-warm": [(77, 35), (73, 37)],
}
RADIUS = 6


def measure(patch):
    rgb = np.asarray(patch)
    gray = np.asarray(patch.convert("L"))
    core = gray >= max(160, int(gray.max()) - 30)
    valid = np.all((rgb >= 8) & (rgb <= 247), axis=2)
    core_n = int(core.sum())
    valid_core_n = int(np.count_nonzero(core & valid))
    partially_white = np.any(rgb == 255, axis=2)
    fully_white = np.all(rgb == 255, axis=2)
    return {
        "peak_gray": int(gray.max()),
        "center_rgb": rgb[RADIUS, RADIUS].tolist(),
        "core_pixels": core_n,
        "usable_core_pixels": valid_core_n,
        "usable_core_fraction": valid_core_n / core_n if core_n else 0,
        "core_any_255": int(np.count_nonzero(core & partially_white)),
        "core_all_255": int(np.count_nonzero(core & fully_white)),
        "window_any_255": int(np.count_nonzero(partially_white)),
        "window_all_255": int(np.count_nonzero(fully_white)),
        "peripheral_usable_at_least_100_gray": int(np.count_nonzero((gray >= 100) & ~core & valid)),
        "passes": valid_core_n >= 20 and valid_core_n >= .9 * core_n,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    regions = read(REGIONS)
    inputs = read(INTAKE)["photos"]
    rows = sorted(CENTERS, reverse=args.reverse)
    measurements = {}
    preview = Image.new("RGB", (424, 1080), "white")
    draw = ImageDraw.Draw(preview)
    for key in rows:
        person, lamp = key.split("-")
        original = input_image(key, inputs[key])
        with Image.open(ARCHIVE / f"{key}.jpg") as jpeg:
            sampling = JpegImagePlugin.get_sampling(jpeg)
        measurements[key] = {"jpeg_sampling_code": sampling, "sides": {}}
        for column, side in enumerate(SIDES):
            x, y = CENTERS[key][column]
            guide = regions[person][lamp]["eyes"][column]
            ox, oy, right, bottom = eye_box(guide)
            cx, cy = ox + x, oy + y
            box = (cx - RADIUS, cy - RADIUS, cx + RADIUS + 1, cy + RADIUS + 1)
            if box[0] < ox or box[1] < oy or box[2] > right or box[3] > bottom:
                raise ValueError(f"Reflection outside eye crop: {key}, {side}")
            patch = original.crop(box)
            path = args.output / f"{key}-{side}.png"
            patch.save(path)
            data = measure(patch)
            measurements[key]["sides"][side] = {
                "center_in_eye_crop": [x, y],
                "native_box_xyxy": list(box),
                "png_sha256": sha256(path.read_bytes()).hexdigest(),
                **data,
            }
            left = 20 + column * 210
            top = sorted(CENTERS).index(key) * 180 + 6
            preview.paste(patch.resize((156, 156), Image.Resampling.NEAREST), (left, top))
            draw.text((left, top + 158), f"{key} {side}: {data['usable_core_pixels']}/{data['core_pixels']}", fill="black")
    complete = [
        person for person in ("01", "02", "03")
        if all(row["passes"] for lamp in ("cold", "warm")
               for row in measurements[f"{person}-{lamp}"]["sides"].values())
    ]
    result = {
        "source_sha256": {key: inputs[key]["sha256"] for key in CENTERS},
        "measurements": measurements,
        "bilateral_complete_people": complete,
        "admitted_for_followup": len(complete) >= 2,
    }
    preview.save(args.output / "compare.png")
    (args.output / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
