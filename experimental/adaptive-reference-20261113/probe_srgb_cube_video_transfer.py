"""Check a verified sRGB CUBE in the existing BT.709 SDR video export path."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import numpy as np

from probe_playraw_neighborhood_tone_replay import read_record
from probe_target_mirror_chroma import digest, json_to, panel
from reference_color_app import media
from reference_color_app.contracts import Mapping
from reference_color_app.jobs import JobManager
from reference_color_app.lut import apply_mapping
from reference_color_app.storage import Store
from render_rawtherapee_sky_pair import check


BEDROOM_SHA = "1be76d5d19b066e8ad7c565d88a98e11a8f8d456a707508a7aa35390def70e30"
STREET_SHA = "026fc4a382e7a3897753f8e1263f2602f352864d274a95ff3c79fc5fcf4425bd"
CUBE_RECEIPT_SHA = "fa0cd8938a74c4cac4c1cd869a46e2b20fef475de0578d73935236fd8734166b"
SIZE = (1080, 1920, 3)
CUT = 104
WINDOWS = ((0, 5), (38, 49), (100, 109), (136, 145), (174, 181))
POSITIONS = sorted({i for start, end in WINDOWS for i in range(start, end + 1)})

TO_SRGB = ("zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:"
           "matrix=gbr:primaries=709:transfer=iec61966-2-1:range=full,format=gbrp,format=rgb24")
TO_709 = ("format=gbrpf32le,zscale=matrixin=gbr:primariesin=709:transferin=iec61966-2-1:rangein=full:"
          "matrix=709:primaries=709:transfer=709:range=limited,format=yuv420p")
LUT_FILTER = "lut3d=file=grade.cube:interp=trilinear"
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
ENCODE = ["-c:v", "libx264", "-crf", "18", *TAGS, "-movflags", "+faststart"]
RAW_INPUT = ["-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "1920x1080", "-framerate", "30"]


def command(folder, label, args, capture=False):
    start = monotonic()
    with (folder / f"{label}.log").open("wb") as log:
        process = subprocess.run([str(media.ffmpeg_path()), "-hide_banner", "-nostdin", "-v", "error",
                                  *map(str, args)], cwd=folder, stderr=log,
                                 stdout=subprocess.PIPE if capture else subprocess.DEVNULL, timeout=240, check=False)
    if process.returncode:
        raise RuntimeError(f"FFmpeg {label} failed: {(folder / f'{label}.log').read_text(errors='replace')[-2000:]}")
    return process.stdout, monotonic() - start


def make_source(base, folder):
    inputs = base / "real-occlusion-intake-v1"
    bedroom = inputs / "bedroom.mp4"
    street = inputs / "xiph-pedestrian-258-329.y4m"
    check(bedroom, BEDROOM_SHA)
    check(street, STREET_SHA)
    dest = folder / "input-bt709.mp4"
    filters = ("[0:v]trim=start_frame=32:end_frame=136,setpts=PTS-STARTPTS,scale=1920:1080,setsar=1,"
               "format=gbrpf32le[a];[1:v]fps=30,setpts=PTS-STARTPTS,setsar=1,format=gbrpf32le[b];"
               f"[a][b]concat=n=2:v=1:a=0,{TO_709}[out]")
    command(folder, "prepare", ["-i", bedroom, "-i", street, "-filter_complex", filters, "-map", "[out]",
                                "-fps_mode", "cfr", "-r", "30", "-c:v", "libx264", "-crf", "0", *TAGS, dest])
    return dest


class KnownCubeStore(Store):
    """Bind one trusted test mapping to the actual stored source without using inference."""

    def __init__(self, root, source, mapping):
        super().__init__(root)
        self.target = self.add_media(source)
        self.mapping = mapping

    def get_mapping_record(self, mapping_id):
        if mapping_id != "known-cube":
            raise KeyError("Unexpected mapping")
        return {"target_id": self.target["id"], "diagnostics": self.mapping.diagnostics}

    def get_mapping(self, mapping_id):
        self.get_mapping_record(mapping_id)
        return self.mapping


def app_export(folder, source, mapping):
    start = monotonic()
    store = KnownCubeStore(folder / "stock-job", source, mapping)
    manager = JobManager(store)
    identifier = manager.start_export("known-cube", store.target["id"], 1.0, "mp4")
    while monotonic() - start < 240:
        result = manager.get_job(identifier)
        if result["status"] == "done":
            return manager.result_file(identifier), monotonic() - start
        if result["status"] == "error":
            raise RuntimeError(result["error"])
        sleep(.05)
    manager.cancel_job(identifier)
    raise RuntimeError("Stock export timed out")


def phases(folder, source):
    with TemporaryDirectory(prefix="phase-", dir=folder) as scratch:
        directory = Path(scratch)
        decoded = directory / "decoded.rgb"
        graded = directory / "graded.rgb"
        _, decode = command(folder, "phase-decode", ["-i", source, "-an", "-vf", TO_SRGB, "-f", "rawvideo", decoded])
        _, render = command(folder, "phase-render", [*RAW_INPUT, "-i", decoded, "-vf", LUT_FILTER,
                                                      "-pix_fmt", "rgb24", "-f", "rawvideo", graded])
        _, encode = command(folder, "phase-encode", [*RAW_INPUT, "-i", graded, "-vf", TO_709, *ENCODE, directory / "encoded.mp4"])
    return {"decode_and_input_transfer": decode, "lookup": render, "output_transfer_and_encode": encode}


def inspect(folder, label, path):
    metadata = media.probe_media(path)
    stream = metadata["video_stream"]
    supported = (metadata["width"], metadata["height"], metadata["pixel_format"], metadata["has_audio"]) == (1920, 1080, "yuv420p", False)
    if not supported or "tv" not in stream or "bt709" not in stream:
        raise ValueError(f"Unexpected BT.709 output metadata for {label}: {stream}")
    rows, _ = command(folder, label + "-timeline", ["-i", path, "-map", "0:v:0", "-fps_mode", "passthrough",
                                                     "-f", "framemd5", "-"], capture=True)
    decoded = rows.decode("ascii").splitlines()
    stamps = [tuple(int(value) for value in line.split(",")[1:4]) for line in decoded if not line.startswith("#")]
    if "#tb 0: 1/30" not in decoded or stamps != [(i, i, 1) for i in range(190)]:
        raise ValueError(f"Unexpected video timeline for {label}")
    return {"frames": len(stamps), "sequence_sha256": digest(path), "decoded_timeline_sha256": sha256(rows).hexdigest()}


def sample(folder, label, path):
    where = "+".join(f"between(n\\,{start}\\,{end})" for start, end in WINDOWS)
    data, _ = command(folder, label + "-sample", ["-i", path, "-an", "-vf", f"select={where},{TO_SRGB}",
                                                      "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture=True)
    return np.frombuffer(data, np.uint8).reshape(len(POSITIONS), *SIZE)


def score(original, expected, actual):
    residual = actual.astype(np.int16) - expected
    error = np.abs(residual)
    per_frame, temporal = [], []
    for i, frame_number in enumerate(POSITIONS):
        dark = np.max(original[i], axis=-1) <= 96
        per_frame.append({"frame": frame_number, "whole": float(error[i].mean()),
                          "dark": float(error[i][dark].mean()) if dark.any() else None})
        if i and POSITIONS[i-1] == frame_number-1 and frame_number != CUT:
            stable = np.abs(original[i].astype(np.int16) - original[i-1]).max(axis=-1) <= 2
            count = int(stable.sum())
            jump = float(np.abs(residual[i] - residual[i-1])[stable].mean()) if count >= 1000 else None
            temporal.append({"frame": frame_number, "stable_pixels": count, "residual_jump": jump})
    passed = all(row["whole"] <= 3 and (row["dark"] is None or row["dark"] <= 3) for row in per_frame) and all(
        row["residual_jump"] is None or row["residual_jump"] <= 1.5 for row in temporal)
    return {"frames": per_frame, "temporal": temporal, "passed": passed}


def run(base, folder, reverse):
    folder.mkdir()
    cube_folder = base / "darktable-author-wheel-cube-20261204-e"
    evidence = read_record(cube_folder / "evidence.json", CUBE_RECEIPT_SHA)
    cube = cube_folder / "Tim-complex-sRGB-80.cube"
    check(cube, evidence["cube_sha256"]["complex"])
    shutil.copyfile(cube, folder / "grade.cube")
    source = make_source(base, folder)
    start = monotonic()
    input_metadata = inspect(folder, "input", source)
    layer = np.loadtxt(cube, skiprows=4, dtype=np.float32).reshape(64, 64, 64, 3).transpose(2, 1, 0, 3)
    mapping = Mapping(np.stack((layer, layer)), {"fixed_srgb_cube_sha256": digest(cube)})
    setup = monotonic() - start
    clips, times = {}, {"verification_setup_with_probe_and_cube_read": setup}
    for label in ["stock", "sRGB-aware"][::(-1 if reverse else 1)]:
        if label == "stock":
            clips[label], times["stock_job_end_to_end"] = app_export(folder, source, mapping)
        else:
            clips[label] = folder / "srgb-aware.mp4"
            _, times["srgb_aware_ffmpeg_end_to_end"] = command(folder, "full-srgb-aware", [
                "-i", source, "-an", "-vf", f"{TO_SRGB},{LUT_FILTER},{TO_709}", "-fps_mode", "passthrough",
                *ENCODE, clips[label]])
    band = phases(folder, source)
    original = sample(folder, "input", source)
    expected = np.stack([apply_mapping(frame, mapping, 1.0) for frame in original])
    scores, rendered = {}, {}
    for label, path in sorted(clips.items()):
        info = inspect(folder, label, path)
        rendered[label] = sample(folder, label, path)
        scores[label] = {**info, **score(original, expected, rendered[label])}
    boards = {str(frame): {"input": original[POSITIONS.index(frame)], "expected": expected[POSITIONS.index(frame)],
                           **{label: clip[POSITIONS.index(frame)] for label, clip in rendered.items()}}
              for frame in (42, 103, 104, 141)}
    json_to(folder / "scores.json", {"input": input_metadata, "cube": digest(cube), "cut": CUT, "scores": scores,
                                   "compare_sha256": panel(folder / "compare.png", boards)})
    json_to(folder / "timings.json", {**times, **band})
    print({label: row["passed"] for label, row in scores.items()}, times, band, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.output.absolute(), args.reverse)
