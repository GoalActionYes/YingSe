"""Compare color and high-frequency cues for real captures and known grading."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_hdm_hdr_equal_luminance import linear_rgb
from probe_lutbench_shared_look_coverage import measure
from probe_openstill_look_intake import LUMA, apply_table, read_tables
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_lamp_crossed_look import FAMILIES, LOOK, ROLES
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, read_export
from spatial_render import finish_spatial
from triplet_color import to_srgb


PROTOCOL = Path(__file__).with_name("capture-noise-warmth-protocol.md")
TRAIN_GROUPS = ("clemons", "gros", "mit")
CODECS = ("native", "jpeg92_420")
ARMS = ("color", "noise")
BLACK, WHITE = linear_rgb(np.array([16, 239], dtype=np.uint8))
ARCHIVE = "target-lamp-crossed-look-a"
INPUTS_SHA = "e050a7f9b95283f3149fe58060ca3fd49f0548d849d41ee434c0521657f587af"
EXPORTS_SHA = "f068273d97f590e61d030611db798fd021f9722998199aa42e3cede4b73a36b4"
RESULTS_SHA = "f318afbc633fb95c8c1c178f14e8e12c234255440ae0badde8c59c904e17d324"
ARCHIVED_MODEL = "4606d1ded313fab16be9b22d635c14e230044668fe730dbe66e55822c0950e9c"
CLEMONS_SHA = "57cc10da75ac81e76a489f66e1d7706f474d53238ca9dfa3a220b18075ce9a8a"
CREATOR_SHA = "956b5447ca88b8c26c79b67de32593dee1c1062405b67b3424995ecebb9b1ede"


def center(rgb):
    height, width = rgb.shape[:2]
    h, w = min(height, 1024) // 16 * 16, min(width, 1024) // 16 * 16
    y, x = (height - h) // 2, (width - w) // 2
    return np.ascontiguousarray(rgb[y:y+h, x:x+w])


def recode(rgb):
    stream = BytesIO()
    Image.fromarray(rgb).save(stream, "JPEG", quality=92, subsampling=2)
    with Image.open(stream) as converted:
        return np.asarray(converted.convert("RGB"))


def features(rgb):
    h, w = rgb.shape[:2]
    tiles = linear_rgb(rgb).reshape(h//16, 16, w//16, 16, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 16, 3)
    mu = tiles.mean(axis=(1, 2))
    floor = 1e-6
    lum = mu @ LUMA
    coarse = tiles.reshape(-1, 4, 4, 4, 4, 3).mean(axis=(2, 4)) @ LUMA
    structure = np.std(coarse, axis=(1, 2)) / np.maximum(lum, .04)
    eligible = ((tiles >= BLACK) & (tiles <= WHITE)).all(axis=(1, 2, 3)) & (lum >= .04) & (lum <= .85)
    ids = np.flatnonzero(eligible)
    ids = ids[np.argsort(structure[ids], kind="stable")[:len(ids)*3//10]]
    if len(ids) < 32:
        return {"tiles": len(ids), "color": None, "noise": None}
    tiles, mu, lum = tiles[ids], mu[ids], lum[ids]
    red, green, blue = np.log(mu + floor).T
    color = np.column_stack((red-green, blue-green, np.log(lum)))
    haar = (tiles[:, ::2, ::2] - tiles[:, ::2, 1::2] - tiles[:, 1::2, ::2] + tiles[:, 1::2, 1::2]) / 2
    variance = np.mean(haar**2, axis=(1, 2))
    norm = np.log((variance + floor) / (mu + floor))
    correlation = []
    for left, right in ((0, 1), (2, 1)):
        covariance = np.mean(haar[..., left] * haar[..., right], axis=(1, 2))
        correlation.append(covariance / np.sqrt((variance[:, left] + floor) * (variance[:, right] + floor)))
    noise = np.column_stack((norm[:, 0]-norm[:, 1], norm[:, 2]-norm[:, 1], norm[:, 1], *correlation))
    return {"tiles": len(ids), "color": np.median(color, axis=0).tolist(),
            "noise": np.median(noise, axis=0).tolist()}


def inputs(base, archive, archived, lut, reverse):
    for family in reversed(FAMILIES) if reverse else FAMILIES:
        for role in reversed(ROLES) if reverse else ROLES:
            sha = archived[family]["reference"][role]
            rgb = checked_rgb(archive / "input" / family / f"ref-{role}.png", sha)
            yield family, role, sha, center(rgb)
    directory = base / "clemons-frontal-source-a"
    manifest = checked_json(directory / "intake.json", CLEMONS_SHA)["photos"]
    for name, row in sorted(manifest.items(), reverse=reverse):
        path = directory / f"{name}.jpg"
        if digest(path) != row["sha256"]:
            raise ValueError(f"Unexpected Clemons input: {name}")
        with Image.open(path) as image:
            canvas, _ = to_srgb(ImageOps.exif_transpose(image).convert("RGB"))
            rgb = center(np.asarray(canvas))
        yield "clemons", f"{name}-off", row["sha256"], rgb
        yield "clemons", f"{name}-on", row["sha256"], apply_table(rgb, lut)
    directory = base / "pixls-creator-gold200-prepared-a"
    photos = checked_json(directory / "sources.json", CREATOR_SHA)["photos"]
    for name, row in sorted(photos.items(), reverse=reverse):
        for state, sha in sorted(row["pngs"]["a"].items(), reverse=reverse):
            rgb = checked_rgb(directory / "a" / f"{name}-{state}.png", sha)
            yield "pixls", f"{name}-{state}", sha, center(rgb)


def collect(base, archive, archived, lut, output, reverse):
    observations = {}
    for family, name, source, native in inputs(base, archive, archived, lut, reverse):
        folder = output / "reference" / family
        folder.mkdir(parents=True, exist_ok=True)
        record = {"source": source, "edited": name.endswith("-on"), "views": {}}
        for codec, rgb in zip(CODECS, (native, recode(native)), strict=True):
            stem = f"{name}-{codec}.png"
            row = features(rgb)
            record["views"][codec] = dict(row, sha256=save(folder / stem, rgb))
        observations.setdefault(family, {})[name] = record
    return observations


def calibration(observations, groups, arm):
    origins, scales, centers = [], [], []
    for group in sorted(groups):
        rows = list(observations[group].values())
        stages = [[r["views"]["native"][arm] for r in rows
                   if r["edited"] == state and r["views"]["native"][arm] is not None] for state in (False, True)]
        if not all(stages):
            return None
        origins.append(np.mean(stages[0] + stages[1], axis=0))
        scales.append(np.var(stages[0] + stages[1], axis=0))
        centers.append([np.mean(values, axis=0) for values in stages])
    origin = np.mean(origins, axis=0)
    # Include source-to-source variation in the fixed feature scaling.
    scale = np.sqrt(np.mean(scales, axis=0) + np.var(origins, axis=0)).clip(.001)
    return origin, scale, (np.mean(centers, axis=0) - origin) / scale


def classify(values, calibration_row):
    if values is None or calibration_row is None:
        return None
    center, scale, prototypes = calibration_row
    point = (values - center) / scale
    distances = ((prototypes - point)**2).sum(axis=1)
    if np.isclose(distances[0], distances[1], rtol=0, atol=1e-12):
        return None
    return bool(np.argmin(distances))


def predict(observations):
    scores = {}
    for family, records in sorted(observations.items()):
        groups = set(TRAIN_GROUPS) - {family}
        fits = {arm: calibration(observations, groups, arm) for arm in ARMS}
        scores[family] = {codec: {arm: {
            name: classify(row["views"][codec][arm], fits[arm]) for name, row in sorted(records.items())
        } for arm in ARMS} for codec in CODECS}
    return scores


def matrices(observations, predictions):
    summary = {}
    for family, codecs in predictions.items():
        summary[family] = {}
        for codec, arms in codecs.items():
            summary[family][codec] = {}
            for arm, rows in arms.items():
                summary[family][codec][arm] = [
                    [sum(prediction is predicted and observations[family][name]["edited"] is state
                         for name, prediction in rows.items()) for predicted in (False, True, None)]
                    for state in (False, True)]
    return summary


def product_check(archive, archived, predictions, lut, output):
    receipts = checked_json(archive / "exports.json", EXPORTS_SHA)
    prior = checked_json(archive / "results.json", RESULTS_SHA)
    replays = checked_json(archive / "replays.json", prior["receipts"]["replays"])
    result, frames = {}, {}
    for family in sorted(FAMILIES):
        key = f"{family}/target-base"
        folder = archive / "input" / family
        identity = archived[family]["target"]["target-base"]["png"]
        original = checked_rgb(folder / "target-base.png", identity)
        same = receipts["identities"][identity]
        np.testing.assert_array_equal(read_export(archive / "normal" / f"identity-{identity}.png", same, original.shape),
                                      original)
        record = prior["cases"][key]
        expected = checked_rgb(archive / "offline" / key / "expected.png", record["expected"])
        areas = {}
        for name, sha in archived[family]["regions"].items():
            path = folder / f"region-{name}.png"
            if digest(path) != sha:
                raise ValueError(f"Unexpected archive region: {name}")
            with Image.open(path) as mask:
                areas[name] = np.asarray(mask) == 255
        picked = predictions[family]["native"]["noise"]
        graded = finish_spatial(original, apply_table(original, lut), STRENGTH)
        cooked = {"13": {}, "half": {}, "probe": {}}
        local = output / "candidate" / family
        local.mkdir(parents=True)
        hashes = {}
        for role, row in sorted(receipts["outputs"][key].items()):
            ref_sha = archived[family]["reference"][role]
            if row["reference"] != ref_sha or row["analysis"]["model"] != ARCHIVED_MODEL:
                raise ValueError(f"Unexpected archived comparison: {key}/{role}")
            reference = checked_rgb(folder / f"ref-{role}.png", ref_sha)
            rendered = read_export(archive / "normal/cases" / key / f"{role}.png", row["output"], original.shape)
            half = checked_rgb(archive / "offline" / key / f"half-{role}.png", replays[key][role]["half"])
            proposed = graded if picked[role] is True else original
            for name, frame in zip(cooked, (rendered, half, proposed), strict=True):
                cooked[name][role] = frame
            hashes[role] = save(local / f"{role}.png", proposed)
            truth = expected if role.endswith("-on") else original
            frames[f"{family} / {role}"] = {"reference": reference, "13": rendered, "half": half, "probe": proposed,
                                             "expected": truth}
        scores = {}
        for arm, rows in cooked.items():
            scores[arm] = {}
            for light in ("base", "captured"):
                off, on = (rows[f"{light}-{state}"] for state in ("off", "on"))
                grades = {"off": (off, original, original),
                          "on": (on, expected, original), "response": (on, expected, off)}
                values = {phase: {zone: measure(actual, original, truth, mask, start)
                                  for zone, mask in areas.items()} for phase, (actual, truth, start) in grades.items()}
                scores[arm][light] = {"pass": all(passed_image(entry) for entry in values.values()), "scores": values}
        result[family] = {"scores": scores, "candidate_hashes": hashes}
    return result, panel(output / "comparison.png", frames)


def run(base, output, reverse):
    start = monotonic()
    output.mkdir()
    archive = base / ARCHIVE
    archived = checked_json(archive / "inputs.json", INPUTS_SHA)
    tables, metadata, _ = read_tables(base / "openstill-look-intake-source")
    observations = collect(base, archive, archived, tables[LOOK], output, reverse)
    predictions = predict(observations)
    diagnostics = matrices(observations, predictions)
    renders, board = product_check(archive, archived, predictions, tables[LOOK], output)
    json_to(output / "results.json", {"protocol_sha256": digest(PROTOCOL), "look": metadata[LOOK],
                                      "observations": observations, "predictions": predictions, "matrices": diagnostics,
                                      "renders": renders, "panel_sha256": board, "model": CHECKPOINT,
                                      "baseline_model_identity": ARCHIVED_MODEL})
    print(json.dumps(diagnostics, sort_keys=True), flush=True)
    print(f"wall seconds: {monotonic() - start:.2f}", flush=True)
    if monotonic() - start > 240:
        raise TimeoutError("Exceeded the time budget; preserve the run and stop")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.output, args.reverse)
