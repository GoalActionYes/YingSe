"""Render the fixed second-target native and YingSe preview comparison."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from probe_jianying_heldout_mapping import SCREENSHOTS, VIEWPORT
from probe_jianying_portrait_strength import SIZE, cheek_warmth, measure_responses, sample


def checked(path, checksum):
    data = path.read_bytes()
    if sha256(data).hexdigest() != checksum:
        raise ValueError(f"Media identity changed: {path.name}")
    return data


def comparison_board(path, previews, captured):
    width, height = 390, 261
    canvas = Image.new("RGB", (3 * width + 88, 3 * (height + 49) + 70), "#171a1f")
    draw = ImageDraw.Draw(canvas)
    font_file = Path("C:/Windows/Fonts/msyh.ttc")
    title = ImageFont.truetype(str(font_file), 28)
    label = ImageFont.truetype(str(font_file), 20)
    fill = "#f1f3f5"
    draw.text((20, 16), "同一目标第 1 秒  ·  剪映原生预览与映色成片", font=title, fill=fill)
    for row, role in enumerate(("off", "cyan", "warm")):
        row_label = {"off": "关闭调色", "cyan": "青光参考", "warm": "同一参考加暖"}[role]
        crops = (previews[role].crop(VIEWPORT), captured[80][role], captured[100][role])
        labels = (("剪映原生预览", "映色成片", "映色成片") if role == "off" else
                  ("剪映 80 档预览", "映色 80% 成片", "映色 100% 成片"))
        for col, (name, crop) in enumerate(zip(labels, crops, strict=True)):
            x, y = 20 + col * (width + 24), 63 + row * (height + 49)
            draw.text((x, y), f"{row_label} · {name}", font=label, fill=fill)
            canvas.paste(crop.resize((width, height), Image.Resampling.BILINEAR), (x, y+31))
    canvas.save(path)


def summarize(source, manifest, output):
    files = json.loads(manifest.read_bytes())
    capture = files["local_preview_capture"]
    regions = files["measurement_regions"]
    names = {label: SCREENSHOTS[label] for label in ("off", "cyan", "warm")}
    previews, captured, readings = {}, {}, {}
    for label, filename in names.items():
        data = checked(source / "native-preview-comparison" / filename, capture["local_media_sha256"][filename])
        with Image.open(BytesIO(data)) as image:
            previews[label] = image.convert("RGB")
        readings[label] = sample(data, tuple(capture["jianying_window_size_px"]), VIEWPORT, regions)
    inset = tuple(capture["jianying_viewport_crop_xyxy"])
    repeats = {"cyan": "cyan-80-repeat-window.jpeg", "warm": "warm-80-window.jpeg"}
    for role, name in repeats.items():
        data = checked(source / "native-preview-comparison" / name, capture["local_media_sha256"][name])
        with Image.open(BytesIO(data)) as image:
            if image.convert("RGB").crop(inset).tobytes() != previews[role].crop(inset).tobytes():
                raise ValueError(f"Repeated native preview changed: {role}")
    states = ("off", "cyan", "warm")

    def effects(entries):
        responses = measure_responses(*(entries[label] for label in states))
        return {"zones": responses, "cheek_warmth": cheek_warmth(responses),
                "cheek_cooling": -sum(responses["cyan_vs_bypass"][side]["red_minus_blue"]
                                      for side in ("left_cheek", "right_cheek")) / 2}

    scores = {"native": effects(readings)}
    media = files["yingse"]["outputs_sha256"]
    for name, digest in media.items():
        checked(source / "yingse" / name, digest)
    if media["cyan-0.png"] != media["warm-0.png"]:
        raise ValueError("YingSe bypass must match for both references.")
    for level in (80, 100):
        cases = {"off": "cyan-0.png", "cyan": f"cyan-{level}.png", "warm": f"warm-{level}.png"}
        captured[level], readings = {}, {}
        for label, name in cases.items():
            data = checked(source / "yingse" / name, media[name])
            readings[label] = sample(data, SIZE, regions=regions)
            with Image.open(BytesIO(data)) as image:
                captured[level][label] = image.convert("RGB")
        scores[str(level)] = effects(readings)
    output.mkdir()
    board = output / "compare.png"
    comparison_board(board, previews, captured)
    receipt = {"responses": scores, "board_sha256": sha256(board.read_bytes()).hexdigest()}
    (output / "comparison.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                           encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("source", "manifest", "output"):
        parser.add_argument(argument, type=Path)
    summarize(**vars(parser.parse_args()))
