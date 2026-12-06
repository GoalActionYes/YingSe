"""Check whether separately photographed ColorCheckers predict a gelled strobe portrait's residual chroma."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageCms


PROTOCOL = Path(__file__).with_name("bacon-gelled-strobe-protocol.md")
PAGE = "https://adrianbacon.com/2019/02/19/does-the-color-temperature-of-your-light-affect-skin-tones-in-photography/"
FILES = {
    "5600-chart": ("5458", (400, 600), "dd076295a8aae7568ce615524182900e7162d56bdfdbaf99f9c96add0bb9b157"),
    "5600-face": ("5457", (400, 500), "ac9ae4a0553af5280223b290177b6bd6910bca67ea037eab192bb661757a4d9a"),
    "3200-chart": ("5459", (400, 600), "ae4d7abe89b890c6df29800896c9f52ea25cd4acf93537a3965fd307e860b914"),
    "3200-face": ("5455", (400, 500), "388d786293e2f37ecc4195a9e74d98375bfe99ce8d6d3fd4b108d259d3787025"),
}
CHART = {
    "5600": [
        ((71, 123, 174, 226, 276, 328), (354, 354, 354, 354, 353, 353)),
        ((73, 124, 175, 226, 277, 328), (405, 405, 405, 405, 404, 404)),
        ((73, 124, 175, 226, 277, 329), (455, 455, 455, 455, 454, 454)),
        ((74, 126, 176, 226, 277, 328), (505, 505, 505, 505, 504, 504)),
    ],
    "3200": [
        ((68, 124, 177, 233, 288, 344), (371, 370, 368, 366, 364, 361)),
        ((69, 126, 181, 236, 290, 346), (424, 423, 422, 420, 418, 416)),
        ((71, 127, 182, 237, 291, 347), (478, 477, 475, 474, 472, 470)),
        ((73, 128, 183, 237, 292, 347), (534, 533, 531, 530, 528, 526)),
    ],
}
FACE = {
    "5600": {"left_cheek": (112, 239, 142, 267), "right_cheek": (248, 236, 275, 264),
             "left_backdrop": (30, 82, 70, 132), "right_backdrop": (340, 90, 375, 142),
             "shirt": (63, 435, 100, 469)},
    "3200": {"left_cheek": (116, 255, 146, 283), "right_cheek": (252, 251, 279, 279),
             "left_backdrop": (30, 82, 70, 132), "right_backdrop": (340, 90, 375, 142),
             "shirt": (63, 435, 100, 469)},
}
FIT_GRAY = [19, 20, 21]
TEST_GRAY = [18, 22]
TEST_COLOR = [0, 1, 7, 14, 17]
FIT_COLOR = sorted(set(range(18)) - set(TEST_COLOR))


def sha(data):
    return sha256(data).hexdigest()


def inspect(name, path):
    file_id, size, expected = FILES[name]
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError(f"Unexpected source file: {name}")
    with Image.open(BytesIO(data)) as image:
        if image.size != size or image.format != "JPEG":
            raise ValueError(f"Unexpected media size or format: {name}")
        exif = image.getexif()
        capture = exif.get_ifd(ExifTags.IFD.Exif)
        icc = image.info["icc_profile"]
        profile = ImageCms.ImageCmsProfile(BytesIO(icc))
        srgb = ImageCms.profileToProfile(image, profile, ImageCms.createProfile("sRGB"), outputMode="RGB")
        lab = cv2.cvtColor(np.asarray(srgb, dtype=np.float32) / 255.0, cv2.COLOR_RGB2Lab)
    record = {
        "author_asset": f"AB7A{file_id}",
        "bytes": len(data),
        "sha256": expected,
        "size": size,
        "icc_sha256": sha(icc),
        "icc_description": ImageCms.getProfileDescription(profile).strip(),
        "camera": str(exif[272]),
        "software": str(exif[305]),
        "capture_local_time": str(capture[36867]),
        "exposure_seconds": str(capture[33434]),
        "f_number": float(capture[33437]),
        "iso": int(capture[34855]),
        "exif_own_white_balance_mode": int(capture[41987]),
    }
    return lab, record


def median_lab(lab, box):
    x1, y1, x2, y2 = box
    return np.median(lab[y1:y2, x1:x2], axis=(0, 1)).astype(np.float64)


def boxes_for_chart(lamp):
    return [(x-8, y-8, x+8, y+8) for xs, ys in CHART[lamp] for x, y in zip(xs, ys, strict=True)]


def distances(before, after, offset, affine):
    base = before[..., 1:]
    ab = after[..., 1:]
    chroma = np.concatenate((ab, np.ones((*ab.shape[:-1], 1))), axis=-1)
    return {"published": np.linalg.norm(ab - base, axis=-1),
            "gray_only": np.linalg.norm(ab + offset - base, axis=-1),
            "chart_affine": np.linalg.norm(chroma @ affine - base, axis=-1)}


def run(source, out, reverse=False):
    films = {}
    identity = {}
    order = sorted(FILES, reverse=reverse)
    for name in order:
        films[name], identity[name] = inspect(name, source / (name + ".jpg"))
    if len({photo["icc_sha256"] for photo in identity.values()}) != 1:
        raise ValueError("The charts and portraits use different embedded profiles")
    cool, warm = (np.asarray([median_lab(films[lamp + "-chart"], box) for box in boxes_for_chart(lamp)])
                  for lamp in ("5600", "3200"))
    offset = np.mean(cool[FIT_GRAY, 1:] - warm[FIT_GRAY, 1:], axis=0)
    fit = FIT_COLOR + FIT_GRAY
    design = np.column_stack((warm[fit, 1:], np.ones(len(fit))))
    affine, _, rank, _ = np.linalg.lstsq(design, cool[fit, 1:], rcond=None)
    if rank != 3:
        raise ValueError("Chart fit is not full rank")
    chart = distances(cool, warm, offset, affine)
    regions = sorted(FACE["5600"])
    a, b = (np.asarray([median_lab(films[lamp + "-face"], FACE[lamp][key]) for key in regions])
            for lamp in ("5600", "3200"))
    face = distances(a, b, offset, affine)
    means = {key: float(values[TEST_COLOR].mean()) for key, values in chart.items()}
    by_region = {region: {key: float(values[i]) for key, values in face.items()}
                 for i, region in enumerate(regions)}
    def improves(row):
        return row["chart_affine"] <= 0.8 * min(row["published"], row["gray_only"])

    gates = {"held_out_color_mean": improves(means)}
    for region, row in by_region.items():
        if region.endswith("cheek"):
            gates[region] = improves(row)
        else:
            gates[region] = row["chart_affine"] <= row["published"] + 1
    report = {
        "protocol_sha256": sha(PROTOCOL.read_text(encoding="utf-8").encode("utf-8")),
        "source_author_page": PAGE,
        "inputs": identity,
        "chart_partitions_zero_based": {"fit_color": FIT_COLOR, "fit_gray": FIT_GRAY,
                                       "test_color": TEST_COLOR, "test_gray": TEST_GRAY},
        "chart_boxes": {lamp: boxes_for_chart(lamp) for lamp in CHART},
        "regions": FACE,
        "model": {"gray_offset": offset.tolist(), "chart_affine": affine.tolist()},
        "chart_delta_ab": {key: values.tolist() for key, values in chart.items()},
        "heldout_color_mean_delta_ab": means,
        "chart_lab": {"5600": cool.tolist(), "3200": warm.tolist()},
        "face_lab": {"5600": dict(zip(regions, a.tolist(), strict=True)),
                     "3200": dict(zip(regions, b.tolist(), strict=True))},
        "portrait_delta_ab": by_region,
        "checks": gates,
        "eligible_for_workbench_replay": all(gates.values()),
    }
    with out.open("x", encoding="utf-8", newline="\n") as saved:
        saved.write(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"heldout": means, "portrait": by_region, "checks": gates}, indent=2))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
