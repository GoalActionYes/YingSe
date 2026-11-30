"""Measure the reach of existing portrait controls through the 13 PNG endpoint."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic, sleep

import numpy as np
import torch

from probe_global_warm_light_look_overlap import LIGHTS, cohorts
from probe_gros_local_editor_channel import request, serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import LOOKS, ROLES, grade
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export, research13
from reference_color_app.adjustments import transform
from spatial_render import finish_spatial


ORIGINAL_EXPORTS = "f90582a38b624a91b89d354b1bb80e156726657e6d8e720d88bdbb5fa755cc3f"
ORIGINAL_RESULTS = "87d1a4c022637a361ebf49b95af8a31e04e32573b257b2db7151297f06e33530"
BASIC_NAMES = ("temperature", "tint", "brightness", "contrast", "saturation")
LIMIT = 30
BUDGET = 360


def settings(values):
    result = {"basic": dict(zip(BASIC_NAMES, values[:5], strict=True))}
    if len(values) == 8:
        result["hsl"] = {"orange": list(values[5:])}
    return result


def split_regions(areas):
    y, x = np.indices(areas["whole"].shape)
    training = (y // 16 + x // 16) % 2 == 0
    sample, held_out = {}, {}
    for name, area in areas.items():
        chosen = np.flatnonzero(area & training)
        held_out[name] = area & ~training
        if min(chosen.size, int(held_out[name].sum())) < 128:
            raise ValueError(f"Not enough distributed support for {name}")
        sample[name] = chosen[np.linspace(0, len(chosen) - 1, min(len(chosen), 768), dtype=int)]
    return sample, held_out


def fit(original, full, expected, regions, initial):
    indices = np.concatenate(list(regions.values()))
    counts = [len(chosen) for chosen in regions.values()]
    ends = np.cumsum([0, *counts[:-1]])
    source = original.reshape(-1, 3)[indices].astype(np.float32) / 255
    mapped = full.reshape(-1, 3)[indices].astype(np.float32) / 255
    incoming = source * (1 - STRENGTH) + mapped * STRENGTH
    target = expected.reshape(-1, 3)[indices].astype(np.int16)
    tried = {}

    def cost(values):
        if values not in tried:
            pixels = np.rint(transform(incoming, settings(values)) * 255).astype(np.int16)
            pixel_error = np.abs(pixels - target).mean(axis=1)
            per_region = np.add.reduceat(pixel_error, ends) / counts
            loss = float(per_region.max() + .15 * per_region.mean())
            tried[values] = (loss, sum(map(abs, values)), values)
        return tried[values]

    current = initial
    before = cost(current)[0]
    for step in (10, 5, 2, 1):
        for _ in range(2):
            start = current
            for axis in range(len(current)):
                neighbors = [current]
                for offset in (-step, step):
                    changed = max(-LIMIT, min(LIMIT, current[axis] + offset))
                    neighbors.append(current[:axis] + (changed,) + current[axis + 1:])
                current = min(neighbors, key=cost)
            if start == current:
                break
    return settings(current), current, dict(initial=before, fitted=cost(current)[0], evaluated=len(tried))


def export(server, target, mapping, path, strength, shape, knobs=None):
    job = request(server, "/api/export", dict(mapping_id=mapping, media_id=target, kind="png",
                                              strength=strength, adjustments=knobs))
    deadline = monotonic() + 45
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("Portrait PNG export did not finish")
        sleep(.04)
        job = request(server, "/api/jobs/" + job["id"])
    if job["status"] != "done":
        raise RuntimeError(job)
    path.write_bytes(request(server, job["result_url"]))
    checksum = digest(path)
    return read_export(path, checksum, shape), checksum


def run(base, source, out):
    start = monotonic()
    if STRENGTH != .8:
        raise ValueError("The design requires the original 80 percent strength")
    torch.set_num_threads(4)
    archived = base / "partial-palette-transport-a"
    receipt = checked_json(archived / "exports.json", ORIGINAL_EXPORTS)
    results = checked_json(archived / "results.json", ORIGINAL_RESULTS)
    path = archived / "source/gros"
    _, _, original, areas, _ = cohorts(base)["gros"]
    tables, table_records, _ = read_tables(source)
    if any(table_records[name] != results["looks"][name] for name in LOOKS):
        raise ValueError("Changed original grading tables")
    expected = {name: apply_table(original, tables[name]) for name in LOOKS}
    samples, held_out = split_regions(areas)
    out.mkdir()
    evidence, pictures, targets = {}, {}, {}
    with serving(research13(out / "server")) as server:
        target_path = path / "target.png"
        target_hash = receipt["targets"]["gros"]
        np.testing.assert_array_equal(read_export(target_path, target_hash, original.shape), original)
        target = request(server, "/api/media", target_path.read_bytes(), "target.png")["id"]

        def analyze(reference):
            return request(server, "/api/analyze", dict(target_id=target, reference_id=reference))["mapping_id"]

        self_image, self_hash = export(server, target, analyze(target), out / "same.png", STRENGTH, original.shape)
        np.testing.assert_array_equal(self_image, original)
        if self_hash != receipt["identities"][target_hash]:
            raise ValueError("Same-image export bytes differed from registered result")

        for role in ROLES:
            if monotonic() - start > BUDGET:
                raise TimeoutError("Portrait control comparison exceeded its machine budget")
            folder = out / role
            folder.mkdir()
            record = receipt["outputs"]["gros"][role]
            reference_path = path / f"{role}.png"
            references = read_export(reference_path, record["reference"], original.shape)
            reference = request(server, "/api/media", reference_path.read_bytes(), "reference.png")["id"]
            mapping = analyze(reference)
            try:
                mapping_record = server.store.get_mapping_record(mapping)
                if mapping_record["identity"]["codefingerprint"] != record["analysis"]["code"]:
                    raise ValueError("Replayed model code identity changed")
            except KeyError as error:
                raise ValueError("Missing registered model code") from error
            old, old_hash = export(server, target, mapping, folder / "13.png", STRENGTH, original.shape)
            if old_hash != record["output"]:
                raise ValueError(f"13 no longer reproduces the frozen PNG at {role}")
            full, full_hash = export(server, target, mapping, folder / "full.png", 1, original.shape)
            np.testing.assert_array_equal(old, finish_spatial(original, full, STRENGTH))
            half = np.rint((original.astype(np.float32) + old) / 2).astype(np.uint8)
            state = role.split("-", 1)[1]
            desired = expected.get(state, original)
            basic, values, basic_fit = fit(original, full, desired, samples, (0,) * 5)
            hsl, _, hsl_fit = fit(original, full, desired, samples, values + (0,) * 3)
            variants = {"13": old, "half": half}
            row = {"reference": record["reference"], "13": old_hash, "full": full_hash,
                   "analysis": record["analysis"], "half": save(folder / "half.png", half)}
            for arm, controls, fitting in (("basic", basic, basic_fit), ("basic_orange", hsl, hsl_fit)):
                actual, checksum = export(server, target, mapping, folder / f"{arm}.png",
                                          STRENGTH, original.shape, controls)
                np.testing.assert_array_equal(actual, finish_spatial(original, full, STRENGTH, controls))
                row[arm] = dict(png=checksum, settings=controls, fitting=fitting)
                variants[arm] = actual
            evidence[role] = row
            pictures[role] = variants
            targets[role] = references
            print(role, flush=True)

    appearances = {}
    for look in LOOKS:
        frames = {f"{lamp}-{state}": f"{lamp}-{look if state == 'on' else 'off'}"
                  for lamp in LIGHTS for state in ("off", "on")}
        arms = {arm: {label: pictures[role][arm] for label, role in frames.items()}
                for arm in ("13", "half", "basic", "basic_orange")}
        comparisons = {"target": {"original": original, "expected": expected[look]},
                       "reference": {label: targets[key] for label, key in frames.items()},
                       **arms}
        appearances[look] = dict(
            board=panel(out / f"{look}.png", comparisons),
            expected=save(out / f"expected-{look}.png", expected[look]),
            full={arm: grade(original, expected[look], images, areas) for arm, images in arms.items()},
            held_out={arm: grade(original, expected[look], images, held_out) for arm, images in arms.items()},
        )
    if monotonic() - start > BUDGET:
        raise TimeoutError("Portrait control comparison exceeded its machine budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(
        script=digest(script), protocol=digest(script.with_name("portrait-manual-reach-protocol.md")),
        strength=STRENGTH, checkpoint=CHECKPOINT, baseline_receipts=[ORIGINAL_EXPORTS, ORIGINAL_RESULTS],
        photo=target_hash, cases=evidence, same=self_hash, appearances=appearances,
        sample_counts={name: len(chosen) for name, chosen in samples.items()},
        held_out_counts={name: int(mask.sum()) for name, mask in held_out.items()},
    ))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for parameter in ("base", "source", "out"):
        parser.add_argument(parameter, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.source.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
