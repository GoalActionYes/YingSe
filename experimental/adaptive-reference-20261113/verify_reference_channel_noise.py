"""Verify the noise-readout trial and isolate JPEG chroma subsampling at fixed quality."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_reference_channel_noise import detail_statistic, linear
from probe_reference_log_edge_style import GROUPS, screen
from probe_target_mirror_chroma import checked_rgb, digest, json_to


PROTOCOL = Path(__file__).with_name("reference-channel-noise-jpeg-protocol.md")


def png_inventory(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if p.suffix in (".png", ".json")}


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image)


def scalar_descriptor(rgb):
    color = rgb.astype(float) / 255.
    linear_rgb = np.where(color <= .04045, color / 12.92, ((color + .055) / 1.055) ** 2.4)
    ratios = []
    flat_count = 0
    for y in range(0, rgb.shape[0] - 15, 16):
        for x in range(0, rgb.shape[1] - 15, 16):
            block = linear_rgb[y:y+16, x:x+16]
            average = block.sum(axis=(0, 1)) / 256.
            if np.any((average < .025) | (average > .90)):
                continue
            coarse = block.reshape(4, 4, 4, 4, 3).sum(axis=(1, 3)) / 16.
            span = coarse.max(axis=(0, 1)) - coarse.min(axis=(0, 1))
            if np.any(span > .04):
                continue
            flat_count += 1
            difference = np.diff(np.diff(block, axis=1), axis=0)[::2, ::2] * .5
            energy = (difference * difference).sum(axis=(0, 1)) / 64.
            if min(energy[0], energy[2]) > 1e-8:
                ratios.append(energy / average)
    values = np.median(ratios, axis=0) if len(ratios) >= 32 else None
    return flat_count, len(ratios), values


def image_mae(a, b):
    return float(np.abs(a.astype(float) - b).mean())


def verify(base, archive, first, second, results):
    inventory = png_inventory(first)
    if inventory != png_inventory(second):
        raise ValueError("Replicate deliverables diverged")
    decisions = json.loads((first/"predictions.json").read_bytes())
    hashed = json.loads((first/"renders.json").read_bytes())
    worlds = cohorts(base)
    reference_checks = output_checks = scores_checked = 0
    for case, rows in results["descriptors"].items():
        family, extension = case.split("/")
        _, _, original, masks, _ = worlds[family]
        expected = pixels(archive / "comparisons" / case / "expected.png")
        handled = {}
        for role, row in rows.items():
            reference = checked_rgb(archive / "inputs" / case / f"{role}.{extension}", row["sha256"])
            counts, supported, channels = scalar_descriptor(reference)
            if counts != row["flat_valid_means"] or supported != row["valid_detail_tiles"]:
                raise ValueError(f"Different support count in {case}/{role}")
            if channels is None:
                assert row["features"] is None
            else:
                np.testing.assert_allclose(channels, row["channel_power_per_linear_mean"], rtol=1e-12, atol=0)
                assert np.isclose(np.log(channels[0]/channels[2]), row["features"][0], atol=1e-12)
            reference_checks += 1
            rendered = checked_rgb(first / case / f"{role}.png", hashed[case][role])
            handed = decisions[case][role]["state"]
            prediction = expected if handed == "on" else original if handed == "off" else pixels(
                archive / "13" / "cases" / case / f"{role}.png")
            np.testing.assert_array_equal(rendered, prediction)
            handled[role] = rendered
            output_checks += 1
        same = checked_rgb(first / case / "identity.png", hashed[case]["identity"])
        np.testing.assert_array_equal(same, original)
        output_checks += 1
        rows = results["cases"][case]["metrics"]["noise"]["regions"]
        for zone, mask in masks.items():
            for light in ("base", "captured"):
                off = handled[f"{light}-off"][mask]
                on = handled[f"{light}-on"][mask]
                start, target = original[mask], expected[mask]
                row = rows[zone]["lights"][light]
                assert np.isclose(image_mae(off, start), row["off_matches_original_mae"])
                assert np.isclose(image_mae(on, target), row["on_matches_authored_mae"])
                change, goal = on.astype(float)-off, target.astype(float)-start
                assert np.isclose(image_mae(change, goal), row["response_mae"])
                if row["projection"] is not None:
                    coefficient = float(np.linalg.lstsq(goal.ravel()[:, None], change.ravel(), rcond=None)[0][0])
                    assert np.isclose(coefficient, row["projection"], atol=1e-12)
            for state in ("off", "on"):
                drift = image_mae(handled[f"base-{state}"][mask], handled[f"captured-{state}"][mask])
                assert np.isclose(drift, rows[zone]["spreads"][state])
            scores_checked += 1
    return {"replicated_files": len(inventory), "reference_readouts": reference_checks,
            "candidate_and_identity_outputs": output_checks, "recomputed_regions": scores_checked}


def encode(frame, subsampling):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, format="JPEG", quality=85, subsampling=subsampling)
    buffer.seek(0)
    with Image.open(buffer) as image:
        return np.asarray(image)


def subsampling_check(archive, results):
    stats, jpeg420_identities = {}, 0
    for family in GROUPS:
        png = f"{family}/png"
        stats[png] = results["descriptors"][png]
        stats[f"{family}/jpeg420"] = results["descriptors"][f"{family}/jpeg"]
        rows = {}
        for role in ROLES:
            # Both transcodes start from the exact same frozen uncompressed pixel array.
            saved = archive/"inputs"/family
            original = checked_rgb(saved/"png"/f"{role}.png", stats[png][role]["sha256"])
            old = checked_rgb(saved/"jpeg"/f"{role}.jpeg", results["descriptors"][f"{family}/jpeg"][role]["sha256"])
            np.testing.assert_array_equal(encode(original, 2), old)
            jpeg420_identities += 1
            rows[role] = detail_statistic(linear(encode(original, 0)))
        stats[f"{family}/jpeg444"] = rows
    verdicts = screen(stats)
    paired = {}
    for family in GROUPS:
        for extension in ("png", "jpeg420", "jpeg444"):
            case = f"{family}/{extension}"
            paired[case] = {}
            for light in ("base", "captured"):
                off, on = (stats[case][f"{light}-{state}"]["features"] for state in ("off", "on"))
                paired[case][light] = on[0]-off[0] if off is not None and on is not None else None
    counts = {}
    for extension in ("png", "jpeg420", "jpeg444"):
        counts[extension] = {state: sum(verdicts[f"{family}/{extension}"][f"{light}-{state}"]["state"] == state
                                       for family in GROUPS[:2] for light in ("base", "captured"))
                             for state in ("off", "on")}
    return {"jpeg420_pixel_match": jpeg420_identities, "correct_main": counts, "same_light_edit_gaps": paired,
            "jpeg444_readouts": {case: rows for case, rows in stats.items() if case.endswith("jpeg444")},
            "predictions": verdicts, "enough_444_recovery": min(counts["jpeg444"].values()) >= 3,
            "protocol": digest(PROTOCOL), "driver": digest(Path(__file__))}


def main(base, first, second, output):
    archive = base / "shared-warm-look-shading-bend-a"
    results = json.loads((first/"results.json").read_bytes())
    verifies = verify(base, archive, first, second, results)
    extra = subsampling_check(archive, results)
    if output.exists():
        raise FileExistsError(output)
    json_to(output, {"verified": verifies, "jpeg": extra, "main_result_sha256": digest(first/"results.json")})
    print(verifies, extra["correct_main"], extra["enough_444_recovery"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "first", "second", "output"):
        parser.add_argument(argument, type=Path)
    main(**vars(parser.parse_args()))
