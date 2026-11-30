"""Independently check replay artifacts, fixed luma, and pilot cheek counts."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


WEIGHTS = np.array([2126, 7152, 722], dtype=np.int32)
BOUNDS = Path(__file__).with_name("gros-local-editor-cross-regions.json")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def files(folder):
    return {path.relative_to(folder).as_posix(): digest(path) for path in folder.rglob("*") if path.is_file()}


def read(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected file hash: {path}")
    with Image.open(path) as im:
        assert im.format == "PNG" and im.mode == "RGB" and im.n_frames == 1
        return np.asarray(im, dtype=np.int32)


def decode_pair(out, baseline, folder, subject, role, row):
    item = Path(subject) / f"{role}.png"
    old = read(baseline / "13/cases" / item, row["baseline"])
    new = read(out / folder / item, row["sha256"])
    assert new.shape == old.shape
    delta = new - old
    luma_diff = np.abs(delta @ WEIGHTS).max() / 10000
    assert luma_diff <= .5
    np.testing.assert_allclose(luma_diff, row["max_luma_error"], atol=1e-5, rtol=0)
    np.testing.assert_allclose(np.abs(delta).mean(), row["rgb_delta_mae"], atol=1e-12, rtol=0)
    return old, new, float(luma_diff)


def measure_pilot(records, bounds, case):
    target = case.split("/")[1].split("-from-")[0]
    rectangles = bounds["screen"] | {name: loc for name, loc in bounds[target].items() if name.startswith("cheek_")}
    readings = {name: {} for name in rectangles}
    for idx, label in enumerate(("baseline", "flat_chroma")):
        delta = records["warm-off"][idx] - records["cold-off"][idx]
        h, w = delta.shape[:2]
        residual = np.abs(delta[..., (0, 2)] - (delta @ WEIGHTS)[..., None] / 10000)
        for name, (x0, y0, x1, y1) in rectangles.items():
            start_x, stop_x = ((x * w + 383) // 384 for x in (x0, x1))
            start_y, stop_y = ((y * h + 255) // 256 for y in (y0, y1))
            readings[name][label] = float(residual[start_y:stop_y, start_x:stop_x].mean())
    return readings


def verify_author(samples, bounds, case, recorded):
    h, w = samples["wall"][0].shape[:2]
    for zone, evidence in recorded.items():
        if case == "linus":
            x0, y0, x1, y1 = (round(f * d) for f, d in zip((.52, .48, .58, .54), (w, h, w, h)))
        else:
            a, b, c, d = bounds["3"][zone]
            x0, y0, x1, y1 = ((i * n + k - 1) // k for i, n, k in ((a, w, 384), (b, h, 256),
                                                                   (c, w, 384), (d, h, 256)))
        window = tuple(frame[y0:y1, x0:x1] for frame in samples["window"])
        wall = tuple(frame[y0:y1, x0:x1] for frame in samples["wall"])
        common = np.all([(crop >= 16) & (crop <= 239) for crop in (*window, *wall)], axis=(0, 3))
        np.testing.assert_allclose(common.mean(), evidence["common_coverage"], atol=1e-12, rtol=0)
        for arm, before, after in zip(("baseline", "flat_chroma"), window, wall):
            if not common.any():
                assert evidence[arm] is None
                continue
            before, after = before[common], after[common]
            difference = after - before
            x = np.stack((before, after)).astype(float) / 255
            linear = np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
            normalized = linear / linear.sum(axis=-1, keepdims=True)
            color_shift = normalized[1] - normalized[0]
            np.testing.assert_allclose(np.median(difference[:, 0] - difference[:, 2]), evidence[arm]["rb"])
            np.testing.assert_allclose(np.median(color_shift[:, 0] - color_shift[:, 2]), evidence[arm]["linear_rb"],
                                       atol=1e-7, rtol=0)


def run(base, first, second, path):
    fingerprints = files(first)
    assert fingerprints == files(second)
    data = json.loads((first / "results.json").read_bytes())
    for name, item in (("script", "probe_xy_grid_chroma.py"), ("protocol", "xy-grid-chroma-protocol.md")):
        assert data[name] == digest(Path(__file__).with_name(item))
    sizes = {"groups": len(data["images"]), "workbench": sum(len(x) for x in data["images"].values()),
             "authored": sum(len(x) for x in data["authored_images"].values()), "identity": len(data["identities"])}
    assert sizes == dict(groups=20, workbench=80, authored=4, identity=8)
    datasets = (("workbench", "warmth-development-workbench-b", "images"),
                ("authored", "portrait-white-balance-choice-a", "authored_images"))
    max_luma = 0.
    confirmed_pilots = {}
    bounds = json.loads(BOUNDS.read_bytes())
    for folder, history, category in datasets:
        for name, roles in data[category].items():
            samples = {}
            for role, row in roles.items():
                old, new, error = decode_pair(first, base / history, folder, name, role, row)
                max_luma = max(max_luma, error)
                if folder == "authored" or (name in data["pilot"] and role in ("cold-off", "warm-off")):
                    samples[role] = (old, new)
            if folder == "authored":
                verify_author(samples, bounds, name, data["warmth"][name])
            elif samples:
                measured = measure_pilot(samples, bounds, name)
                for region, versions in measured.items():
                    for arm, value in versions.items():
                        np.testing.assert_allclose(value, data["pilot"][name][arm][region]["switch_chroma"],
                                                   rtol=0, atol=1e-5)
                confirmed_pilots[name] = measured
    history = base / "warmth-development-workbench-b/13"
    for target_hash, output in data["identities"].items():
        name = f"identity-{target_hash}.png"
        identity = read(first / name, output)
        np.testing.assert_array_equal(identity, read(history / name, digest(history / name)))

    group_summary = {key: {k: v for k, v in row.items() if k != "regions"} for key, row in data["groups"].items()}
    report = dict(scope="Consumed development only", result_sha256=fingerprints["results.json"],
                  protocol=data["protocol"], probe=data["script"], verifier=digest(Path(__file__)),
                  identical_files=len(fingerprints), counts=sizes, max_luma=max_luma,
                  maximum_compressed_fraction=max(row["compressed"] for _, _, category in datasets
                                                  for roles in data[category].values() for row in roles.values()),
                  groups=group_summary, pilot=data["pilot"], warmth=data["warmth"], gates=data["gates"])
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(sizes, files=len(fingerprints), max_luma=max_luma,
                          confirmed_pilots=len(confirmed_pilots), authored_cheeks=3, gates=data["gates"])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "report"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.base, args.first, args.second, args.report)
