"""Verify the black-and-white candidate through the normal local workbench API."""

from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
from time import monotonic, sleep
from urllib.error import HTTPError

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import request, serving
from probe_portrait_manual_reach import export
from probe_portrait_monochrome_endpoint import CASES, LUMA, MANUAL, STRENGTHS, neutral
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_warmth_development_workbench import read_export
from reference_color_app.media import ffmpeg_path, probe_media
from spatial_render import finish_spatial
from spatial_workbench import make_spatial_workbench
from verify_portrait_monochrome_endpoint import JPEG_SHA


STUDY = "412b853ac1b6511a2a77ed1551ba751f056996936aa4f30272f8026ecf9ac4e0"
CLIP = "3687fd072b64bce70f3855c750efb0b219aaa9be5f59745a4927ad3f9a0847d9"
DECODED_FRAME_SHAPE = (90, 360, 640, 3)
MAX_FRAME_LUMA_MAE = 2.


def upload(server, path, expected_sha=None):
    data = path.read_bytes()
    if expected_sha is not None and sha256(data).hexdigest() != expected_sha:
        raise ValueError(f"Changed frozen input: {path.name}")
    return request(server, "/api/media", data, path.name)["id"]


def mapping(server, target, reference):
    return request(server, "/api/analyze", dict(target_id=target, reference_id=reference))["mapping_id"]


def preview_pixels(url):
    with Image.open(BytesIO(b64decode(url.split(",", 1)[1]))) as image:
        return np.array(image)


def verify_previews(server, mapping_id):
    results = {}
    for interactive in (False, True):
        payload = dict(mapping_id=mapping_id, strength=.8, adjustments=MANUAL, interactive=interactive)
        basis = request(server, "/api/preview", dict(payload, include_basis=True))
        native = request(server, "/api/preview", payload)
        before, full = preview_pixels(basis["before"]), preview_pixels(basis["basis"]["full"])
        actual = preview_pixels(basis["after"])
        if not neutral(full):
            raise ValueError("The interactive preview sent a colored full-strength basis")
        np.testing.assert_array_equal(actual, finish_spatial(before, full, .8, MANUAL))
        np.testing.assert_array_equal(actual, preview_pixels(native["after"]))
        results["interactive" if interactive else "regular"] = list(full.shape[:2][::-1])
    return results


def verify_photo(server, name, source, out, original, base):
    target_id = upload(server, source / "target.png", original["target"][name])
    target, _ = server.store.decode(server.store.get_media(target_id))
    if name == "gros":
        ref_id = upload(server, base / "portrait-published-edits-source/linus-second.jpg", JPEG_SHA)
    else:
        ref_id = upload(server, source / "gray.png", original["hashes"][name]["gray"])
    reference, _ = server.store.decode(server.store.get_media(ref_id))
    np.testing.assert_array_equal(reference, read_export(source / "gray.png",
                                                        original["hashes"][name]["gray"], reference.shape))
    selected = mapping(server, target_id, ref_id)
    if not server.store.get_mapping_record(selected)["diagnostics"]["reference_monochrome"]:
        raise ValueError("Exact black-and-white reference did not enter the candidate")
    known = original["results"][name]
    exports = {}
    for role, strength in STRENGTHS.items():
        actual, sha = export(server, target_id, selected, out / f"{role}.png", strength, target.shape)
        expected = read_export(source / f"{role}-candidate.png", known["candidate"][role], target.shape)
        np.testing.assert_array_equal(actual, expected)
        exports[role] = sha
    manual, exports["manual"] = export(server, target_id, selected, out / "manual.png", .8, target.shape, MANUAL)
    np.testing.assert_array_equal(manual, read_export(source / "manual-candidate.png",
                                                     known["manual_candidate"], target.shape))
    negative = known["negative"]["role"]
    negative_id = upload(server, source / f"{negative}.png", original["hashes"][name][negative])
    unchanged = mapping(server, target_id, negative_id)
    assert not server.store.get_mapping_record(unchanged)["diagnostics"]["reference_monochrome"]
    actual, exports[negative] = export(server, target_id, unchanged, out / f"{negative}.png", 1., target.shape)
    np.testing.assert_array_equal(actual, read_export(source / f"{negative}-13.png",
                                                      known["negative"]["output"], target.shape))
    equal = mapping(server, target_id, target_id)
    same, exports["same"] = export(server, target_id, equal, out / "same.png", .8, target.shape)
    np.testing.assert_array_equal(same, target)
    saved = request(server, "/api/projects", dict(mapping_id=selected, strength=.8,
                       output_settings=dict(kind="png", adjustments=MANUAL)))["project_id"]
    try:
        request(server, "/api/export", dict(mapping_id=selected, media_id=target_id, strength=1., kind="cube"))
    except HTTPError as error:
        if error.code != 400:
            raise
    else:
        raise ValueError("Spatial output must retain the ordinary CUBE restriction")
    return dict(target=original["target"][name], reference=JPEG_SHA if name == "gros" else original["hashes"][name]["gray"],
                exports=exports, preview=verify_previews(server, selected)), saved, ref_id


