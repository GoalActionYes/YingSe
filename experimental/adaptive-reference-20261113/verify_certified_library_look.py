"""Independently validate archived codec settings, actual outputs, and score arithmetic."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, JpegImagePlugin, __version__ as PILLOW, features
from scipy.ndimage import map_coordinates

from probe_certified_library_look import PREVIOUS, checked_receipts, identify, inputs, reference_codec
from probe_openstill_look_intake import read_tables
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to
from verify_reference_original_library import read_rgb, summary


def codec_archive(warm):
    count = 0
    for source in ("mit", "gros"):
        for role in ("base-off", "base-on", "captured-off", "captured-on"):
            folder = warm / "inputs" / source
            path = folder / "jpeg" / f"{role}.jpeg"
            with Image.open(folder / "png" / f"{role}.png") as png, Image.open(path) as reference:
                assert JpegImagePlugin.get_sampling(reference) == 2
                rebuilt = BytesIO()
                png.save(rebuilt, format="JPEG", quality=85, subsampling=2)
                assert rebuilt.getvalue() == path.read_bytes()
                count += 1
    return count


def fixed_table_sample(rgb, table):
    index = np.s_[::7, ::7, :]
    values = rgb[index].astype(np.int16)
    coordinates = (values[..., ::-1].astype(np.float64) * (table.shape[0] - 1) / 255).transpose(2, 0, 1)
    graded = np.stack([np.rint(map_coordinates(table[..., channel], coordinates, order=1) * 255)
                       for channel in range(3)], axis=-1).clip(0, 255).astype(np.int16)
    first = (values + 4 * graded + 2) // 5
    return index, (values + 4 * first + 2) // 5


def verify(base, a, b, output):
    names = sorted(path.relative_to(a) for path in a.rglob("*") if path.is_file())
    assert names == sorted(path.relative_to(b) for path in b.rglob("*") if path.is_file())
    for name in names:
        if digest(a / name) != digest(b / name):
            raise ValueError(f"Non-reproducible file: {name}")
    result = json.loads((a / "results.json").read_bytes())
    receipt = json.loads((a / "render-receipt.json").read_bytes())
    assert result["decisions"] == receipt["decisions"]
    assert result["controls"] == receipt["controls"]
    old = base / "reference-original-library-a"
    previous = checked_json(old / "results.json", PREVIOUS)
    sources = checked_receipts(base)
    tables, records, _ = read_tables(base / "openstill-look-intake-source")
    frozen_tables = [[name, records[name]["planes_sha256"]] for name in sorted(records)]
    without_warm = {name: table for name, table in tables.items()
                    if not np.array_equal(table, tables["golden-hour"])}
    removed = sorted(set(tables) - set(without_warm))
    ablation = {}
    counts = {"measures": 0, "unchanged_replays": 0, "identity_rows": 0, "checked_lut_pixels": 0}
    for label, role, target, reference, _, _, source_path in inputs(sources):
        chosen = result["decisions"][label][role]
        frame = read_rgb(a / label / f"{role}.png", chosen["candidate_sha256"])
        prior = read_rgb(old / label / f"{role}.png", previous["render"][label][role]["sha256"])
        desired = read_rgb(old / label / f"desired-{role}.png",
                           previous["scores"][label]["scenes"][role]["expected_sha256"])
        assert chosen["prior_unchanged"] == bool(np.array_equal(frame, prior))
        assert chosen["target_unchanged"] == bool(np.array_equal(frame, target))
        route = chosen["decision"]["route"]
        if route == "identity":
            np.testing.assert_array_equal(frame, target)
            counts["identity_rows"] += 1
        elif route == "verified_table":
            name = chosen["decision"]["table"]
            index, expected = fixed_table_sample(target, tables[name])
            np.testing.assert_array_equal(frame[index], expected)
            counts["checked_lut_pixels"] += expected.shape[0] * expected.shape[1]
            assert name == "golden-hour" and role == "base-on"
            np.testing.assert_array_equal(frame, desired)
            family = label.split("-")[0]
            warm_root, inputs_manifest = sources[2:4]
            source = checked_rgb(warm_root / "inputs" / family / "png/base-off.png",
                                 inputs_manifest[family]["png"]["base-off"]["input"])
            codec, options = reference_codec(source_path)
            other, decision = identify(source, reference, codec, options, without_warm)
            ablation[label] = {"replacement": other, "decision": decision}
        else:
            np.testing.assert_array_equal(frame, prior)
            counts["unchanged_replays"] += 1
        areas = result["scores"][label][role]["metrics"]["candidate"]
        for name, measure in areas.items():
            if not measure["available"]:
                continue
            with Image.open(old / label / f"area-{name}.png") as area:
                mask = np.asarray(area.convert("L")) > 0
            err, response = summary(frame, target, desired, mask)
            np.testing.assert_allclose(err, measure["mae"], atol=1e-12, rtol=0)
            if response is None:
                assert measure["projection"] is None
            else:
                np.testing.assert_allclose(response, measure["projection"], atol=1e-12, rtol=0)
            counts["measures"] += 1
    evidence = {"reproduced_artifacts": len(names), "archived_q85_exact_reencodes": codec_archive(sources[2]),
                "results_sha256": digest(a / "results.json"), **counts,
                "presets": len(tables), "bank_hash": sha256(json.dumps(frozen_tables).encode()).hexdigest(),
                "removed_table_aliases": removed, "ablation": ablation,
                "codec": {"pillow": PILLOW, "jpeg": features.version("jpg"),
                          "libjpeg_turbo": features.version_feature("libjpeg_turbo")}}
    json_to(output, evidence)
    print(json.dumps(evidence))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "a", "b", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    verify(args.base, args.a, args.b, args.output)
