"""Compare hashed native Jianying exports with the course app on the same fixture."""

from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image, ImageDraw


COURSE = "1f21f3480ccc16ced4034b46f9dae7e1f23ff76d"
FIXTURES = {
    "source": ("01-目标视频.mp4", "ed5095191a8c5f142e59f8fc5807ba3a35c8dd0eff05b45c57f65b7bf03ca759"),
    "reference": ("02-暖色参考图.png", "d4059fdfa51be5d5b5a971827f7a3dc419bec1101b3192edf9409491102ab367"),
    "jianying-0": ("导出结果/未调色.mp4", "bae5aaa0587c0e534ea54e51b7e97e79f9d9127869c30ac5e55ceecaed7c028d"),
    "jianying-50": ("导出结果/半强度.mp4", "311add6d270976beff001489fa22f0a6553b10c3bc9e2b30e420fe0c53a2a9fb"),
    "jianying-100": ("导出结果/最大强度.mp4", "2b12b6b9b1f474951a44e160848777e09fa0b27c6c82eecebfc2b4f44a4d32ff"),
}
TIMES = (0.5, 1.0, 7.5)
LEVELS = (0, 50, 100)
SIZE = (960, 540)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def get_fixtures(source):
    paths = {name: source / asset for name, (asset, _) in FIXTURES.items()}
    for name, path in paths.items():
        if digest(path) != FIXTURES[name][1]:
            raise ValueError(f"Historical fixture identity changed: {name}")
    return paths


@contextmanager
def serving(server):
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(server, route, body=None, filename=None):
    headers = {}
    if filename is not None:
        headers = {"Content-Type": "application/octet-stream", "X-Filename": filename}
    elif body is not None:
        body = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    url = f"http://127.0.0.1:{server.server_port}{route}"
    with urlopen(Request(url, data=body, headers=headers), timeout=60) as response:
        return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()


