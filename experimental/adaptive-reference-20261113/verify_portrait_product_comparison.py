"""Verify the offline comparison and separate displayed lamp changes into luma and chroma."""

from argparse import ArgumentParser
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path

import numpy as np
from PIL import Image


class ReviewPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.links = []
        self.sections = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "form", "input", "iframe"}:
            raise ValueError("The comparison must be a static local page")
        if tag == "img":
            self.images.append(attrs["src"])
        if tag == "a":
            self.links.append(attrs["href"])
        if tag == "section":
            self.sections.append(attrs["id"])


def fingerprint(folder):
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in folder.iterdir() if path.is_file()}


def measure(delta):
    y = (2126 * delta[..., 0].astype(np.int32) + 7152 * delta[..., 1].astype(np.int32)
         + 722 * delta[..., 2].astype(np.int32)) / 10000
    chroma = delta[..., (0, 2)] - y[..., None]
    return dict(rgb_mae=float(np.abs(delta).mean()), luma_mae=float(np.abs(y).mean()),
                chroma_mae=float(np.abs(chroma).mean()), luma_signed_median=float(np.median(y)),
                red_minus_blue_signed_median=float(np.median(delta[..., 0] - delta[..., 2])))


def compare_lamps(row, images, bounds, history):
    case = row["case"]
    subject = case.split("/")[1].split("-from-")[0]
    rectangles = bounds["screen"] | {k: v for k, v in bounds[subject].items() if k.startswith("cheek_")}
    target = images[row["primary"]["target"]["file"]]
    height, width = target.shape[:2]
    x = np.arange(width) * 384 / width
    y = np.arange(height) * 256 / height
    readings = {}
    for label, version in zip(("a", "b"), row["order"]):
        warm = images[row["primary"][label]["file"]]
        cold = images[row["support"][label]["file"]]
        zones = {}
        for zone, (x0, y0, x1, y1) in rectangles.items():
            region = np.ix_((y >= y0) & (y < y1), (x >= x0) & (x < x1))
            original, warm_crop, cold_crop = target[region], warm[region], cold[region]
            values = dict(lamp=measure(warm_crop - cold_crop), relative_warm=measure(warm_crop - original),
                          relative_cold=measure(cold_crop - original))
            old = history["cases"][case]["regions"][version][zone]
            np.testing.assert_allclose(
                [item["rgb_mae"] for item in values.values()],
                [old["lamp_spill"]["off"], old["response"]["warm"]["off_matches_original_mae"],
                 old["response"]["cold"]["off_matches_original_mae"]], rtol=0, atol=1e-12)
            zones[zone] = values
        readings[version] = zones
    return readings


def verify(base, first, second, destination):
    files = fingerprint(first)
    if len(files) != 34 or files != fingerprint(second):
        raise ValueError("The two builds must contain the same 34 files")
    manifest = json.loads((first / "private-manifest.json").read_bytes())
    markup = (first / "compare.html").read_text(encoding="utf-8")
    page = ReviewPage()
    page.feed(markup)
    assert manifest["page_sha256"] == files["compare.html"]
    assert page.sections == ["case-01", "case-02", "case-03", "case-04"]
    assert len(page.images) == len(set(page.images)) == 32
    assert not any(":" in link or "/" in link for link in page.links)
    assert "private-manifest" not in markup and "skin/" not in markup
    assert set(page.images) == {name for name in page.links if name.endswith(".png")}

    bounds_path = Path(__file__).with_name("gros-local-editor-cross-regions.json")
    bounds = json.loads(bounds_path.read_bytes())
    history = json.loads((base / "warmth-development-workbench-b/results.json").read_bytes())
    checked = {}
    lamps = {}
    for row in manifest["cases"]:
        images = {}
        for state in ("primary", "support"):
            for item in row[state].values():
                name = item["file"]
                checked[name] = item["sha256"]
                with Image.open(first / name) as image:
                    assert image.format == "PNG" and image.mode == "RGB" and list(image.size) == item["size"]
                    images[name] = np.asarray(image, dtype=np.int16)
        assert row["primary"]["target"]["sha256"] == row["support"]["target"]["sha256"]
        if row["suite"] == "lamp":
            lamps[row["case"]] = compare_lamps(row, images, bounds, history)
    assert checked == {name: files[name] for name in page.images}
    for suite in ("authored", "lamp"):
        assert {row["order"][0] for row in manifest["cases"] if row["suite"] == suite} == {"stable", "13"}

    report = dict(scope="Consumed development cases; no new inference or ratings", strength=manifest["strength"],
                  identical_files=len(files), decoded_pngs=len(checked),
                  page_sha256=files["compare.html"], archives=manifest["archives"],
                  region_sha256=sha256(bounds_path.read_bytes()).hexdigest(), lamps=lamps)
    with destination.open("x", encoding="utf-8") as file:
        file.write(json.dumps(report, indent=2) + "\n")
    print(f"{len(files)} identical files; {len(checked)} decoded PNGs; {len(lamps) * 2 * 4 * 3} RGB MAEs confirmed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "first", "second", "report"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    verify(args.base, args.first, args.second, args.report)
