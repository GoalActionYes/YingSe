"""Verify the linear RGB cICP path through the normal course workbench."""
from argparse import ArgumentParser
import json
from pathlib import Path
from subprocess import check_output
import sys

import numpy as np
from PIL import Image, PngImagePlugin

from probe_course_linear_png import CASES, digest, equivalents, verify_video
from probe_jianying_course_paired import serving
from probe_course_png_cicp import export as save_output, open_rgb, upload


TAG = bytes((1, 8, 0, 1))


def fixtures(source, out):
    files = equivalents(source, out)
    tagged = out / "tagged.png"
    with Image.open(files["linear"]) as image:
        tags = PngImagePlugin.PngInfo()
        tags.add(b"cICP", TAG)
        image.save(tagged, pnginfo=tags)
    files["tagged"] = tagged
    return files


def errors(left, right):
    distance = np.abs(left.astype(np.int16) - right)
    return dict(mean=float(distance.mean()), max=int(distance.max()))


def run(base, checkout, out, reverse, baseline):
    sys.path[:0] = [str(checkout / "experimental/adaptive-reference-20261113"), str(checkout)]
    from reference_color_app.media import ffmpeg_path
    from spatial_workbench import make_spatial_workbench
    assert Path(sys.modules["spatial_workbench"].__file__).resolve().is_relative_to(checkout.resolve())
    from verify_irregular_alpha import export

    out.mkdir()
    variants = {key: fixtures(base / source, out / key) for key, (_, source) in CASES.items()}
    roles = ("linear", "srgb", "tagged")
    ordered = roles[::-1] if reverse else roles
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True,
                                    consistent_video_colors=True)
    native, deliveries = {}, {}
    with serving(server):
        for name in sorted(CASES, reverse=reverse):
            target = upload(server, base / CASES[name][0])
            dest = out / name
            for role in ordered:
                reference = upload(server, variants[name][role])
                photo = dest / f"{role}-graded.png"
                preview, _ = export(server, target, reference, photo)
                (dest / f"{role}-preview.png").write_bytes(preview)
                save_output(server, reference, reference, dest / f"{role}-passthrough.png", identity=True)
            values = {}
            for view in ("graded", "preview", "passthrough"):
                canonical = open_rgb(dest / f"srgb-{view}.png")
                np.testing.assert_array_equal(open_rgb(dest / f"linear-{view}.png"), canonical)
                values[view] = errors(open_rgb(dest / f"tagged-{view}.png"), canonical)
            if baseline:
                assert values["graded"]["mean"] > 2 and values["passthrough"]["mean"] > 2
            else:
                assert all(row["max"] == 0 for row in values.values())
            native[name] = values
        if not baseline:
            video = base / "reference-alpha-video-with-tone.mp4"
            if digest(video.read_bytes()) != "8205a0d43b39dccc22dc5d1d91c155b7a2cd255dc525a29cbd277bed3884c818":
                raise ValueError("Changed 90-frame audio/video fixture")
            clip = upload(server, video)
            assets = base / "irregular-alpha-course-candidate-20261207-b"
            cube_refs = fixtures(assets / "cube-reference-clear-black.png", out / "transparent-fixed")
            cube_target = upload(server, assets / "cube-source.png")
            for role in ordered:
                movie = out / f"{role}.mp4"
                export(server, clip, upload(server, variants["portrait"][role]), movie)
                cube = out / f"{role}.cube"
                _, analysis = export(server, cube_target, upload(server, cube_refs[role]), cube)
                assert analysis["certified_aligned"]["accepted"]
                deliveries[role] = verify_video(movie, ffmpeg_path) | {
                    "cube_sha256": digest(cube.read_bytes()), "mp4_sha256": digest(movie.read_bytes()),
                }
            assert deliveries["tagged"] == deliveries["linear"] == deliveries["srgb"]
    result = {"revision": check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip(),
              "decoder_sha256": digest((checkout / "experimental/adaptive-reference-20261113/spatial_store.py").read_bytes()),
              "files_sha256": {str(path.relative_to(out)).replace("\\", "/"): digest(path.read_bytes())
                               for path in sorted(out.glob("*/*")) if path.is_file()},
              "still_errors_rgb8": native, "video_and_cube": deliveries}
    (out / "evidence.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                       encoding="utf-8", newline="\n")
    print(json.dumps(native, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "checkout", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    run(**vars(parser.parse_args()))
