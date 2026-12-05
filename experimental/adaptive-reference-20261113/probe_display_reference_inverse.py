"""Replace only the reference working frames with an inverse display render."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from probe_commons_authored_portrait_replay import regions
from probe_darktable_info_balance import output_metrics
from probe_native_balance_transfer import (
    ARCHIVE, ARCHIVE_SHA, CLI_SHAS, MIN_TOTAL, PROFILE_PATH, PROFILE_SHA, STRENGTH,
    capture, digest, display, features, fitted_field, guard, read_pfm,
    tail_settings, transform_working,
)
from probe_target_mirror_chroma import checked_json, panel, save
from segment import Segmenter
from spatial_render import finish_spatial


NATIVE_RESULTS_SHA = "1d9b9cc30eceb8e68c390ac2e519ee90c5f789b43f7c885df2f470f48f79f013"
RGB8_RESULTS_SHA = "424a8312318350b20d63ba1f07123314e9ba81ae65684704eeb66d6c4bcb467a"
PROTOCOL = Path(__file__).with_name("display-reference-inverse-protocol.md")
DEPTH_PROTOCOL = PROTOCOL.with_name("display-reference-depth-protocol.md")
REFERENCE_ROLES = ("olympus-own-off", "olympus-own-on")


def make_atlas():
    axis = np.concatenate(([-1/16, -1/32, -1/64, -1/128, 0], np.geomspace(1/8192, 8, 95)))
    return np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1).reshape(1000, 1000, 3).astype(np.float32)


def packed_rgb(values, bit_depth):
    codes = values.astype(np.uint64 if bit_depth == 16 else np.uint32)
    return (codes[..., 0] << (2*bit_depth)) | (codes[..., 1] << bit_depth) | codes[..., 2]


def unpack_rgb(codes, bit_depth):
    maximum = (1 << bit_depth)-1
    rgb = np.column_stack((codes >> (2*bit_depth), (codes >> bit_depth) & maximum, codes & maximum))
    return rgb.astype(np.float64) * (255/maximum)


def inverse_reference(atlas, rendered, frames, bit_depth=8):
    if atlas.shape != rendered.shape:
        raise ValueError("Atlas render changed its pixel grid")
    linear = atlas.reshape(-1, 3)
    colors, indices, count = np.unique(packed_rgb(rendered, bit_depth).ravel(), return_inverse=True, return_counts=True)
    centroids = np.column_stack([np.bincount(indices, weights=channel) / count for channel in linear.T])
    luminance = linear.sum(axis=1)
    low, high = np.full(len(colors), np.inf), np.full(len(colors), -np.inf)
    np.minimum.at(low, indices, luminance)
    np.maximum.at(high, indices, luminance)
    tree = cKDTree(unpack_rgb(colors, bit_depth))

    recovered, summaries = [], []
    for frame in frames:
        codes, index, frequency = np.unique(packed_rgb(frame, bit_depth).ravel(), return_inverse=True, return_counts=True)
        distance, neighbors = tree.query(unpack_rgb(codes, bit_depth), k=8, workers=2)
        weights = 1 / np.maximum(distance, 1e-3)
        inverse = (centroids[neighbors] * weights[..., None]).sum(axis=1) / weights.sum(axis=1, keepdims=True)
        exact = distance[:, 0] == 0
        inverse[exact] = centroids[neighbors[exact, 0]]
        ambiguous = exact & (count[neighbors[:, 0]] > 1)
        nearest_span = high[neighbors[:, 0]] - low[neighbors[:, 0]]
        summaries.append(dict(unique_input_codes=len(codes), exact_pixels=int(frequency[exact].sum()),
                              exact_ambiguous_pixels=int(frequency[ambiguous].sum()), pixels=int(frequency.sum()),
                              nearest_distance_mean=float(np.average(distance[:, 0], weights=frequency)),
                              exact_ambiguous_sum_span_max=float(nearest_span[ambiguous].max(initial=0))))
        recovered.append(inverse[index].reshape(frame.shape).astype(np.float32))
    return recovered, dict(codes=len(colors), collided_codes=int(np.count_nonzero(count > 1)),
                           max_codes_per_bucket=int(count.max()), inputs=summaries)


def reference_errors(true_pair, inverse_pair):
    real = [features(image[::8, ::8]) for image in true_pair]
    estimated = [features(image[::8, ::8]) for image in inverse_pair]
    valid = np.logical_and.reduce([total >= MIN_TOTAL for values, total in real + estimated])
    if not valid.any():
        raise ValueError("No common positive reference samples")
    truth_off, truth_on = (vals[valid] for vals, _ in real)
    inverse_off, inverse_on = (vals[valid] for vals, _ in estimated)
    return dict(samples=int(valid.sum()), all_samples=int(valid.size),
                off_mae=np.abs(inverse_off-truth_off).mean(axis=0).tolist(),
                on_mae=np.abs(inverse_on-truth_on).mean(axis=0).tolist(),
                edit_mae=np.abs((inverse_on-inverse_off)-(truth_on-truth_off)).mean(axis=0).tolist())


def reference_displays(cli, source, profile, shots, out, reverse, bit_depth):
    states = [read_pfm(shots["olympus"][i][0]) for i in (0, 1)]
    limit = max(states[0].shape[:2])
    rendered, controls, settings = {}, {}, {}
    for index in (0, 1)[::(-1 if reverse else 1)]:
        role = REFERENCE_ROLES[index]
        frozen = source / "capture" / role
        original_settings = (frozen / "settings.xmp").read_bytes()
        settings[index] = tail_settings(frozen / "library.db", ("agx",), original_settings)
        original = shots["olympus"][index][1]
        replay, _ = display(cli, states[index], profile, settings[index], out / role / "control")
        controls[role] = guard(replay, original)
        if not controls[role]["passed"]:
            raise ValueError(f"Reference replay did not match: {role} {controls[role]}")
        rendered[index], _ = display(cli, states[index], profile, settings[index], out / role / "full",
                                     limit=limit, bit_depth=bit_depth)
        if rendered[index].shape != states[index].shape:
            raise ValueError(f"Full size reference changed pixel grid: {role}")
        controls[role][f"decoded_rgb{bit_depth}_sha256"] = sha256(rendered[index].tobytes()).hexdigest()
    if settings[0] != settings[1]:
        raise ValueError("Reference states have different AgX settings")
    return states, [rendered[i] for i in (0, 1)], settings[0], controls


def encoding_controls(archive, chart, rendered):
    earlier = checked_json(archive / "results.json", RGB8_RESULTS_SHA)
    names = ("atlas", *REFERENCE_ROLES)
    files = (archive / "atlas/native.png", *(archive / name / "full/native.png" for name in REFERENCE_ROLES))
    hashes = (earlier["atlas_rgb8_sha256"],
              *(earlier["reference_controls"][name]["decoded_rgb8_sha256"] for name in REFERENCE_ROLES))
    controls = {}
    for name, high, path, expected_hash in zip(names, (chart, *rendered), files, hashes, strict=True):
        with Image.open(path) as image:
            low = np.asarray(image.convert("RGB"))
        if high.dtype != np.uint16 or sha256(low.tobytes()).hexdigest() != expected_hash:
            raise ValueError(f"Encoding input did not match: {name}")
        controls[name] = guard(np.rint(high / 257).astype(np.uint8), low)
        if not controls[name]["passed"]:
            raise ValueError(f"RGB16 to RGB8 control did not match: {name} {controls[name]}")
    return controls


def compare_targets(cli, profile, shots, model, out, frozen_results, reverse):
    outcomes, boards = {}, {}
    segmenter = Segmenter()
    try:
        for name in ("sony", "portrait")[::(-1 if reverse else 1)]:
            target = shots[name]
            original, raw_edited = (target[i][1] for i in (0, 1))
            expected = finish_spatial(original, raw_edited, STRENGTH)
            changed, coverage = transform_working(read_pfm(target[0][0]), model)
            rendered, counts = display(cli, changed, profile, target["tail"], out / name / "display")
            candidate = finish_spatial(original, rendered, STRENGTH)
            mask = {k: v for k, v in regions(segmenter, original).items() if k in ("whole", "face", "pale")}
            score = output_metrics(original, expected, {"off": original, "on": candidate}, mask)
            prior = frozen_results[name]["score"]["results"]["on"]
            excess = {region: row["mae"] - prior[region]["mae"]
                      for region, row in score["results"]["on"].items() if row["available"]}
            outcomes[name] = dict(score=score, coverage=coverage, counts=counts, added_mae_rgb8=excess,
                                  candidate_sha256=save(out / f"{name}-candidate.png", candidate))
            boards[name] = {"target": original, "native expected": expected, "from rendered reference": candidate}
            print(name, "joint", score["joint"], "added MAE", excess, flush=True)
    finally:
        segmenter.close()
    panel(out / "compare.png", dict(sorted(boards.items())))
    return outcomes


def run(base, cli, source, out, reverse, rgb8_archive):
    started = monotonic()
    if not all(p.is_absolute() and str(p).isascii() for p in (base, cli, source, out)):
        raise ValueError("Use absolute ASCII paths for the native CLI")
    if digest(cli) != CLI_SHAS["5.6.2"]:
        raise ValueError("Unexpected darktable")
    frozen = checked_json(source / "results.json", NATIVE_RESULTS_SHA)
    for role in frozen["capture"]:
        if not (source / "capture" / role / "native.png").is_file():
            raise ValueError(f"The frozen replay capture is missing: {role}")
    archive = checked_json(base / ARCHIVE / "results.json", ARCHIVE_SHA)
    shots, captured = capture(base, cli, base / ARCHIVE, archive, source, reverse)
    if captured != frozen["capture"]:
        raise ValueError("Prior float capture does not match the frozen receipt")
    with Image.open(base / PROFILE_PATH) as img:
        profile = img.info["icc_profile"]
    if sha256(profile).hexdigest() != PROFILE_SHA:
        raise ValueError("Unexpected ICC")
    out.mkdir()
    bit_depth = 16 if rgb8_archive is not None else 8
    true_pair, rendered, settings, controls = reference_displays(cli, source, profile, shots, out, reverse, bit_depth)
    atlas = make_atlas()
    chart, _ = display(cli, atlas, profile, settings, out / "atlas", bit_depth=bit_depth)
    checked = encoding_controls(rgb8_archive, chart, rendered) if rgb8_archive is not None else None
    recovered, collision = inverse_reference(atlas, chart, rendered, bit_depth)
    error = reference_errors(true_pair, recovered)
    model, fit = fitted_field(*recovered)
    results = compare_targets(cli, profile, shots, model, out, frozen["results"], reverse)
    admission = results["sony"]["score"]["joint"] and max(results["portrait"]["added_mae_rgb8"].values()) <= .5
    protocol = DEPTH_PROTOCOL if rgb8_archive is not None else PROTOCOL
    report = dict(previous_results=NATIVE_RESULTS_SHA, protocol=digest(protocol), probe=digest(Path(__file__)),
                  reference_controls=controls,
                  collisions=collision, reference_error=error, fit=fit, results=results, diagnostic_pass=bool(admission))
    report[f"atlas_rgb{bit_depth}_sha256"] = sha256(chart.tobytes()).hexdigest()
    if checked is not None:
        report.update(previous_rgb8=RGB8_RESULTS_SHA, encoding_controls=checked, bit_depth=bit_depth)
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if monotonic() - started > 480:
        raise TimeoutError("Exceeded the per-order budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--rgb8-archive", type=Path, help="Render a 16-bit reference and compare with this frozen RGB8 run")
    args = parser.parse_args()
    run(args.base, args.cli, args.source, args.out, args.reverse, args.rgb8_archive)
