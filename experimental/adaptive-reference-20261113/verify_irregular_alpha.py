"""Verify hidden RGB never changes a visible-equivalent reference's grade."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from threading import Thread
from time import monotonic, sleep
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image, ImageDraw

from reference_color_app.media import ffmpeg_path
from spatial_workbench import make_spatial_workbench


SOURCE_FILES = {
    "fuji": (
        "fuji-classic-chrome-v1/inputs/portrait-off.png", "40eb31bb6e0a231352c264a98e3d9c78e73c3e97de088f109484ef598bdf5021",
        "fuji-classic-chrome-v1/inputs/cherry-on.png", "5d794bed4f34cf811bf44ba8089e0610bdec8e44924743618883a02cbc3f7602",
    ),
    "screen": (
        "uw-screen-light-control-v1/target.png", "aaaf60dcdfab6a08de22f29f3394d8d6d08f3f318d41e700995aec068536b2c2",
        "uw-screen-light-control-v1/zoom_video2/base-on.png", "5c5d8ea32d75f983dcd15122d70766fc7f20c4f1a1b4cd3c0954da9e0217a41f",
    ),
}


def sha(data):
    return sha256(data).hexdigest()


def request(server, route, body=None, name=None):
    headers = {}
    if name:
        headers = {"Content-Type": "application/octet-stream", "X-Filename": name}
    elif body is not None:
        body = json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
    with urlopen(Request(f"http://127.0.0.1:{server.server_port}{route}", data=body, headers=headers),
                 timeout=60) as response:
        return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()


def checked_file(base, name, expected):
    path = base / name
    if sha(path.read_bytes()) != expected:
        raise ValueError(f"Fixture changed: {name}")
    return path


def upload(server, path):
    return request(server, "/api/media", path.read_bytes(), path.name)["id"]


def save_reference(image, path):
    options = {"lossless": True, "exact": True} if path.suffix == ".webp" else {}
    image.save(path, **options)
    if options:
        with Image.open(path) as decoded:
            np.testing.assert_array_equal(np.asarray(decoded), np.asarray(image))


def rgba_fixtures(img, out, family, reference_format="png"):
    rgb = np.asarray(img.convert("RGB"))
    h, w = rgb.shape[:2]
    mask = Image.new("L", (w, h))
    draw = ImageDraw.Draw(mask)
    draw.ellipse((w//12, h//12, w-w//12-1, h-h//12-1), fill=144)
    draw.ellipse((w//10, h//10, w-w//10-1, h-h//10-1), fill=255)
    draw.ellipse((w//4, h//4, w//3, h//3), fill=0)
    alpha = np.asarray(mask)
    source = {}
    for key, hidden in (("clear-black", [0, 0, 0]), ("clear-magenta", [255, 0, 180]), ("visible-changed", [0, 0, 0])):
        value = rgb if key != "visible-changed" else np.clip(rgb.astype(np.int16) + [34, 5, -32], 0, 255)
        pixels = np.where(alpha[..., None] > 0, value, hidden).astype(np.uint8)
        result = Image.fromarray(pixels)
        result.putalpha(mask)
        path = out / f"{family}-{key}.{reference_format}"
        save_reference(result, path)
        source[key] = path
    with Image.open(source["clear-black"]) as black, Image.open(source["clear-magenta"]) as magenta:
        bed = Image.new("RGBA", (w, h), (121, 121, 121, 255))
        assert Image.alpha_composite(bed, black).tobytes() == Image.alpha_composite(bed, magenta).tobytes()
    return source


def export(server, target, reference, path):
    analysis = request(server, "/api/analyze", {"target_id": target, "reference_id": reference})
    mapping = analysis["mapping_id"]
    kind = path.suffix[1:]
    job = request(server, "/api/export", dict(mapping_id=mapping, media_id=target, strength=.8, kind=kind))
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() >= deadline:
            raise TimeoutError(f"{kind} export took more than 90 seconds")
        sleep(.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(job["error"])
    path.write_bytes(request(server, job["result_url"]))
    diagnostics = server.store.get_mapping_record(mapping)["diagnostics"]
    if kind != "png":
        return None, diagnostics
    preview = request(server, "/api/preview", dict(mapping_id=mapping, strength=.8))["after"]
    return b64decode(preview.split(",", 1)[1]), diagnostics


def read_rgb(data):
    with Image.open(BytesIO(data)) as im:
        return np.asarray(im.convert("RGB"), dtype=np.int16)


def mae(a, b):
    return float(np.abs(a - b).mean())


def video_results(server, base, out, reference_format="png"):
    path = checked_file(base, "reference-alpha-video-with-tone.mp4",
                        "8205a0d43b39dccc22dc5d1d91c155b7a2cd255dc525a29cbd277bed3884c818")
    target = upload(server, path)
    cases = {}
    for name in ("clear-black", "clear-magenta"):
        reference = upload(server, out / f"screen-{name}.{reference_format}")
        result = out / f"screen-{name}-graded.mp4"
        export(server, target, reference, result)
        cmd = [str(ffmpeg_path()), "-v", "error", "-nostdin", "-i", str(result)]
        frame_bytes = subprocess.check_output(
            [*cmd, "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], timeout=40)
        audio_bytes = subprocess.check_output(
            [*cmd, "-map", "0:a:0", "-f", "s16le", "pipe:1"], timeout=40)
        if len(frame_bytes) != 90 * 360 * 640 * 3 or not audio_bytes:
            raise ValueError("Unexpected video or audio length")
        cases[name] = {"result": sha(result.read_bytes()), "frames": 90, "rgb8": sha(frame_bytes),
                       "audio_bytes": len(audio_bytes), "pcm": sha(audio_bytes)}
    return cases


def masked_cube_results(server, out, reference_format="png"):
    source = np.random.default_rng(25).integers(65, 190, size=(96, 96, 3), dtype=np.uint8)
    path = out / "cube-source.png"
    Image.fromarray(source).save(path)
    target = upload(server, path)
    cases = {}
    for name, hidden in (("clear-black", (0, 0, 0, 0)), ("clear-magenta", (255, 0, 180, 0))):
        ref = Image.fromarray(source + np.array([12, 5, 3], dtype=np.uint8)).convert("RGBA")
        ref.paste(hidden, (43, 39, 58, 53))
        path = out / f"cube-reference-{name}.{reference_format}"
        save_reference(ref, path)
        result = out / f"masked-{name}.cube"
        _, diagnostics = export(server, target, upload(server, path), result)
        cases[name] = {"sha256": sha(result.read_bytes()),
                       "aligned": diagnostics["certified_aligned"]["accepted"]}
    return cases


def run(base, out, reverse, extra_exports, reference_format="png"):
    out.mkdir(parents=True, exist_ok=False)
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    report = {}
    try:
        for family, (dst, dst_sha, src, src_sha) in sorted(SOURCE_FILES.items(), reverse=reverse):
            target = upload(server, checked_file(base, dst, dst_sha))
            visible = checked_file(base, src, src_sha)
            with Image.open(visible) as img:
                paths = {"opaque": visible, **rgba_fixtures(img, out, family, reference_format)}
            pngs, previews, fingerprints = {}, {}, {}
            for tag, ref in sorted(paths.items(), reverse=reverse):
                result = out / f"{family}-{tag}-graded.png"
                preview, diagnostics = export(server, target, upload(server, ref), result)
                data = result.read_bytes()
                pngs[tag], previews[tag] = read_rgb(data), read_rgb(preview)
                fingerprints[tag] = {"source": sha(ref.read_bytes()), "result": sha(data), "preview": sha(preview),
                                     "grid": diagnostics["grid_sha256"],
                                     "aligned": diagnostics["certified_aligned"]["accepted"]}
            report[family] = {"identities": fingerprints,
                              "hidden_png_delta": mae(pngs["clear-black"], pngs["clear-magenta"]),
                              "hidden_preview_delta": mae(previews["clear-black"], previews["clear-magenta"]),
                              "visible_edit_delta": mae(pngs["clear-black"], pngs["visible-changed"])}
            print(family, report[family]["hidden_png_delta"], report[family]["hidden_preview_delta"],
                  report[family]["visible_edit_delta"], flush=True)
        if extra_exports:
            report["video"] = video_results(server, base, out, reference_format)
            report["fixed_cube"] = masked_cube_results(server, out, reference_format)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    (out/"evidence.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--extra-exports", action="store_true")
    parser.add_argument("--reference-format", choices=("png", "webp"), default="png")
    run(**vars(parser.parse_args()))
