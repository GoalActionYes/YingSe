"""Compare visible-reference-equivalent PNGs through a real 13-series workbench."""
from argparse import ArgumentParser
from base64 import b64decode
from io import BytesIO
from pathlib import Path
import subprocess
from time import monotonic, sleep

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import request, serving
from probe_reference_black_bars import load
from probe_target_mirror_chroma import digest, json_to
from probe_warmth_development_workbench import research13
from reference_color_app.media import ffmpeg_path


STRENGTH = .8
VERSIONS = ("visible", "black-clear", "magenta-clear")


def references(base, out, family):
    rgb = load(base, f"{family}-on")
    image = Image.fromarray(rgb).convert("RGBA")
    width, height = image.size
    margin = 32
    result = {}
    for name, fill in zip(VERSIONS, (None, (0, 0, 0, 0), (255, 0, 180, 0)), strict=True):
        frame = image
        if fill is not None:
            frame = Image.new("RGBA", (width + 2 * margin, height + 2 * margin), fill)
            frame.paste(image, (margin, margin))
        path = out / f"{family}-{name}.png"
        frame.save(path)
        result[name] = path
    return result


def upload(server, path):
    return request(server, "/api/media", path.read_bytes(), path.name)["id"]


def export(server, source, ref, path, strength=STRENGTH):
    args = {"target_id": source, "reference_id": ref}
    mapping = request(server, "/api/analyze", args)["mapping_id"]
    job = request(server, "/api/export", {
        "mapping_id": mapping, "media_id": source, "kind": path.suffix[1:], "strength": strength,
    })
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("Workbench export did not finish")
        sleep(.05)
        job = request(server, "/api/jobs/" + job["id"])
    if job["status"] != "done":
        raise RuntimeError(job)
    path.write_bytes(request(server, job["result_url"]))
    return mapping


def decode_video(path):
    stream = subprocess.run([str(ffmpeg_path()), "-v", "error", "-i", str(path), "-an",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                            capture_output=True, check=True, timeout=30)
    pixels = np.frombuffer(stream.stdout, dtype=np.uint8)
    assert pixels.size == 90 * 360 * 640 * 3
    audio = subprocess.run([str(ffmpeg_path()), "-v", "error", "-i", str(path), "-map", "0:a:0",
                            "-f", "s16le", "pipe:1"], capture_output=True, check=True, timeout=30)
    assert audio.stdout
    return pixels, audio.stdout


def mae(first, second):
    return float(np.abs(np.subtract(first, second, dtype=np.int16)).mean())


def run(base, video, out, baseline):
    torch.set_num_threads(2)
    out.mkdir()
    report = {"baseline": baseline, "source_video": digest(video), "photos": {}, "video": {}}
    with serving(research13(out / "data")) as server:
        group_ids = {}
        for family in ("fuji", "screen"):
            original = out / f"{family}-target.png"
            Image.fromarray(load(base, f"{family}-target")).save(original)
            target = upload(server, original)
            group_ids[family] = {name: upload(server, path) for name, path in references(base, out, family).items()}
            previews, paths = {}, {}
            for name, reference in group_ids[family].items():
                path = out / f"{family}-result-{name}.png"
                mapping = export(server, target, reference, path)
                pix = request(server, "/api/preview", {"mapping_id": mapping, "strength": STRENGTH})["after"]
                previews[name] = np.asarray(Image.open(BytesIO(b64decode(pix.split(",", 1)[1]))))
                paths[name] = path
            images = {name: np.asarray(Image.open(path)) for name, path in paths.items()}
            photo = {name: {"sha256": digest(paths[name]),
                            "png_mae": mae(images["visible"], images[name]),
                            "preview_mae": mae(previews["visible"], previews[name])} for name in VERSIONS}
            photo["hidden_color_mae"] = mae(images["black-clear"], images["magenta-clear"])
            if baseline:
                assert photo["hidden_color_mae"] >= 3
            else:
                assert len({item["sha256"] for item in photo.values() if isinstance(item, dict)}) == 1
                assert all(photo[name]["preview_mae"] == 0 for name in VERSIONS)
            report["photos"][family] = photo
        target = upload(server, video)
        paths = {name: out / f"result-{name}.mp4" for name in VERSIONS}
        for name, path in paths.items():
            export(server, target, group_ids["fuji"][name], path)
        base_rgb, base_audio = decode_video(paths["visible"])
        for name, path in paths.items():
            rgb, audio = decode_video(path)
            np.testing.assert_array_equal(np.frombuffer(base_audio, np.uint8), np.frombuffer(audio, np.uint8))
            report["video"][name] = {"sha256": digest(path), "rgb_mae": mae(base_rgb, rgb),
                                     "frames": 90, "audio_equal": True}
        if not baseline:
            assert all(row["rgb_mae"] == 0 for row in report["video"].values())
    json_to(out / "results.json", report)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--baseline", action="store_true")
    run(**vars(parser.parse_args()))
