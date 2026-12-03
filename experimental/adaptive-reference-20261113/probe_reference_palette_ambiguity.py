"""Find conflicting color edits that agree on the pixels of one reference."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from itertools import combinations
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, __version__ as pillow_version, features

from probe_global_warm_light_look_overlap import cohorts
from probe_negs_reference_gamut import MASKS, WORKBENCH, checked, load_json
from probe_negs_same_exposure import PAIRS, write_json
from probe_openstill_look_intake import REVISION, apply_table, read_tables
from probe_target_mirror_chroma import digest, panel
from probe_warmth_development_workbench import CHECKPOINT, Case, Picture, export_cases, read_export, research13, serving


RADIUS = 2
TARGET_GATE = 3
MAX_REFERENCE = 512
SAMPLE_AXIS = 32


def prepared_cases(base):
    items = {}
    for family, (references, _, target, masks, identities) in cohorts(base).items():
        items[family] = (references["base"], target, masks, identities)
    folder, checksum = WORKBENCH["fixed"]
    root = base / folder
    report = load_json(root / "results.json", checksum)
    for source, target in PAIRS:
        hashes = {role: report["inputs"][role]["before"]["png_sha256"] for role in (source, target)}
        images = []
        for key in (source, target):
            with Image.open(checked(root / "inputs" / f"{key}-before.png", hashes[key])) as image:
                images.append(np.array(image.convert("RGB")))
        with np.load(checked(root / f"areas-{target}.npz", MASKS[target])) as source_masks:
            if set(source_masks.files) != {"whole", "face", "pale"}:
                raise ValueError(f"Changed portrait score regions: {target}")
            masks = {name: source_masks[name] for name in source_masks.files}
        items[f"portrait-{target}"] = (*images, masks, dict(reference=hashes[source], target=hashes[target], mask=MASKS[target]))
    return items


def resized(reference):
    height, width = reference.shape[:2]
    scale = min(1., MAX_REFERENCE / max(height, width))
    size = (round(width * scale), round(height * scale))
    source = Image.fromarray(reference)
    return np.array(source.resize(size, resample=Image.Resampling.BICUBIC))


def compress(image):
    buffer = BytesIO()
    Image.fromarray(image).save(buffer, "JPEG", quality=85, subsampling=2)
    buffer.seek(0)
    with Image.open(buffer) as opened:
        return np.array(opened.convert("RGB"))


def complete_search(reference, tables, reverse):
    h, w = reference.shape[:2]
    palette, ids = np.unique(reference.reshape(-1, 3), axis=0, return_inverse=True)
    y = np.linspace(0, h-1, SAMPLE_AXIS, dtype=np.intp)
    x = np.linspace(0, w-1, SAMPLE_AXIS, dtype=np.intp)
    sample_ids = ids.reshape(h, w)[np.ix_(y, x)].reshape(-1)
    frames, samples, coded = {}, {}, {}
    labels = sorted(tables, reverse=reverse)
    for name in labels:
        colors = apply_table(palette.reshape(1, -1, 3), tables[name]).reshape(-1, 3)
        frames[name] = colors
        samples[name] = colors[sample_ids].astype(np.int16)
        jpeg = compress(colors[ids].reshape(reference.shape))
        coded.setdefault(sha256(jpeg.tobytes()).hexdigest(), []).append(name)
    identical = {tuple(sorted(names)) for group in coded.values() for names in combinations(group, 2)}
    near, closest = set(), None
    count = 0
    for first, second in combinations(sorted(tables), 2):
        count += 1
        difference = np.abs(samples[first] - samples[second])
        ranking = (int(difference.sum()), first, second)
        if closest is None or ranking < closest:
            closest = ranking
        if difference.max() <= 2 * RADIUS and np.abs(np.subtract(frames[first], frames[second], dtype=np.int16)).max() <= 2 * RADIUS:
            near.add((first, second))
    retained = sorted(near | identical | {closest[1:]})
    saved = {}
    for pair in retained:
        endpoints = [frames[name][ids].reshape(reference.shape) for name in pair]
        gap = np.abs(np.subtract(*endpoints, dtype=np.int16))
        row = dict(jpeg_identical=pair in identical, share_midpoint=pair in near, closest_control=pair == closest[1:],
                   reference_mae=float(gap.mean()), reference_max=int(gap.max()))
        midpoint = None
        if pair in near:
            midpoint = ((endpoints[0].astype(np.int16) + endpoints[1] + 1) // 2).astype(np.uint8)
            for frame in endpoints:
                if np.abs(np.subtract(midpoint, frame, dtype=np.int16)).max() > RADIUS:
                    raise ValueError("Bounded common reference exceeds radius")
        if pair in identical:
            encoded = [compress(image) for image in endpoints]
            np.testing.assert_array_equal(*encoded)
            common, row["common_reference_type"] = encoded[0], "jpeg85_decoded"
        elif midpoint is not None:
            common, row["common_reference_type"] = midpoint, "bounded_rgb8_midpoint"
        else:
            common, row["common_reference_type"] = None, None
        saved[pair] = (row, endpoints, common)
    return saved, dict(pairs_screened=count, jpeg_equal_pairs=len(identical), midpoint_pairs=len(near))


def store_frame(path, frame):
    Image.fromarray(frame).save(path)
    return Picture(path, digest(path))


def distances(left, right, masks):
    if left.shape != right.shape or left.ndim != 3 or left.shape[2] != 3:
        raise ValueError("Scoring needs the same HxWx3 target geometry")
    if left.dtype != np.uint8 or right.dtype != np.uint8:
        raise ValueError("Scoring needs RGB8 outputs")
    error = np.abs(np.subtract(left, right, dtype=np.int16))
    results = {}
    for name, mask in masks.items():
        if mask.shape != left.shape[:2] or mask.dtype != np.bool_:
            raise ValueError(f"Score region geometry changed: {name}")
        if mask.sum() >= 256:
            results[name] = float(error[mask].mean())
    return results


def run(base, output, reverse=False):
    start = monotonic()
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    sources = prepared_cases(base)
    output.mkdir()
    keep, screen, boards, pictures, actual_inputs = {}, {}, {}, {}, {}
    for name, (reference, _, masks, identity) in sources.items():
        normalized = resized(reference)
        retained, info = complete_search(normalized, tables, reverse)
        regions = {key: dict(pixels=int(mask.sum()), scoreable=bool(mask.sum() >= 256),
                             sha256=sha256(mask.tobytes()).hexdigest()) for key, mask in masks.items()}
        keep[name] = retained
        screen[name] = {**info, "identities": identity, "regions": regions,
                        "normalized_reference_rgb_sha256": sha256(normalized.tobytes()).hexdigest()}
    write_json(output / "reference-selection.json", {name: {
        **screen[name], "selected": {"/".join(pair): row for pair, (row, _, _) in retained.items()},
    } for name, retained in keep.items()})
    for name, (_, target, masks, _) in sources.items():
        pictures[name] = []
        for number, (pair, (row, original_refs, common)) in enumerate(keep[name].items(), 1):
            key = f"{name}-{number}"
            folder = output / key
            folder.mkdir()
            left, right = [apply_table(target, tables[look]) for look in pair]
            separation = distances(left, right, masks)
            record = {**row, "looks": list(pair), "target_region_mae": separation,
                      "disjoint_region_gates": [area for area, gap in separation.items() if gap > 2 * TARGET_GATE],
                      "files": {}}
            for role, image in zip(("reference_a", "reference_b", "target_a", "target_b"),
                                   (*original_refs, left, right), strict=True):
                record["files"][role] = store_frame(folder / f"{role}.png", image).sha256
            if common is not None:
                common_ref = store_frame(folder / "common-reference.png", common)
                record["files"]["common_reference"] = common_ref.sha256
                if record["disjoint_region_gates"]:
                    target_input = store_frame(folder / "target-source.png", target)
                    record["files"]["target_source"] = target_input.sha256
                    actual_inputs[key] = (Case(target_input, {"common": common_ref}, {}), masks, left, right, record)
            pictures[name].append(record)
            if row["closest_control"]:
                boards[key] = dict(ref_A=original_refs[0], ref_B=original_refs[1], target_A=left, target_B=right)
    if actual_inputs:
        with serving(research13(output / "13")) as server:
            frames = export_cases(server, output / "13", {k: v[0] for k, v in actual_inputs.items()})
        for name, (_, masks, left, right, record) in actual_inputs.items():
            path = output / "13" / "cases" / name / "common.png"
            row = frames["outputs"][name]["common"]
            actual = read_export(path, row["output"], left.shape)
            record["workbench"] = dict(sha256=row["output"], reference=row["reference"],
                                       reference_type=record["common_reference_type"],
                                       against_a=distances(actual, left, masks), against_b=distances(actual, right, masks))
    write_json(output / "results.json", dict(source_revision=REVISION, radius=RADIUS, target_mae=TARGET_GATE,
               references=screen, examples=pictures, disjoint_witnesses=len(actual_inputs),
               runtime=dict(pillow=pillow_version, jpeg=features.version_codec("jpg"), numpy=np.__version__),
               probe_sha256=digest(Path(__file__)), expected_13_checkpoint=CHECKPOINT,
               comparison_sha256=panel(output / "comparison.png", boards),
               reference_selection_sha256=digest(output / "reference-selection.json")))
    print(f"{len(screen)} references, {sum(s['pairs_screened'] for s in screen.values())} pairs, "
          f"{len(actual_inputs)} witnesses, {monotonic()-start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
