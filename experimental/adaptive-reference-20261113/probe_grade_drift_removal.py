"""Test removing shared output drift without reading evaluation masks or answers."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from evaluate_positional_warmth_trial import heldout_scores
from probe_gros_film_b_cross import score as score_film
from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight, score_outputs as score_skin
from probe_gros_portrait_light_transfer import masks as film_areas
from probe_gros_skin_wall_cross_control import ARCHIVE, INPUT_KEYS, score_region
from probe_matched_wall_warmth_workbench import target_areas
from probe_playraw_flash_room_workbench import added_endpoints
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from run_positional_warmth_trial import MANIFEST_SHA, ROLES, read_manifest, read_photo
from spatial_render import finish_spatial


CHANNELS = {"neg": ("gros-skin-wall-cross-v1", "35b463f8bc935bb2922091483072900a479161c838114c5f86dbc8979402875d"),
            "wall": ("positional-warmth-formal-v1", "4645a0a72445224930e2e4d9a9e768f4c3d65d49f1e5d4a2c609c6c7349b8d8d"),
            "skin": ("gros-local-editor-channel-v2", ARCHIVE),
            "film": ("gros-film-b-cross-v2", "4413ee3468586d3ab5e715013c5e86d9c24412781e8385e75d5664b6e50df260")}
FILM_REGIONS = "d69083602c80e65a859dd90531861cd283dffe99de90fb878c981d58315235c5"
ARMS = ("13", "level", "band", "matched_strength")
LEVELS = np.arange(16, 256, 32)
LUMA = np.array([.2126, .7152, .0722], dtype=np.float32)


def medians(histograms):
    count = histograms.sum(axis=-1)
    cum = histograms.cumsum(axis=-1)
    low = (cum <= ((count - 1) // 2)[..., None]).sum(axis=-1)
    high = (cum <= (count // 2)[..., None]).sum(axis=-1)
    return (low + high) / 2 - 255


def remap(original, rendered):
    if (original.ndim != 3 or original.shape != rendered.shape or original.shape[2] != 3
            or original.dtype != np.uint8 or rendered.dtype != np.uint8):
        raise ValueError("Drift comparison needs two matching RGB8 frames")
    flat = original.reshape(-1, 3)
    image = rendered.reshape(-1, 3)
    delta = np.subtract(image, flat, dtype=np.int16)
    luminance = flat @ LUMA
    bands = np.minimum(luminance.astype(np.int32) // 32, 7)
    counts = np.bincount(bands, minlength=8)
    histograms = np.array([np.bincount(bands * 511 + row + 255, minlength=8*511).reshape(8, 511)
                           for row in delta.T], dtype=np.int64)
    level = medians(histograms.sum(axis=1))
    eligible = counts >= 128
    active = medians(histograms[:, eligible, :])
    drift = np.column_stack([np.interp(luminance, LEVELS[eligible], row) for row in active]) if eligible.any() else level
    level_img = np.rint(np.clip(image - level, 0, 255)).astype(np.uint8)
    band_img = np.rint(np.clip(image - drift, 0, 255)).astype(np.uint8)
    baseline_energy = float(np.square(delta.astype(np.float32)).sum(dtype=np.float64))
    energy = float(np.square(np.subtract(band_img, flat, dtype=np.float32)).sum(dtype=np.float64))
    factor = min(1., np.sqrt(energy / baseline_energy)) if baseline_energy else 0.
    matched = np.rint(np.clip(flat + factor * delta, 0, 255)).astype(np.uint8)
    exports = dict(level=level_img.reshape(original.shape), band=band_img.reshape(original.shape),
                   matched_strength=matched.reshape(original.shape))
    return exports, dict(level=level.tolist(), sample_counts=counts.tolist(), band_values=active.T.tolist(),
                         matched_factor=factor, band_rms=float(np.sqrt(energy / delta.size)))


def render_sources(base, archives, manifest):
    for key, record in archives["neg"][1]["cases"].items():
        family, donor = key.split("/")
        photo = manifest["families"][family]["target"]["photos"]["off"]
        original = read_photo(base, photo, family)
        folder = archives["neg"][0]
        hashes = archives["neg"][1]["output_identity"]["outputs"]["spatial13"][family][donor]
        paths = {name: folder/"spatial13"/family/donor/f"{name}.png" for name in INPUT_KEYS}
        yield "neg", f"{family}-{donor}", original, paths, hashes

    for trained, fold in archives["wall"][1]["folds"].items():
        family = fold["heldout_family"]
        photo = manifest["families"][family]["target"]["photos"]["off"]
        original = read_photo(base, photo, family)
        folder = archives["wall"][0]/trained/"13"/"heldout"
        hashes = fold["arms"]["13"]["heldout"]["outputs"]
        yield "wall", family, original, {role: folder/f"{role}.png" for role in ROLES}, hashes

    for suite, label in (("skin", "spatial13"), ("film", "13")):
        folder, report = archives[suite]
        for slug, record in report["cases"].items():
            target = slug.split("-from-")[0]
            if suite == "skin":
                original = checked_rgb(folder/target/"cold"/"off.png", report["intake"][target]["cold"]["hashes"]["off"])
            else:
                original = checked_rgb(folder/f"{target}-cold-off.png", report["inputs"][f"{target}-cold"]["hashes"]["off"])
            paths = {name: folder/f"{slug}-{label}-{name}.png" for name in INPUT_KEYS}
            hashes = {name: record["hashes"][f"{label}-{name}"] for name in INPUT_KEYS}
            yield suite, slug, original, paths, hashes


def run(base, out):
    began = monotonic()
    archives = {key: (base/subfolder, checked_json(base/subfolder/"results.json", checksum))
                for key, (subfolder, checksum) in CHANNELS.items()}
    old_root, old_control = archives["neg"]
    old_control["output_identity"] = checked_json(old_root/"export-receipt.json", old_control["receipt"])
    manifest = read_manifest()
    out.mkdir()
    pending = []
    exports = {}
    for suite, name, original, baseline, hashes in render_sources(base, archives, manifest):
        if monotonic() - began > 165:
            raise TimeoutError("Exceeded frozen render budget")
        case = f"{suite}/{name}"
        directory = out/case
        directory.mkdir(parents=True)
        receipt = exports[case] = {}
        for role, path in baseline.items():
            original_output = checked_rgb(path, hashes[role])
            frames, diagnostics = remap(original, original_output)
            receipt[role] = dict(png={arm: save(directory/f"{arm}-{role}.png", pixels) for arm, pixels in frames.items()},
                                 offset=diagnostics)
        pending.append((case, original, baseline, hashes))
        print(case, flush=True)
    json_to(out/"export-receipt.json", exports)
    results = score_exports(base, out, pending, exports, archives, manifest)
    json_to(out/"results.json", results)


def evaluate(case, base, original, arms, manifest, archives):
    suite, key = case.split("/")
    folder, report = archives[suite]
    if suite in ("wall", "neg"):
        family = key if suite == "wall" else key.rsplit("-", 1)[0]
        spec = manifest["families"][family]["target"]
        areas = target_areas(original, spec, False)
        if suite == "wall":
            true_on = read_photo(base, spec["photos"]["on"], family)
            expected = finish_spatial(original, true_on, STRENGTH)
            reports = {arm: heldout_scores(original, expected, frames, areas) for arm, frames in arms.items()}
        else:
            expected = original
            reports = {arm: {zone: score_region(original, frames, mask) for zone, mask in areas.items()}
                       for arm, frames in arms.items()}
        return reports, expected
    target = key.split("-from-")[0]
    rows = report["cases"][key]
    expected = checked_rgb(folder/f"{key}-expected.png", rows["wanted" if suite == "skin" else "expected_sha"])
    code = Path(__file__)
    if suite == "skin":
        bounds = frozen_json(code.with_name("gros-local-editor-cross-regions.json"), REGIONS)
        areas, _ = areas_and_weight(bounds[target], bounds["screen"])
    else:
        bounds = checked_json(code.with_name("gros-portrait-light-regions.json"), FILM_REGIONS)
        areas = film_areas(bounds[target]["cold"], bounds["screen"], original.shape[:2])
    nested = {arm: {light: {state: frames[f"{light}-{state}"] for state in ("off", "on")} for light in ("cold", "warm")}
              for arm, frames in arms.items()}
    if suite == "skin":
        return score_skin(original, expected, nested, areas), expected
    return {arm: score_film(original, expected, frames, areas) for arm, frames in nested.items()}, expected


def score_exports(base, out, pending, receipts, archives, manifest):
    scores = {}
    for case, original, base_paths, base_hashes in pending:
        directory = out/case
        arm_images = {"13": {key: checked_rgb(path, base_hashes[key]) for key,path in base_paths.items()}}
        for arm in ARMS[1:]:
            arm_images[arm] = {key: checked_rgb(directory/f"{arm}-{key}.png", record["png"][arm])
                               for key, record in receipts[case].items()}
        stats, expected = evaluate(case, base, original, arm_images, manifest, archives)
        passed = {arm: all(zone["passed"] for zone in areas.values()) for arm, areas in stats.items()}
        lost_regions = {arm: [zone for zone, values in stats["13"].items() if values["passed"] and not stats[arm][zone]["passed"]]
                        for arm in ARMS[1:]}
        baseline_gates = evaluated_gates(case.split("/")[0], stats["13"])
        lost_checks = {}
        for arm in ARMS[1:]:
            current = evaluated_gates(case.split("/")[0], stats[arm])
            lost_checks[arm] = [key for key, passed in baseline_gates.items() if passed and not current[key]]
        fingerprints = panel(directory/"comparison.png", {"target":{"original":original,"expected":expected}, **arm_images})
        scores[case] = dict(passed=passed, scores=stats, lost_regions=lost_regions,
                            lost_checks=lost_checks, panel=fingerprints,
                            new_endpoints={arm: {key: added_endpoints(original, pixels) for key, pixels in images.items()}
                                           for arm, images in arm_images.items()})
    controls = known_film(out, archives["film"])
    passing = {arm: [case for case, row in scores.items() if row["passed"][arm]] for arm in ARMS}
    base_pass = set(passing["13"])
    candidate, uniform = set(passing["band"]), set(passing["level"])
    gains = sorted(candidate - base_pass)
    checks = dict(new_negative=any(key.startswith("neg/") for key in gains),
                  new_local=any(key.startswith(("wall/", "skin/")) for key in gains),
                  improves_over_uniform=bool(candidate - uniform) and uniform <= candidate,
                  preserved_baseline=base_pass <= candidate and not any(
                      row["lost_regions"]["band"] or row["lost_checks"]["band"] for row in scores.values()),
                  preserves_correct_film=all(record["arms"]["band"]["passes"] for record in controls.values()))
    return dict(manifest=MANIFEST_SHA, archives={key: value[1] for key,value in CHANNELS.items()},
                receipt=digest(out/"export-receipt.json"), scores=scores, film_controls=controls,
                passing=passing, checks=checks, advances=all(checks.values()))


def evaluated_gates(suite, report):
    results = {}
    for zone, row in report.items():
        if suite == "neg":
            for field in ("absolute", "edit", "lamp"):
                for name, value in row[field].items():
                    results[f"{zone}/{field}/{name}"] = value["mae"] <= 3
            continue
        if suite == "wall":
            for name, value in row["errors"].items():
                results[f"{zone}/{name}"] = value <= 3
            if zone == "wall_left":
                for i, projection in enumerate(row["projection"]):
                    results[f"{zone}/projection-{i}"] = projection is not None and .75 <= projection <= 1.25
            continue
        for name, value in row["lamp_spill"].items():
            results[f"{zone}/lamp/{name}"] = value <= 3
        if suite != "skin" or not zone.startswith("screen_"):
            for name, response in row["response"].items():
                results[f"{zone}/style/{name}"] = response["passed"]
        for name, response in row["response"].items():
            results[f"{zone}/off/{name}"] = response["off_matches_original_mae"] <= 3
            if suite == "skin" and zone.startswith("screen_"):
                results[f"{zone}/on/{name}"] = response["on_matches_authored_mae"] <= 3
    return results


def known_film(out, archive):
    folder, report = archive
    controls = {}
    bounds = checked_json(Path(__file__).with_name("gros-portrait-light-regions.json"), FILM_REGIONS)
    for target in ("01", "02", "03"):
        slug = next(key for key in sorted(report["cases"]) if key.startswith(f"{target}-from-"))
        expected = checked_rgb(folder/f"{slug}-expected.png", report["cases"][slug]["expected_sha"])
        original = checked_rgb(folder/f"{target}-cold-off.png", report["inputs"][f"{target}-cold"]["hashes"]["off"])
        arms, proof = remap(original, expected)
        signal = np.subtract(expected, original, dtype=np.float64)
        entries = {}
        areas = film_areas(bounds[target]["cold"], bounds["screen"], original.shape[:2])
        for arm, output in arms.items():
            adjusted = np.subtract(output, original, dtype=np.float64)
            measured = {}
            for name, region in areas.items():
                registered, response = signal[region], adjusted[region]
                power = np.sum(registered*registered)
                projection = float(np.sum(response*registered)/power) if power else None
                error = float(np.mean(np.abs(response-registered)))
                measured[name] = dict(mae=error, projection=projection,
                                      passed=error<=3 and projection is not None and .75<=projection<=1.25)
            entries[arm] = dict(measured=measured, passes=all(row["passed"] for row in measured.values()),
                                added_endpoints=added_endpoints(original, output),
                                sha256=save(out/f"{target}-exact-film-{arm}.png", output))
        controls[target] = dict(arms=entries, offsets=proof, expected=report["cases"][slug]["expected_sha"])
    identity = original.copy()
    arms, _ = remap(identity, identity)
    if not all(np.array_equal(result, identity) for result in arms.values()):
        raise ValueError("Identity result changed")
    return controls


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
