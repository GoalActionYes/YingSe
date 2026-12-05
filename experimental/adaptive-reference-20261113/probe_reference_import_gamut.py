"""Compare normal and hue-direction-preserving reference ingestion on frozen development cases."""

import argparse
from collections import defaultdict
import ctypes as c
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageCms, ImageOps
import torch

from spatial_render import SpatialEngine
from spatial_store import SpatialStore


COHORT = "124d8c670536719fc6f243b2d273849b70a89a164d8f84dbedc924b1d258862d"
MANIFEST = "b1bcb21c86a16aefe81aa3cd489836265b67b90c677247e42e67c5d5080fa04c"
CHECKPOINT = "d8d8e6727a44100e6fedb11b605a17e33afc675de7448d4ebcf6d24d492ad4c9"
LIBRARY = "2656ed2561fc57f277288046dd3924d4035afacf7ae915b97499314b00ddea06"
STRENGTH = 0.8
LUMA = np.array([.2126, .7152, .0722])


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def checked(file, identity):
    if digest(file) != identity:
        raise ValueError(f"Unexpected content: {file}")
    return file


def array(file):
    with Image.open(file) as image:
        return np.array(image.convert("RGB"))


class FloatXYZ:
    def __init__(self, path):
        self.dll = c.CDLL(str(checked(path, LIBRARY).resolve()))
        ptr, uint = c.c_void_p, c.c_uint32
        api = {
            "cmsOpenProfileFromMem": ([ptr, uint], ptr),
            "cmsCreateXYZProfile": ([], ptr),
            "cmsCloseProfile": ([ptr], c.c_int),
            "cmsCreateTransform": ([ptr, uint, ptr, uint, uint, uint], ptr),
            "cmsDeleteTransform": ([ptr], None),
            "cmsDoTransform": ([ptr, ptr, ptr, uint], None),
        }
        for name, (arguments, result) in api.items():
            method = getattr(self.dll, name)
            method.argtypes, method.restype = arguments, result
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        self.primaries = self.read(np.eye(3, dtype=np.uint8) * 255, srgb).astype(float)
        self.inverse = np.linalg.inv(self.primaries)
        gray = self.read(np.array([[0, 0, 0], [128, 128, 128], [255, 255, 255]], dtype=np.uint8), srgb)
        np.testing.assert_allclose(gray @ self.inverse,
                                   np.broadcast_to(np.array([0, .21586, 1])[:, None], (3, 3)), atol=.0002)

    def read(self, rgb, icc):
        rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
        xyz = np.empty(rgb.shape, dtype=np.float32)
        source = self.dll.cmsOpenProfileFromMem(icc, len(icc))
        target = self.dll.cmsCreateXYZProfile()
        transform = None
        try:
            if not source or not target:
                raise ValueError("Cannot open source or connection-space profile")
            rgb8 = (4 << 16) | (3 << 3) | 1
            xyz_float = (1 << 22) | (9 << 16) | (3 << 3) | 4
            transform = self.dll.cmsCreateTransform(source, rgb8, target, xyz_float, 1, 0x100)
            if not transform:
                raise ValueError("Cannot create the float transform")
            self.dll.cmsDoTransform(transform, rgb.ctypes.data, xyz.ctypes.data, rgb.size // 3)
        finally:
            if transform:
                self.dll.cmsDeleteTransform(transform)
            if target:
                self.dll.cmsCloseProfile(target)
            if source:
                self.dll.cmsCloseProfile(source)
        if not np.isfinite(xyz).all():
            raise ValueError("Non-finite connection-space color")
        return xyz


def rgb8(linear):
    linear = np.clip(linear, 0, 1)
    encoded = np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055)
    return np.rint(encoded * 255).astype(np.uint8)


def compress(path, baseline, color):
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        icc = image.info['icc_profile']
        source = np.array(image.convert("RGB"))
    linear = color.read(source, icc) @ color.inverse
    clip_error = np.abs(rgb8(linear).astype(np.int16) - baseline)
    clip_p99 = float(np.quantile(clip_error, .99))
    if clip_p99 > 2:
        raise ValueError(f"{path.name}: ICC cross-check error {clip_p99}")
    outer = np.any((linear < -.002) | (linear > 1.002), axis=-1)
    if not outer.any():
        return baseline, dict(area=0., clip_p99=clip_p99, reference_mae=0.)
    pixels = linear[outer]
    y = (pixels @ color.primaries[:, 1]) / color.primaries[:, 1].sum()
    gray = np.clip(y[:, None], 0, 1)
    offset = pixels - gray
    limits = np.full_like(pixels, np.inf)
    np.divide(1 - gray, offset, out=limits, where=offset > 0)
    np.divide(-gray, offset, out=limits, where=offset < 0)
    mapped = gray + offset * np.minimum(1, limits.min(axis=1, keepdims=True))
    np.testing.assert_allclose(mapped @ color.primaries[:, 1], pixels @ color.primaries[:, 1],
                               atol=.002)
    output = baseline.copy()
    output[outer] = rgb8(mapped)
    return output, dict(area=float(outer.mean()), clip_p99=clip_p99,
                        reference_mae=float(np.abs(output.astype(np.int16) - baseline).mean()))


def neutral(rgb):
    luma = rgb @ LUMA
    return (np.ptp(rgb, axis=-1) <= 12) & (luma >= 64) & (luma <= 240)


