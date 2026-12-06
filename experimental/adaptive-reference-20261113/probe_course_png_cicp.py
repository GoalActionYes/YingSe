"""Replay identical wide-gamut PNG values with different color declarations."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from subprocess import check_output
import sys
from time import monotonic, sleep

import numpy as np
from PIL import Image, ImageCms, PngImagePlugin

from probe_jianying_course_paired import request, serving


PROTOCOL = Path(__file__).with_name("course-png-cicp-protocol.md")
PROFILE_SHA = "cb51de38e482ee974c0c76b9689e16aad04bad16e226fed2f30c842d15ff3a3d"
CASES = {
    "portrait": ("jianying-native-cross-scene-20261207/target-original.png",
                 "jianying-native-cross-scene-20261207/reference-light-and-warm-look.png"),
    "jersey": ("local-edit-toggle-v1/872-1268/target.png",
               "local-edit-toggle-v1/872-1268/local-reference.png"),
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def open_rgb(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def create_fixtures(path, out, profile):
    srgb = ImageCms.createProfile("sRGB")
    display_p3 = ImageCms.ImageCmsProfile(BytesIO(profile))
    with Image.open(path) as image:
        alpha = image.getchannel("A") if "A" in image.getbands() else None
        embedded = image.info.get("icc_profile")
        source = ImageCms.ImageCmsProfile(BytesIO(embedded)) if embedded else srgb
        converted = ImageCms.profileToProfile(image.convert("RGB"), source, display_p3, outputMode="RGB",
                                             renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    data = Image.fromarray(np.asarray(converted))
    if alpha is not None:
        data.putalpha(alpha)
    p3 = PngImagePlugin.PngInfo()
    p3.add(b"cICP", bytes((12, 13, 0, 1)))
    regular = PngImagePlugin.PngInfo()
    regular.add(b"cICP", bytes((1, 13, 0, 1)))
    # Normalize the generated profile's creation date for stable fixture hashes.
    srgb_bytes = bytearray(ImageCms.ImageCmsProfile(srgb).tobytes())
    srgb_bytes[24:36] = bytes.fromhex("07e800010001000000000000")
    srgb_bytes = bytes(srgb_bytes)
    variants = {"p3-icc": {"icc_profile": profile}, "p3-cicp": {"pnginfo": p3}, "untagged": {},
                "srgb-cicp": {"pnginfo": regular}, "p3-overrides-icc": {"pnginfo": p3, "icc_profile": srgb_bytes}}
    for role, options in variants.items():
        data.save(out / f"{role}.png", **options)
        np.testing.assert_array_equal(open_rgb(out / f"{role}.png"), np.asarray(data.convert("RGB")))
    return variants


def upload(server, path):
    return request(server, "/api/media", path.read_bytes(), path.name)["id"]


def export(server, target, reference, out, *, identity=False):
    analysis = request(server, "/api/analyze", {"target_id": target, "reference_id": reference})
    kind = out.suffix[1:]
    job = request(server, "/api/export", {"mapping_id": analysis["mapping_id"], "media_id": target,
                                          "strength": 0. if identity else .8, "kind": kind})
    deadline = monotonic() + 60
    while job["status"] in ("queued", "running") and monotonic() < deadline:
        sleep(.1)
        job = request(server, f"/api/jobs/{job['id']}")
    if job["status"] != "done":
        raise RuntimeError(f"{kind} export failed: {job['status']} {job.get('error')}")
    out.write_bytes(request(server, job["result_url"]))
    return open_rgb(out) if kind == "png" else None


def check_delivery(server, base, out, profile, reverse):
    from reference_color_app.media import ffmpeg_path

    source = base / "reference-alpha-video-with-tone.mp4"
    if digest(source) != "8205a0d43b39dccc22dc5d1d91c155b7a2cd255dc525a29cbd277bed3884c818":
        raise ValueError("Unexpected video reference fixture")
    video_target = upload(server, source)
    folder = out / "delivery"
    folder.mkdir()
    alpha_case = base / "irregular-alpha-course-candidate-20261207-b"
    fixed_folder = folder / "fixed"
    fixed_folder.mkdir()
    create_fixtures(alpha_case / "cube-reference-clear-black.png", fixed_folder, profile)
    fixed_target = upload(server, alpha_case / "cube-source.png")
    delivery = {}
    for role in (("p3-cicp", "p3-icc") if reverse else ("p3-icc", "p3-cicp")):
        ref = upload(server, out / "portrait" / f"{role}.png")
        movie = folder / f"{role}.mp4"
        export(server, video_target, ref, movie)
        ffmpeg = [str(ffmpeg_path()), "-v", "error", "-nostdin", "-i", str(movie)]
        frames = check_output([*ffmpeg, "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], timeout=40)
        audio = check_output([*ffmpeg, "-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"], timeout=40)
        if len(frames) != 90 * 360 * 640 * 3 or not audio:
            raise ValueError("Unexpected video format or missing audio")
        cube = folder / f"{role}.cube"
        export(server, fixed_target, upload(server, fixed_folder / f"{role}.png"), cube)
        delivery[role] = {"mp4_sha256": digest(movie), "cube_sha256": digest(cube), "frames": 90,
                          "rgb_sha256": sha256(frames).hexdigest(), "audio_sha256": sha256(audio).hexdigest(),
                          "audio_bytes": len(audio)}
    if delivery["p3-cicp"] != delivery["p3-icc"]:
        raise ValueError("Equivalent Display P3 tags produced different video or fixed CUBE")
    return delivery


def main(base, checkout, out, reverse, extra_exports):
    revision = check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    sys.path.insert(0, str(checkout / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(checkout))
    from spatial_workbench import make_spatial_workbench

    profile_path = base / "icc-reference-assets-v1/DisplayP3-v4.icc"
    if digest(profile_path) != PROFILE_SHA:
        raise ValueError("Unexpected test profile")
    profile = profile_path.read_bytes()
    out.mkdir()
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    results = {}
    with serving(server):
        for name in (reversed(CASES) if reverse else CASES):
            dest = out / name
            dest.mkdir()
            target, reference = (base / item for item in CASES[name])
            target_id = upload(server, target)
            variants = create_fixtures(reference, dest, profile)
            outputs, files = {}, {}
            for role in (reversed(variants) if reverse else variants):
                fixture = dest / f"{role}.png"
                ref_id = upload(server, fixture)
                rendered = dest / f"{role}-graded.png"
                outputs[role] = export(server, target_id, ref_id, rendered)
                files[role] = {"fixture": digest(fixture), "graded": digest(rendered)}
            checks = {}
            for role in ("p3-icc", "p3-cicp"):
                fixture = dest / f"{role}.png"
                mid = upload(server, fixture)
                artifact = dest / f"{role}-as-target.png"
                export(server, mid, mid, artifact, identity=True)
                checks[role] = digest(artifact)
            anchor = outputs["p3-icc"].astype(np.int16)
            results[name] = {"target_sha256": digest(target), "original_reference_sha256": digest(reference),
                             "identity_outputs": checks, "files": files,
                             "mae_to_p3_icc": {role: float(np.abs(anchor - values).mean())
                                               for role, values in outputs.items()}}
        delivery = check_delivery(server, base, out, profile, reverse) if extra_exports else None
    report = {"commit": revision, "profile_sha256": PROFILE_SHA, "protocol_sha256": digest(PROTOCOL),
              "case_details": results, "delivery": delivery}
    (out / "evidence.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    for name, row in results.items():
        print(name, row["mae_to_p3_icc"], "same target:", row["identity_outputs"]["p3-cicp"] == row["identity_outputs"]["p3-icc"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "checkout", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--extra-exports", action="store_true")
    main(**vars(parser.parse_args()))