def verify_video(server, clip, reference, out):
    started = monotonic()
    target = upload(server, clip, CLIP)
    uploaded = monotonic()
    selected = mapping(server, target, reference)
    analyzed = monotonic()
    job = request(server, "/api/export", dict(mapping_id=selected, media_id=target, strength=1., kind="mp4"))
    deadline = monotonic() + 180
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("Video export did not finish")
        sleep(.1)
        job = request(server, "/api/jobs/" + job["id"])
    if job["status"] != "done":
        raise RuntimeError(job)
    exported = monotonic()
    out.write_bytes(request(server, job["result_url"]))
    downloaded = monotonic()
    metadata = probe_media(out)
    decoded = subprocess.run([str(ffmpeg_path()), "-v", "error", "-i", str(out), "-an",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], check=True,
                             capture_output=True, timeout=60)
    frames = np.frombuffer(decoded.stdout, dtype=np.uint8).reshape(-1, metadata["height"], metadata["width"], 3)
    if frames.shape != DECODED_FRAME_SHAPE or len(frames) != job["settings"]["frames"]:
        raise ValueError("Unexpected decoded video dimensions or frame count")
    if abs(metadata["duration_seconds"] - 3.) > .05 or job["settings"]["fps"] != 30:
        raise ValueError("Unexpected video duration or export frame rate")
    report = dict(source=CLIP, sha=digest(out), frames=len(frames), has_audio=metadata["has_audio"],
                  size=[metadata["width"], metadata["height"]], duration=metadata["duration_seconds"],
                  seconds=dict(upload=uploaded-started, initial_analysis=analyzed-uploaded,
                               queued_decode_infer_render_encode=exported-analyzed,
                               result_download=downloaded-exported, total=downloaded-started))
    return report, frames


def compare_videos(black_and_white, old):
    if not neutral(black_and_white) or neutral(old):
        raise ValueError("The decoded clip did not distinguish black-and-white and original color")
    if np.array_equal(black_and_white[0], black_and_white[-1]):
        raise ValueError("The decoded clip did not retain the motion fixture")
    errors = [float(np.abs(gray[..., 0] - color @ LUMA).mean())
              for gray, color in zip(black_and_white, old, strict=True)]
    if max(errors) > MAX_FRAME_LUMA_MAE:
        raise ValueError(f"An encoded frame lost the old brightness: {max(errors):.3f} RGB8")
    return dict(compared_frames=len(errors), max_frame_luma_mae=max(errors),
                mean_frame_luma_mae=float(np.mean(errors)))


def run(base, clip, out):
    source = base / "portrait-monochrome-endpoint-verified-a"
    original = checked_json(source / "results.json", STUDY)
    out.mkdir()
    engine_options = dict(enhanced=True, monochrome_reference=True)
    torch.set_num_threads(4)
    root = out / "session"
    with serving(make_spatial_workbench(root, **engine_options)) as server:
        health = request(server, "/api/health")
        assert health["variant"] == "multiref-temporal-v1-monochrome-reference"
        photos, projects = {}, []
        for name in CASES:
            folder = out / name
            folder.mkdir()
            photos[name], project, reference = verify_photo(server, name, source / name, folder, original, base)
            projects.append(project)
        video, gray_frames = verify_video(server, clip, reference, out / "video.mp4")
        engine = server.store.engine
    with serving(make_spatial_workbench(root, engine=engine, **engine_options)) as reopened:
        for project in projects:
            restored = request(reopened, "/api/projects/" + project)
            assert not restored["needs_analysis"] and restored["mapping_id"] is not None
            assert restored["output_settings"]["adjustments"]["basic"]["brightness"] == 12
    with serving(make_spatial_workbench(out / "baseline-session", engine=engine, enhanced=True)) as baseline:
        ref_id = upload(baseline, source / "linus/gray.png", original["hashes"]["linus"]["gray"])
        original_video, previous_frames = verify_video(baseline, clip, ref_id, out / "video-13.mp4")
    video["original_13"] = original_video
    video["comparison"] = compare_videos(gray_frames, previous_frames)
    json_to(out / "results.json", dict(study=STUDY, version=health["variant"],
                                      build=health["build"], checkpoint=engine.checkpoint_sha,
                                      photos=photos, video=video, projects_restored=len(projects)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "clip", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    run(args.base, args.clip, args.out)