def errors(output, expected, region):
    difference = np.abs(output.astype(float) - expected)
    return dict(full=float(difference.mean()),
                neutral=float(difference[region].mean()) if region.sum() >= 256 else None)


def setup(cohort):
    manifest = json.loads(checked(cohort / "srgb-v1/manifest.json", MANIFEST).read_text(encoding="utf-8"))
    inputs = {row["original_path"]: row for row in manifest["files"]}
    entries = json.loads(checked(cohort / "cohort.json", COHORT).read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for row in entries["groups"]["validation"]:
        groups[row["group_id"]].append(row)
    def is_wide(row):
        profile = inputs[row["reference"]]["preparation"]["source_profile"] or ""
        return "ProPhoto RGB" in profile
    wide_groups = [key for key in sorted(groups) if any(map(is_wide, groups[key]))]
    controls = [key for key in sorted(groups) if key not in wide_groups][:3]
    assert sum(is_wide(row) for key in wide_groups for row in groups[key]) == 10
    assert all(len(groups[key]) == 2 for key in [*wide_groups, *controls])
    return inputs, groups, [*wide_groups, *controls], is_wide


def render(store, target, target_record, reference_path):
    reference = store.add_media(reference_path)
    mapping = store.analyze(target_record["id"], reference["id"])
    return store.render(mapping["id"], target, STRENGTH)


def measure(cohort, folder, store, color, inputs, rows, is_wide):
    folder.mkdir()
    def ready(role):
        entry = inputs[role]
        return checked(cohort / entry["prepared_path"], entry["sha256"])
    target_record = store.add_media(ready(rows[0]["content"]))
    target, _ = store.decode(target_record)
    out, measurements = {}, {}
    for row in rows:
        index = str(row["style_index"])
        entry = inputs[row["reference"]]
        original = checked(cohort / "inputs" / row["reference"], entry["original_sha256"])
        base_ref, _ = store.decode(store.add_media(original))
        np.testing.assert_array_equal(base_ref, array(ready(row["reference"])))
        image = render(store, target, target_record, original)
        result = image
        source = dict(area=0., clip_p99=0., reference_mae=0.)
        if is_wide(row):
            revised, source = compress(original, base_ref, color)
            if not np.array_equal(base_ref, revised):
                candidate_input = folder / f"{index}-candidate-reference.png"
                Image.fromarray(revised).save(candidate_input)
                result = render(store, target, target_record, candidate_input)
        else:
            # The bypass is the same original file via the normal rendering path.
            np.testing.assert_array_equal(render(store, target, target_record, original), image)
        outputs = {}
        for arm, frame in (("base", image), ("candidate", result)):
            path = folder / f"{index}-{arm}.png"
            Image.fromarray(frame).save(path)
            outputs[arm] = digest(path)
        out[index] = (image, result, ready(row["gt"]))
        measurements[index] = dict(source=source, wide=is_wide(row), sha256=outputs)
    changes = []
    for index in sorted(out):
        image, result, answer = out[index]
        gt = array(answer)
        region = neutral(target) & neutral(gt)
        expected = target * (1 - STRENGTH) + gt * STRENGTH
        measurements[index].update(
            neutral_pixels=int(region.sum()), base=errors(image, expected, region),
            candidate=errors(result, expected, region),
            output_change=float(np.abs(result.astype(np.int16) - image).mean()),
        )
        changes.append((image.astype(float), result.astype(float), expected))
    observed = [float(np.abs((changes[1][i] - changes[0][i]) -
                             (changes[1][2] - changes[0][2])).mean()) for i in (0, 1)]
    gains, regressions = [], []
    for item in measurements.values():
        base, candidate = item["base"], item["candidate"]
        worse = any(candidate[k] - base[k] > .5 for k in base if base[k] is not None)
        regressions.append(worse)
        gains.append(item["source"]["area"] >= .01 and base["neutral"] is not None and
                     base["neutral"] - candidate["neutral"] >= .5 and not worse)
    return dict(rows=measurements, pair_errors=dict(zip(("base", "candidate"), observed)),
                improvement=any(gains) and observed[1] - observed[0] <= .5,
                regression=any(regressions) or observed[1] - observed[0] > .5)


def main(args):
    start = monotonic()
    inputs, groups, ids, is_wide = setup(args.cohort)
    args.output.mkdir()
    torch.set_num_threads(4)
    store = SpatialStore(args.output / "workbench", SpatialEngine("multiref-v1"))
    if store.engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Unexpected 13 checkpoint")
    color = FloatXYZ(args.lcms)
    cases = {}
    for group in (list(reversed(ids)) if args.reverse else ids):
        rows = sorted(groups[group], key=lambda row: row["style_index"], reverse=args.reverse)
        cases[group] = measure(args.cohort, args.output / group, store, color, inputs, rows, is_wide)
        if monotonic() - start > 360:
            raise TimeoutError("Exceeded pre-registered budget")
    good = sum(group["improvement"] for group in cases.values())
    bad = sum(group["regression"] for group in cases.values())
    summary = dict(strength=STRENGTH, cohort_sha256=COHORT, checkpoint_sha256=CHECKPOINT,
                   lcms_sha256=LIBRARY, cases=cases, improved_groups=good,
                   regressed_groups=bad, advances=good >= 2 and bad == 0)
    (args.output / "results.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                               encoding="utf-8")
    print(f"{len(cases)} groups, {good} improved, {bad} regressed, {monotonic() - start:.2f} seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lcms", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    main(parser.parse_args())
