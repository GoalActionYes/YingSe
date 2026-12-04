"""Re-run normal still and motion exports for the reference padding candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from time import monotonic, sleep

import numpy as np
from PIL import Image

from probe_gros_local_editor_channel import actual_png, request, serving
from reference_color_app.media import ffmpeg_path, probe_media
from spatial_workbench import make_spatial_workbench


CASES = ("fuji-off", "fuji-on", "screen-off", "screen-on")
VIDEO_SHA = "2517228729b5b2296799034aa1a016f17fd823ccbb88e9a7a182ceaf4c5b1514"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked_file(path, expected):
    data = path.read_bytes()
    if sha(data) != expected:
        raise ValueError(f"Unexpected fixture: {path.name}")
    return data


def action(server, identifier):
    return request(server, "/api/reference-black-padding", {"reference_id": identifier})["media"]["id"]


def upload(server, path, data):
    return request(server, "/api/media", data, path.name)["id"]


def photo(server, base, out, case, history):
    target, _, _ = case.partition("-")
    fixtures = {"target": f"{target}-target.png", "original": f"{case}-original.png",
                "padded": f"{case}-padded.png"}
    ids = {}
    for role, name in fixtures.items():
        key = f"inputs/{name}"
        path = base / key
        ids[role] = upload(server, path, checked_file(path, history[key]))
    assert action(server, ids["original"]) == ids["original"]
    ids["cropped"] = action(server, ids["padded"])
    assert ids["cropped"] != ids["padded"]
    ids["restored"] = action(server, ids["cropped"])
    assert ids["restored"] == ids["padded"]
    pixels, fingerprints = {}, {}
    for role in ("original", "padded", "cropped", "restored"):
        pixels[role], fingerprints[role] = actual_png(
            server, ids["target"], ids[role], out / f"{case}-{role}.png")
        if role in ("original", "padded"):
            name = f"13/cases/{case}/{role}.png"
            assert fingerprints[role] == history[name], name
    np.testing.assert_array_equal(pixels["cropped"], pixels["original"])
    np.testing.assert_array_equal(pixels["restored"], pixels["padded"])
    padding_delta = np.abs(pixels["padded"].astype(np.int16) - pixels["original"]).mean()
    return ids, dict(hashes=fingerprints, fixed_strength=.8,
                     padded_minus_original_rgb8_mae=float(padding_delta), restored_equals_padded=True)


def export_video(server, target, reference, path):
    mapping = request(server, "/api/analyze", {"target_id": target, "reference_id": reference})["mapping_id"]
    args = dict(mapping_id=mapping, media_id=target, strength=.8, kind="mp4")
    job = request(server, "/api/export", args)
    deadline = monotonic() + 120
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError(f"Video export did not finish: {path.name}")
        sleep(.1)
        job = request(server, "/api/jobs/" + job["id"])
    if job["status"] != "done":
        raise RuntimeError(job["error"])
    result = request(server, job["result_url"])
    path.write_bytes(result)
    decoded = subprocess.check_output([
        str(ffmpeg_path()), "-v", "error", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0",
        "-f", "framemd5", "-",
    ], timeout=45)
    frames = sum(line.lstrip().startswith(b"0,") for line in decoded.splitlines())
    meta = probe_media(path)
    assert frames == 90 and meta["has_audio"] and abs(meta["duration_seconds"] - 3) < .1
    return dict(mp4_sha256=sha(result), decoded_video_audio_sha256=sha(decoded), frames=frames,
                duration_seconds=meta["duration_seconds"], has_audio=meta["has_audio"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Main research outputs directory")
    parser.add_argument("out", type=Path, help="A new local output directory")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    parent = Path(__file__).resolve().parents[2] / "docs/research/2026-12-04-reference-black-bars-evidence.json"
    history = json.loads(parent.read_text(encoding="utf-8"))
    source = args.source.resolve()
    server = make_spatial_workbench(out / "state", enhanced=True)
    assert server.store.engine.checkpoint_sha == history["models"]["13"]
    summary = {"checkpoint_sha256": server.store.engine.checkpoint_sha, "build": server.build_tag,
               "photos": {}, "video": {}}
    with serving(server):
        case_inputs = {}
        for case in CASES[::-1] if args.reverse else CASES:
            ids, summary["photos"][case] = photo(
                server, source / "reference-black-bars-a", out, case, history["verification"]["hashes"])
            case_inputs[case] = ids
            print(f"{case}: cropped output matches the unpadded control; restore matches padded", flush=True)
        video = source / "spatial-workbench/certified-browser-fixtures-v1/input-audio.mp4"
        target = upload(server, video, checked_file(video, VIDEO_SHA))
        refs = case_inputs["fuji-on"]
        roles = ("original", "padded", "cropped")
        for role in roles[::-1] if args.reverse else roles:
            summary["video"][role] = export_video(server, target, refs[role], out / f"video-{role}.mp4")
            print(f"{role}: exported and decoded 90 frames with audio", flush=True)
        records = summary["video"]
        assert records["cropped"]["decoded_video_audio_sha256"] == records["original"]["decoded_video_audio_sha256"]
        assert records["padded"]["decoded_video_audio_sha256"] != records["original"]["decoded_video_audio_sha256"]
    (out / "results.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
