"""Build local editing fixtures from the course candidate's actual LUT downloads."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo
import PyOpenColorIO as ocio

from aligned_spatial import PreparedAligned
from probe_nle_grade_handoff import FPS, FRAME, command, cube_error, decode_video
from reference_color_app import media
from reference_color_app.aligned_reference import fit_aligned, make_mapping
from spatial_render import finish_spatial


ANCHOR = 25
SAMPLES = [0, ANCHOR, 74]
CANDIDATE = "1f21f3480ccc16ced4034b46f9dae7e1f23ff76d"
INPUTS = {
    "input-audio.mp4": "2517228729b5b2296799034aa1a016f17fd823ccbb88e9a7a182ceaf4c5b1514",
    "video-reference.png": "301165fb1c095789db1e902ccf22dbab1dd260a5adf7e86b81212b877203bab1",
    "browser-video.cube": "f560f7e621e61d91a138b1b3261eaa7ccee884227ba9dbd3b1dda51e8a0c93c3",
    "browser-video-gamma24.cube": "6de3e9923da49a5f9e04c85ef58ebd233243524984d32f8eb9062ea585776721",
    "browser-editing.mov": "bcaa65fd69e19af0db9528a18f395f9cab2454bbc2ba414105f5164742459225",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def to_gamma24(srgb):
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
    return linear ** (1 / 2.4)


def to_srgb(gamma24):
    linear = np.clip(gamma24, 0, 1) ** 2.4
    return np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055)


def rgb8(values):
    return np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8)


def read_cube(folder, source, name, interpolation):
    planar = np.ascontiguousarray(source[..., [1, 2, 0]].transpose(0, 3, 1, 2), dtype="<f4")
    output = command(folder, [
        "-f", "rawvideo", "-pixel_format", "gbrpf32le", "-video_size", f"{FRAME[1]}x{FRAME[0]}",
        "-framerate", FPS, "-i", "pipe:0", "-vf", f"lut3d=file={name}:interp={interpolation}",
        "-pix_fmt", "gbrpf32le", "-threads", "1", "-f", "rawvideo", "pipe:1",
    ], payload=planar.tobytes())
    return np.frombuffer(output, dtype="<f4").reshape(planar.shape)[:, [2, 0, 1]].transpose(0, 2, 3, 1)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("browser_run", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    artifacts = {}
    for name, expected_sha in INPUTS.items():
        directory = args.fixtures if name in ("input-audio.mp4", "video-reference.png") else args.browser_run
        source = directory / name
        if digest(source) != expected_sha:
            raise ValueError(f"Unexpected fixture contents: {name}")
        artifacts[name] = folder / name
        copyfile(source, artifacts[name])
    receipt = json.loads((args.browser_run / "browser-results.json").read_text(encoding="utf8"))
    settings = receipt["cube_video_gamma24"]["settings"]
    if settings != receipt["cube_from_video_frame"]["settings"]:
        raise ValueError("The two LUT encodings used different grading settings")
    source = artifacts["input-audio.mp4"]
    frames = decode_video(folder, source)
    if frames.shape != (75, *FRAME):
        raise ValueError("Unexpected number or size of frames")
    anchor, _ = media.decode_frame(source, ANCHOR / FPS)
    with Image.open(args.browser_run / "cube-input-video-gamma24.png") as recorded:
        if not np.array_equal(anchor, frames[ANCHOR]) or not np.array_equal(anchor, np.array(recorded)):
            raise ValueError("The reference timestamp does not match the browser input")
    fit = fit_aligned(anchor, media.decode_image(artifacts["video-reference.png"]))
    if not fit["accepted"]:
        raise ValueError("The browser fixture no longer passes same-frame alignment")
    grade = PreparedAligned(None, None, fit, make_mapping(fit))
    expected = np.stack([
        finish_spatial(frame, grade.apply(frame), settings["strength"], settings["adjustments"]) for frame in frames
    ])
    standard = frames.astype(np.float32) / 255
    gamma24 = to_gamma24(standard)
    cases = [
        ("srgb-trilinear", "browser-video.cube", "trilinear", False),
        ("srgb-tetrahedral", "browser-video.cube", "tetrahedral", False),
        ("gamma24-trilinear", "browser-video-gamma24.cube", "trilinear", True),
        ("gamma24-tetrahedral", "browser-video-gamma24.cube", "tetrahedral", True),
        ("gamma24-wrong-srgb", "browser-video-gamma24.cube", "tetrahedral", False),
    ]
    scores = {}
    proof = {}
    for label, name, blend, use_gamma24 in reversed(cases) if args.reverse else cases:
        decoded = read_cube(folder, gamma24 if use_gamma24 else standard, name, blend)
        applied = rgb8(to_srgb(decoded) if use_gamma24 else decoded)
        scores[label] = cube_error(expected, applied)
        diff = np.abs(applied.astype(np.int16) - expected).mean(axis=(1, 2, 3))
        scores[label].update(worst_mean_frame=int(np.argmax(diff)), sequence_sha256=sha256(applied.tobytes()).hexdigest())
        proof[label] = applied[SAMPLES]
    transform = ocio.FileTransform(
        src=str(artifacts["browser-video-gamma24.cube"]), interpolation=ocio.INTERP_TETRAHEDRAL,
    )
    processor = ocio.Config.CreateRaw().getProcessor(transform).getDefaultCPUProcessor()
    samples = np.ascontiguousarray(gamma24[SAMPLES])
    processor.applyRGB(samples)
    ocio_max = int(np.abs(rgb8(to_srgb(samples)).astype(np.int16) - proof["gamma24-tetrahedral"]).max())
    srgb_metadata = PngInfo()
    srgb_metadata.add(b"sRGB", bytes([0]))
    for index, frame in enumerate(SAMPLES):
        for label, images in (("original", frames[SAMPLES]), ("expected", expected[SAMPLES]), *proof.items()):
            Image.fromarray(images[index]).save(folder / f"frame-{frame:03d}-{label}.png", pnginfo=srgb_metadata)
    result = {
        "candidate": CANDIDATE,
        "inputs": INPUTS,
        "shape": list(frames.shape),
        "fps": FPS,
        "sample_frames": SAMPLES,
        "settings": {name: settings[name] for name in ("strength", "adjustments")},
        "direct_rgb8_sha256": sha256(expected.tobytes()).hexdigest(),
        "results": scores,
        "ocio": {"version": ocio.GetVersion(), "samples_max_delta_rgb8": ocio_max},
        "native_editor_import": "not_run",
    }
    (folder / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf8")
    print(json.dumps(scores, sort_keys=True))
    if ocio_max > 1 or not all(value["pass"] == (label != "gamma24-wrong-srgb") for label, value in scores.items()):
        raise SystemExit("At least one correct path failed, or the wrong-domain control passed.")


if __name__ == "__main__":
    main()
