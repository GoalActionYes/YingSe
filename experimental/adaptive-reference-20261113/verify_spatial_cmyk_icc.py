"""Verify tagged CMYK through the normal 13-series image and video API."""

from argparse import ArgumentParser
from base64 import b64decode
from io import BytesIO
import json
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError

import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from probe_gros_local_editor_channel import request, serving
from probe_reference_black_bars import load
from probe_target_mirror_chroma import digest
from probe_warmth_development_workbench import CHECKPOINT, research13
from verify_reference_alpha import decode_video, export as export_plain, upload


TAGGED_FIXTURE_SHA = "b82fca411daa4705afecb8d7326d03e3f81b1fe7605cb5e1f9872aa3352b56b2"
SETTINGS = {"basic": {"temperature": 24, "brightness": 12}}
STRENGTH = .8
LABELS = ("icc", "srgb", "untagged")


def prepared_images(archived, base, output):
    with Image.open(archived) as tagged:
        profile_bytes = tagged.info["icc_profile"]
    profile = ImageCms.ImageCmsProfile(BytesIO(profile_bytes))
    srgb = ImageCms.createProfile("sRGB")
    intent = ImageCms.Intent.RELATIVE_COLORIMETRIC
    second = Image.fromarray(load(base, "fuji-target"))
    second.thumbnail((384, 384), Image.Resampling.BILINEAR)
    converted = ImageCms.profileToProfile(second, srgb, profile, outputMode="CMYK", renderingIntent=intent)
    local = output / "portrait-icc.jpg"
    converted.save(local, "JPEG", quality=95, icc_profile=profile_bytes)

    scenes = {}
    for scene, path in (("archive", archived), ("portrait", local)):
        out_rgb = output / f"{scene}-srgb.png"
        out_untagged = output / f"{scene}-untagged.tif"
        with Image.open(path) as image:
            oriented = ImageOps.exif_transpose(image)
            expected = ImageCms.profileToProfile(oriented, profile, srgb, outputMode="RGB",
                                                 renderingIntent=intent)
            Image.frombytes("RGB", expected.size, expected.tobytes()).save(out_rgb)
            Image.frombytes("CMYK", oriented.size, oriented.tobytes()).save(out_untagged)
        scenes[scene] = dict(zip(LABELS, (path, out_rgb, out_untagged), strict=True))
    return scenes


def png_url(value):
    with Image.open(BytesIO(b64decode(value.split(",", 1)[1]))) as picture:
        return np.asarray(picture.convert("RGB"))


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def difference(left, right):
    return float(np.abs(np.subtract(left, right, dtype=np.int16)).mean())


def perform(server, target, reference, path):
    mapping = request(server, "/api/analyze", {"target_id": target, "reference_id": reference})["mapping_id"]
    payload = {"mapping_id": mapping, "strength": STRENGTH, "adjustments": SETTINGS}
    preview = request(server, "/api/preview", payload)
    job = request(server, "/api/export", dict(payload, media_id=target, kind="png"))
    deadline = monotonic() + 90
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("PNG export did not finish")
        sleep(.05)
        job = request(server, "/api/jobs/" + job["id"])
    if job["status"] != "done":
        raise RuntimeError(job)
    path.write_bytes(request(server, job["result_url"]))
    frame = pixels(path)
    np.testing.assert_array_equal(frame, png_url(preview["after"]))
    return frame


def attempt(function, errors, case):
    try:
        return function()
    except HTTPError as error:
        message = json.loads(error.read())
        errors[case] = {"http_status": error.code, "error_body": message}
        return None


def run(base, archived, video, output, images_only=False):
    if digest(archived) != TAGGED_FIXTURE_SHA:
        raise ValueError("Archived tagged fixture changed")
    torch.set_num_threads(2)
    output.mkdir()
    paths = prepared_images(archived, base, output)
    report = {"checkpoint": CHECKPOINT, "errors": {}, "images": {}, "video": {},
              "sources": {name: {role: digest(path) for role, path in images.items()}
                          for name, images in paths.items()}}
    errors = report["errors"]
    with serving(research13(output / "data")) as server:
        ids = {name: {role: upload(server, path) for role, path in source.items()}
               for name, source in paths.items()}
        for name, source in paths.items():
            report["images"][name] = {"frame_mae": {}, "photo_mae": {}}
            row = report["images"][name]
            original = pixels(source["srgb"])
            for role, media_id in ids[name].items():
                value = attempt(lambda: request(server, "/api/frame", {"media_id": media_id}),
                                errors, f"{name}/frame/{role}")
                if value is not None:
                    row["frame_mae"][role] = difference(original, png_url(value["image"]))

            other = "portrait" if name == "archive" else "archive"
            control = ids[other]["srgb"]
            for field in ("target", "reference"):
                frames = {}
                for role, media_id in ids[name].items():
                    target, reference = (media_id, control) if field == "target" else (control, media_id)
                    file = output / f"{name}-{field}-{role}.png"
                    frames[role] = attempt(lambda: perform(server, target, reference, file),
                                           errors, f"{name}/{field}/{role}")
                row["photo_mae"][field] = {role: difference(frame, frames["srgb"]) for role, frame in frames.items()
                                            if frame is not None}

            target, ref = ids[name]["icc"], ids[name]["srgb"]
            dst = output / f"{name}-same.png"
            identity = attempt(lambda: export_plain(server, target, ref, dst), errors, f"{name}/same")
            if identity is not None:
                row["same_capture_mae"] = difference(pixels(dst), original)

        if not images_only and not errors:
            video_id = upload(server, video)
            downloads = {}
            for role in ("icc", "srgb"):
                path = output / f"video-{role}.mp4"
                export_plain(server, video_id, ids["archive"][role], path)
                downloads[role] = path
            a_pixels, a_audio = decode_video(downloads["icc"])
            b_pixels, b_audio = decode_video(downloads["srgb"])
            report["video"] = {"frames": 90, "equal_pixels": bool(np.array_equal(a_pixels, b_pixels)),
                               "equal_audio": a_audio == b_audio, "sha256": {label: digest(path)
                                                                           for label, path in downloads.items()}}

    (output / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n",
                                        encoding="utf-8", newline="\n")
    if errors:
        raise SystemExit(f"CMYK API errors: {', '.join(sorted(errors))}")
    for photo in report["images"].values():
        assert photo["frame_mae"]["icc"] == 0 and photo["same_capture_mae"] == 0
        assert photo["frame_mae"]["untagged"] > 1
        for result in photo["photo_mae"].values():
            assert result["icc"] == 0 and result["untagged"] > .5
    if not images_only:
        assert report["video"]["equal_pixels"] and report["video"]["equal_audio"]


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "archived", "video", "output"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--images-only", action="store_true")
    run(**vars(parser.parse_args()))