def render(course, out, fixtures, levels):
    revision = subprocess.check_output(["git", "-C", str(course), "rev-parse", "HEAD"], text=True).strip()
    if revision != COURSE:
        raise ValueError("Course checkout does not match the frozen comparison version")
    sys.path.insert(0, str(course / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(course))
    from reference_color_app.media import ffmpeg_path
    from spatial_workbench import make_spatial_workbench

    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    with serving(server):
        original = request(server, "/api/media", fixtures["source"].read_bytes(), "target.mp4")["id"]
        reference = request(server, "/api/media", fixtures["reference"].read_bytes(), "reference.png")["id"]
        mapping = request(server, "/api/analyze", dict(target_id=original, reference_id=reference, time_seconds=1))
        mid = mapping["mapping_id"]
        record = server.store.get_mapping_record(mid)
        for level in levels:
            job = request(server, "/api/export", dict(mapping_id=mid, media_id=original, strength=level/100, kind="mp4"))
            deadline = monotonic() + 90
            while job["status"] in ("queued", "running"):
                if monotonic() > deadline:
                    raise TimeoutError(f"Course export at {level}% did not finish")
                sleep(0.1)
                job = request(server, f"/api/jobs/{job['id']}")
            if job["status"] != "done":
                raise RuntimeError(f"Course export failed at {level}%: {job['error']}")
            result = out / f"yingse-{level}.mp4"
            result.write_bytes(request(server, job["result_url"]))
            fixtures[f"yingse-{level}"] = result
            print(f"Course MP4 at {level}% exported.", flush=True)
    diagnostics = record["diagnostics"]
    alignment = diagnostics.get("certified_aligned", {})
    return ffmpeg_path(), dict(course_sha=revision, model_sha=server.store.engine.checkpoint_sha,
                               analysis_time_seconds=record["analysis_time"], engine=diagnostics.get("engine"),
                               same_frame=bool(alignment.get("accepted")))


def decode(ffmpeg, video, time, output):
    raw = subprocess.check_output([str(ffmpeg), "-v", "error", "-nostdin", "-ss", str(time), "-i", str(video),
                                   "-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1"],
                                  timeout=20)
    output.write_bytes(raw)
    with Image.open(output) as image:
        if image.size != SIZE or image.mode != "RGB":
            raise ValueError(f"Unequal image geometry or mode: {output.name}")
        return np.array(image, dtype=np.int16)


def metrics(a, b):
    delta = a - b
    return {"mae": round(float(np.abs(delta).mean()), 6),
            "rmse": round(float(np.sqrt(np.square(delta, dtype=np.float64).mean())), 6),
            "mean_rgb_delta": [round(float(value), 4) for value in delta.mean(axis=(0, 1))]}


def contact_sheet(frames, out):
    labels = ("Target original", "Warm reference", "Jianying 0%", "Yingse 0%",
              "Jianying 50%", "Yingse 50%", "Jianying 100%", "Yingse 100%")
    keys = ("source", "reference", "jianying-0", "yingse-0", "jianying-50", "yingse-50",
            "jianying-100", "yingse-100")
    canvas = Image.new("RGB", (1008, 1264), "#151820")
    draw = ImageDraw.Draw(canvas)
    for idx, (label, key) in enumerate(zip(labels, keys, strict=True)):
        x, y = 16 + (idx % 2)*496, 16 + (idx // 2)*312
        draw.text((x, y+5), label, fill="#f5f7fa", font_size=18)
        frame = Image.fromarray(frames[key].astype(np.uint8)).resize((480, 270), Image.Resampling.LANCZOS)
        canvas.paste(frame, (x, y+32))
    canvas.save(out / "paired-comparison.png")


def run(course, source, out, reverse):
    assets = get_fixtures(source)
    out.mkdir()
    ffmpeg, receipts = render(course, out, assets, reversed(LEVELS) if reverse else LEVELS)
    with Image.open(assets["reference"]) as image:
        reference = np.asarray(image.convert("RGB"), dtype=np.int16)
    shutil.copyfile(assets["reference"], out / "reference.png")
    videos = {name: {time: decode(ffmpeg, path, time, out / f"{name}-{time:g}s.png") for time in TIMES}
              for name, path in assets.items() if name != "reference"}
    rows = {}
    for app in ("jianying", "yingse"):
        bypass = videos[f"{app}-0"][1.]
        for level in LEVELS:
            name = f"{app}-{level}"
            frames = videos[name]
            row = rows[name] = {
                "reference_at_1s": metrics(frames[1.], reference),
                "from_own_bypass_at_1s": metrics(frames[1.], bypass),
                "end_from_start": metrics(frames[7.5], frames[0.5]),
                "gray_ramp_rgb_at_1s": {
                    str(x): [round(float(v), 4) for v in frames[1.][330:360, x-4:x+5].mean(axis=(0, 1))]
                    for x in (96, 288, 480, 672, 864)
                },
            }
            if level == 0:
                row["from_original_at_1s"] = metrics(bypass, videos["source"][1.])
    budget = sum(rows[f"{app}-0"]["from_original_at_1s"]["mae"] for app in ("jianying", "yingse"))
    comparison = {}
    for level in (50, 100):
        difference = rows[f"jianying-{level}"]["reference_at_1s"]["mae"] - rows[f"yingse-{level}"]["reference_at_1s"]["mae"]
        comparison[str(level)] = {"jianying_minus_yingse_mae": round(difference, 6),
                                  "exceeds_combined_bypass_mae": abs(difference) > budget}
    contact_sheet({"reference": reference, **{key: value[1.] for key, value in videos.items()}}, out)
    receipts.update(inputs={key: digest(path) for key, path in assets.items()}, rows=rows,
                    source_hold_delta=metrics(videos["source"][7.5], videos["source"][0.5]),
                    combined_bypass_mae=round(budget, 6), comparison=comparison)
    (out / "evidence.json").write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(comparison))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("course", "source", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.course.resolve(), args.source.resolve(), args.output.resolve(), args.reverse)
