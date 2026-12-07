"""Export the verified paired S24 look as a local sRGB CUBE and read it with FFmpeg."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_cl3an_real_light_global_fit import encode, linearize
from probe_course_cube_output_quantization import FULL_RANGE, digest, error, pixels, replay, to_rgb
from reference_color_app.media import ffmpeg_path


PARENT_SHA = "eac4bd5aeacf262a73fcd0c1cee6f532288080d823e0a205d91942b0e885ac40"
CASES = ("portrait", "s24")
STRENGTH = .8
CUBE = "yingse-s24-paired-wb-80-srgb.cube"


def run(parent, out):
    receipt = parent / "evidence.json"
    if digest(receipt) != PARENT_SHA:
        raise ValueError("Use the verified S24 comparison report.")
    records = json.loads(receipt.read_bytes())
    matrix, second = [
        np.asarray(records["cases"][f"{name}-img_0007"]["fitted_matrix"]) for name in CASES
    ]
    np.testing.assert_array_equal(matrix, second)
    axis = np.linspace(0., 1., 64)
    rgb = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    values = (1 - STRENGTH) * rgb + STRENGTH * encode(linearize(rgb) @ matrix)
    header = 'TITLE "YingSe paired S24 WB 80 percent sRGB"\nLUT_3D_SIZE 64\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1'
    out.mkdir()
    with (out / CUBE).open("w", encoding="ascii", newline="\n") as stream:
        np.savetxt(stream, values.transpose(2, 1, 0, 3).reshape(-1, 3), fmt="%.9f", header=header, comments="")
    rows = {}
    ffmpeg = ffmpeg_path().resolve()
    for name in CASES:
        inlet = parent / f"identical-{name}.png"
        encoded = parent / f"paired-{name}-img_0007.png"
        for path in (inlet, encoded):
            if digest(path) != records["artifacts"][path.name]:
                raise ValueError(f"Changed handoff image {path.name}.")
        source, expected = pixels(inlet), pixels(encoded)
        height, width = source.shape[:2]
        output = replay(ffmpeg, out, source, (width, height), CUBE, "rgb24", "gbrp",
                        f",{FULL_RANGE},format=gbrp",
                        before=f"format=gbrp,{FULL_RANGE},format=gbrpf32le,")
        actual = to_rgb(output.reshape(3, height, width))
        Image.fromarray(actual).save(out / f"ffmpeg-{name}.png")
        rows[name] = error(actual, expected)
    evidence = {"source_sha256": PARENT_SHA, "cube_sha256": digest(out / CUBE), "space": "sRGB",
                "strength": STRENGTH, "comparison": rows,
                "files": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    (out / "results.json").write_text(json.dumps(evidence, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rows))
    if not all(row["passed"] for row in rows.values()):
        raise ValueError("External CUBE replay exceeded the existing interchange threshold.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
