"""Verify a course CUBE in darktable's native LUT 3D module."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image


FRAMES = ("000", "025", "074")
CUBE_SHA = "f560f7e621e61d91a138b1b3261eaa7ccee884227ba9dbd3b1dda51e8a0c93c3"
CLI_SHA = "3898eada14544a1ba7c146f60f2e7b9815079983399665e8f1b1fde5c4f0fec5"
LUT3D_ROW = re.compile(r"process\s+CPU \[export\]\s+lut3d\b")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def settings(enabled):
    # darktable 5.6.2 lut3d v3, sRGB, tetrahedral, no compressed LUT or masks.
    params = b"yingse.cube".ljust(512 + 12 + 2048 * 6 + 128, b"\0").hex()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:darktable="http://darktable.sf.net/"
     darktable:xmp_version="5" darktable:history_end="1" darktable:iop_order_version="2">
   <darktable:history><rdf:Seq><rdf:li darktable:num="0" darktable:operation="lut3d"
      darktable:modversion="3" darktable:enabled="{int(enabled)}" darktable:params="{params}"
      darktable:blendop_version="14" darktable:blendop_params="{'00' * 420}"
      darktable:multi_priority="0" darktable:multi_name="" /></rdf:Seq></darktable:history>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""


def render(cli, folder, source, state, order, out):
    label = f"{order}-{source.stem}-{state}"
    dest = folder / f"{label}.png"
    paths = [cli, source, folder / f"{state}.xmp", dest]
    flags = [
        "--icc-type", "srgb", "--apply-custom-presets", "false", "--core",
        "--configdir", (folder / "config").as_posix(), "--cachedir", (folder / "cache").as_posix(),
        "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe", "-d", "dev",
        "--conf", f"plugins/darkroom/lut3d/def_path={folder.as_posix()}",
        "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/png/bpp=8",
    ]
    run = subprocess.run([*(p.as_posix() for p in paths), *flags], cwd=cli.parent,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    log = run.stdout.decode("utf-8", errors="replace")
    (out / f"{label}.log").write_text(log, encoding="utf-8")
    module_ran = bool(LUT3D_ROW.search(log))
    loaded_cube = "[lut3d] allocating 786432 bytes for cube LUT - level 64" in log
    if (run.returncode != 0 or not dest.is_file()
            or module_ran != (state == "on") or (module_ran and not loaded_cube)):
        raise RuntimeError(f"Unexpected darktable export or LUT state in {label}.log")
    return Path(shutil.copyfile(dest, out / dest.name))


def pixels(path):
    with Image.open(path) as image:
        if image.mode != "RGB":
            raise ValueError(f"Expected an 8-bit RGB PNG: {path}")
        return np.array(image, dtype=np.int16)


def differences(first, second):
    if first.shape != second.shape:
        raise ValueError("The rendered dimensions differ")
    delta = np.abs(first - second)
    return {"mean": round(float(delta.mean()), 6),
            "p99": int(np.percentile(delta, 99)), "max": int(delta.max())}


def run(fixtures, cli, out):
    cube = fixtures / "browser-video.cube"
    if digest(cube) != CUBE_SHA or digest(cli) != CLI_SHA:
        raise ValueError("Use the verified course CUBE and Windows darktable 5.6.2 binary")
    out.mkdir()
    rows = {}
    with TemporaryDirectory(prefix="yingse-darktable-cube-") as temp_name:
        scratch = Path(temp_name)
        if not all(str(p).isascii() for p in (cli, scratch)):
            raise ValueError("Use an ASCII path for darktable and the system temporary directory")
        for directory in ("config", "cache"):
            (scratch / directory).mkdir()
        shutil.copyfile(cube, scratch / "yingse.cube")
        for state in ("off", "on"):
            (scratch / f"{state}.xmp").write_text(settings(state == "on"), encoding="ascii")
        for order in ("a", "b"):
            frames = FRAMES if order == "a" else reversed(FRAMES)
            states = ("off", "on") if order == "a" else ("on", "off")
            for frame in frames:
                source = scratch / f"{frame}.png"
                shutil.copyfile(fixtures / f"frame-{frame}-original.png", source)
                for state in states:
                    render(cli, scratch, source, state, order, out)
    for frame in FRAMES:
        original = fixtures / f"frame-{frame}-original.png"
        expected = fixtures / f"frame-{frame}-expected.png"
        offline = fixtures / f"frame-{frame}-srgb-tetrahedral.png"
        off, on = (out / f"a-{frame}-{state}.png" for state in ("off", "on"))
        off_result, on_result = pixels(off), pixels(on)
        bypass = differences(off_result, pixels(original))
        loaded = differences(on_result, pixels(expected))
        effect = differences(on_result, off_result)
        repeated = all(np.array_equal(pixels(path), pixels(out / path.name.replace("a-", "b-", 1)))
                       for path in (off, on))
        metrics_ok = all(m["mean"] <= 0.5 and m["p99"] <= 1 and m["max"] <= 4 for m in (bypass, loaded))
        rows[frame] = {
            "bypass": bypass, "applied": loaded, "applied_against_ffmpeg": differences(on_result, pixels(offline)),
            "effect_against_bypass": effect, "output_pixels_repeated": repeated,
            "input_sha256": digest(original), "expected_sha256": digest(expected),
            "bypass_rgb8_sha256": sha256(off_result.astype(np.uint8).tobytes()).hexdigest(),
            "applied_rgb8_sha256": sha256(on_result.astype(np.uint8).tobytes()).hexdigest(),
            "pass": metrics_ok and effect["max"] > 0 and repeated,
        }
    receipt = {"course_commit": "1f21f3480ccc16ced4034b46f9dae7e1f23ff76d",
               "darktable_cli_sha256": CLI_SHA, "cube_sha256": CUBE_SHA,
               "frames": rows, "pass": all(row["pass"] for row in rows.values())}
    (out / "evidence.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if not receipt["pass"]:
        raise SystemExit("The native handoff did not meet its fixed thresholds")
    print("Native darktable handoff passed at all three sample times.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("fixtures", "darktable_cli", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.fixtures.resolve(), args.darktable_cli.resolve(), args.output.resolve())
