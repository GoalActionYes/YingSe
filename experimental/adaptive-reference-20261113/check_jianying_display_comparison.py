"""Recheck the stored product comparison on Chromium's sRGB canvas."""

from argparse import ArgumentParser
from base64 import b64decode
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run

import numpy as np
from PIL import Image

from probe_jianying_course_paired import digest, get_fixtures, metrics, serving
from probe_jianying_portrait_strength import REGIONS, SIZE, cheek_warmth, measure_responses, sample
from reference_color_app.media import ffmpeg_path


CAPTURE = r"""
const pw = require(process.argv[1]);
const [edge, origin, names] = process.argv.slice(2);
(async () => {
    const browser = await pw.chromium.launch({executablePath: edge, headless:true, args:['--disable-gpu']});
    try {
        const page = await browser.newPage();
        await page.goto(origin);
        const frames = {};
        for (const name of JSON.parse(names)) {
            frames[name] = await page.evaluate(async (file) => {
                let media, width, height;
                if (file.endsWith('.png')) {
                    media = new Image();
                    media.src = file;
                    await media.decode();
                    width = media.naturalWidth;
                    height = media.naturalHeight;
                } else {
                    media = document.createElement('video');
                    const next = (event) => new Promise((resolve, reject) => {
                        media.addEventListener(event, resolve, { once: true });
                        media.addEventListener('error', () => reject(new Error(file)), { once: true });
                    });
                    media.muted = true;
                    media.preload = 'auto';
                    const loaded = next('loadeddata');
                    media.src = file;
                    await loaded;
                    const sought = next('seeked');
                    media.currentTime = 1;
                    await sought;
                    width = media.videoWidth;
                    height = media.videoHeight;
                }
                const canvas = document.createElement('canvas');
                canvas.width = width;
                canvas.height = height;
                canvas.getContext('2d', {colorSpace:'srgb'}).drawImage(media, 0, 0);
                return canvas.toDataURL('image/png').split(',')[1];
            }, name);
        }
        console.log(JSON.stringify({chromium: browser.version(), frames}));
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def load(path):
    return json.loads(path.read_bytes())


def picture(data):
    with Image.open(BytesIO(data)) as frame:
        return np.asarray(frame.convert("RGB"), dtype=np.int16)


def readings(responses):
    return {
        "cooling": -sum(responses["cyan_vs_bypass"][name]["red_minus_blue"]
                        for name in ("left_cheek", "right_cheek")) / 2,
        "warming": cheek_warmth(responses),
    }


def verified(path, checksum):
    if digest(path) != checksum:
        raise ValueError(f"Unexpected prior input: {path}")
    return path


def main(archive, native, work, edge, playwright, out):
    manifest = load(archive / "verification.json")
    portrait_1 = load(archive / "portrait/results.json")
    portrait_2 = load(work / "jianying-gros-second-target-20261207/comparison-final/comparison.json")
    second_regions = load(Path(__file__).resolve().parents[2] / "docs/research/2026-12-07-jianying-gros-second-target-inputs.json")
    prior = get_fixtures(native)
    videos = {"chart-jianying.mp4": prior["jianying-100"]}
    groups = {
        "chart": ("yingse-100.mp4",),
        "portrait": ("cyan-0.mp4", "cyan-100.mp4", "warm-100.mp4"),
        "portrait-2": ("cyan-0.mp4", "cyan-80.mp4", "warm-80.mp4", "cyan-100.mp4", "warm-100.mp4"),
    }
    for group, names in groups.items():
        for name in names:
            prior_name = archive / group / name
            videos[f"{group}-{name}"] = verified(prior_name, manifest["media"][group]["sha256"][name])
    out.mkdir()
    browser_files = out / "browser-input"
    browser_files.mkdir()
    (browser_files / "index.html").write_text("<!doctype html><title>Local export comparison</title>", encoding="utf-8")
    copyfile(prior["reference"], browser_files / "chart-reference.png")
    checked = {}
    ffmpeg = ffmpeg_path()
    for label, path in videos.items():
        copyfile(path, browser_files / label)
        if label == "chart-jianying.mp4":
            continue
        tagged = browser_files / label.replace(".mp4", "-tagged.mp4")
        run([ffmpeg, "-v", "error", "-nostdin", "-n", "-i", path, "-map", "0:v:0", "-c", "copy",
             "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=13:matrix_coefficients=1",
             "-color_trc", "iec61966-2-1", "-color_primaries", "bt709", "-colorspace", "bt709",
             "-movflags", "+faststart+write_colr", tagged], check=True, timeout=20)
        def framecrc(video):
            return check_output([ffmpeg, "-v", "error", "-nostdin", "-i", video, "-map", "0:v:0",
                                 "-pix_fmt", "yuv420p", "-f", "framecrc", "pipe:1"], timeout=15)
        original, copied = framecrc(path), framecrc(tagged)
        if original != copied:
            raise ValueError(f"Tag-only test changed coded video content or timing: {label}")
        checked[label] = len([row for row in original.splitlines() if not row.startswith(b"#")])

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=browser_files))
    with serving(server):
        files = sorted(p.name for p in browser_files.iterdir() if p.suffix in (".png", ".mp4"))
        record = json.loads(check_output(["node", "-e", CAPTURE, str(playwright), str(edge),
                                          f"http://127.0.0.1:{server.server_port}/", json.dumps(files)], timeout=65))
    frames = {name: b64decode(data, validate=True) for name, data in record["frames"].items()}
    for name, data in frames.items():
        (out / f"{name}.png").write_bytes(data)
    ref = picture(frames["chart-reference.png"])
    chart = {label: metrics(picture(frames[name]), ref)["mae"] for label, name in {
        "jianying": "chart-jianying.mp4", "yingse": "chart-yingse-100.mp4",
        "yingse_tagged": "chart-yingse-100-tagged.mp4",
    }.items()}
    portraits = {
        "portrait": {"native": readings(portrait_1["native_responses"])},
        "portrait-2": {"native": {"cooling": portrait_2["responses"]["native"]["cheek_cooling"],
                                  "warming": portrait_2["responses"]["native"]["cheek_warmth"]}},
    }
    for group, levels, regions in (("portrait", (100,), REGIONS),
                                    ("portrait-2", (80, 100), second_regions["measurement_regions"])):
        for level in levels:
            for tag in ("", "-tagged"):
                keys = ("cyan-0", f"cyan-{level}", f"warm-{level}")
                colors = [sample(frames[f"{group}-{name}{tag}.mp4"], SIZE, regions=regions) for name in keys]
                portraits[group][f"{level}{tag}"] = readings(measure_responses(*colors))
    data = {"chromium": record["chromium"], "course_baseline_revision": manifest["revision"],
            "frames_verified_without_video_changes": checked, "chart": chart, "portraits": portraits,
            "source_sha256": {name: digest(path) for name, path in videos.items()}}
    (out / "evidence.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"chart": chart, "portraits": portraits}, sort_keys=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("archive", "native", "work", "edge", "playwright", "out"):
        parser.add_argument(name, type=Path)
    main(**vars(parser.parse_args()))
