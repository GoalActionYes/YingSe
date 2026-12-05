"""Isolate the influence of presentation borders on the frozen histograms."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
import torch

from probe_commons_authored_portrait_replay import regions
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_sage_gallery_colour_replay import CASES, checked_sources, scored
from probe_sage_native_grid_capacity import BASELINE_SHA
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, panel
from probe_warmth_development_workbench import research13
from reference_color_app.media import decode_image
from run_positional_warmth_trial import read_manifest, read_photo
from segment import Segmenter
from spatial_render import PreparedSpatial, finish_spatial
from training_checks import finite_output


PROTOCOL = Path(__file__).with_name("sage-white-border-statistics-protocol.md")
BUDGET_SECONDS = 360


def borders(rgb):
    _, width, _ = rgb.shape
    bright = rgb.min(axis=2)
    nonwhite_columns = np.flatnonzero((bright >= 248).mean(axis=0) < .98)
    if not len(nonwhite_columns):
        return 0, 0
    left, right = int(nonwhite_columns[0]), int(width-1-nonwhite_columns[-1])
    if not all(max(4, .02*width) <= length <= .14*width for length in (left, right)):
        return 0, 0
    if abs(left-right) > max(4, .015*width):
        return 0, 0
    inner_right = width-right
    interiors = (bright[:, left:left+8], bright[:, inner_right-8:inner_right])
    if any((band < 235).mean() < .60 for band in interiors):
        return 0, 0
    return left, right


def for_histogram(rgb):
    left, right = borders(rgb)
    return rgb[:, left:rgb.shape[1]-right] if left else rgb


def install_trial(engine):
    original_prepare = engine.prepare

    @torch.inference_mode()
    def prepare(target, reference):
        target_stats, reference_stats = map(for_histogram, (target, reference))
        if target_stats is target and reference_stats is reference:
            return original_prepare(target, reference)
        started = monotonic()
        api = engine.api
        content = engine.analysis(target)
        target_color = content if target_stats is target else engine.analysis(target_stats)
        ref_color = engine.analysis(reference_stats)
        histograms = [api["batch_histogram_1D"](api["srgb_to_ycbcr"](image))
                      for image in (target_color, ref_color)]
        lowres = api["TF"].resize(content, (64, 64), antialias=True)
        grid = api["lowpass"](engine.model.apply_grid(lowres, torch.cat(histograms, 1)))
        finite_output(grid, (1, 13, 8, 16, 16))
        torch.cuda.synchronize(engine.device)
        return PreparedSpatial(engine, grid.detach().clone(), dict(
            analysis_seconds=monotonic()-started, analysis_size=[256, 256],
            original_dimensions=[target.shape[1], target.shape[0]], checkpoint_sha256=engine.checkpoint_sha,
            statistics_target_dimensions=[target_stats.shape[1], target_stats.shape[0]],
            statistics_reference_dimensions=[reference_stats.shape[1], reference_stats.shape[0]]))

    engine.prepare = prepare


def synthetic_controls():
    plain = np.full((96, 104, 3), 85, np.uint8)
    solid = np.full_like(plain, 255)
    both = plain.copy()
    both[:, :8] = 255
    both[:, -8:] = 255
    single = both.copy()
    single[:, -8:] = 85
    uneven = both.copy()
    uneven[:, -14:] = 255
    narrow = plain.copy()
    narrow[:, 0] = narrow[:, -1] = 255
    soft = both.copy()
    soft[:, 8:16] = soft[:, -16:-8] = 246
    lawful = dict(plain=plain, solid_white=solid, single_edge=single, asymmetric=uneven, tiny=narrow, soft=soft)
    report = {}
    for name, sample in lawful.items():
        assert borders(sample) == (0, 0), name
        assert for_histogram(sample) is sample
        report[name] = [0, 0]
    assert borders(both) == (8, 8)
    np.testing.assert_array_equal(for_histogram(both), plain[:, 8:-8])
    report["symmetric_white_rails_and_same_pixel_white_wall_ambiguity"] = [8, 8]
    return report


def fixtures(base, source):
    paths = {case: tuple(source / f"{case}_{role}.jpg" for role in ("content", "reference")) for case in CASES}
    mit = read_manifest()["families"]["mit"]
    target = mit["target"]["photos"]["off"]
    for condition in ("base", "captured"):
        reference = mit["reference"][condition]
        for spec in (target, reference):
            rgb = read_photo(base, spec, "mit")
            if borders(rgb) != (0, 0):
                raise ValueError("A known wall negative was accepted")
        paths[f"wall-{condition}"] = (base / target["path"], base / reference["path"])
    return paths


def export(server, images, out, order, trial, started):
    result = {}
    for case in order:
        if monotonic()-started > BUDGET_SECONDS:
            raise TimeoutError("Border statistics budget")
        target, reference = images[case]
        target_id, reference_id = (request(server, "/api/media", path.read_bytes(), path.name)["id"]
                                   for path in (target, reference))
        destination = out / case
        destination.mkdir(exist_ok=True)
        label = "candidate" if trial else "original"
        actual, checksum = actual_png(server, target_id, reference_id, destination / f"{label}.png")
        original = decode_image(target)
        np.testing.assert_equal(actual.shape, original.shape)
        row = dict(sha256=checksum, shape=list(actual.shape))
        if trial:
            identity, identity_hash = actual_png(server, target_id, target_id, destination / "identity.png")
            np.testing.assert_array_equal(original, identity)
            row["identity_sha256"] = identity_hash
        result[case] = row
        print(label, case, flush=True)
    return result


def evaluate(source, prior, out, images, archived, original_walls, exports):
    results = {}
    segmenter = Segmenter()
    try:
        for case in sorted(images):
            target, reference = (decode_image(p) for p in images[case])
            left, right = borders(target)
            ref_borders = borders(reference)
            record = exports[case]
            directory = out / case
            candidate = checked_rgb(directory / "candidate.png", record["sha256"])
            ordinary = (checked_rgb(prior / case / "13-export.png", archived[case]["baseline"]["13"]["export"])
                        if case in CASES
                        else checked_rgb(directory / "original.png", original_walls[case]["sha256"]))
            changed = np.abs(ordinary.astype(np.int16)-candidate)
            active = bool(left or ref_borders[0])
            if not active:
                np.testing.assert_array_equal(ordinary, candidate)
            row = dict(target_border=[left, right], reference_border=list(ref_borders), trial=record,
                       changed_pixels=int((changed != 0).any(-1).sum()), change_mae=float(changed.mean()),
                       active=active, diagnostic_pass=False)
            if case in CASES and archived[case]["aligned"]:
                looks = regions(segmenter, target)
                masks = {name: looks[name] for name in ("whole", "face", "pale")}
                if left:
                    content = np.ones(target.shape[:2], dtype=np.bool_)
                    content[:, :left] = content[:, -right:] = False
                    masks["content"] = content
                desired = finish_spatial(target, decode_image(source / f"{case}_result.jpg"), STRENGTH)
                comparison = {name: scored(frame, target, desired, masks) for name, frame in
                              (("ordinary", ordinary), ("candidate", candidate))}
                previous, current = (comparison[label]["regions"] for label in ("ordinary", "candidate"))
                changes = {name: previous[name]["mae"]-item["mae"] for name, item in current.items()
                           if item["available"]}
                joint = (active and all(changes.get(name, -1) >= .5 for name in ("face", "pale"))
                         and all(amount >= -1 for amount in changes.values()))
                row.update(comparison=comparison, reduction_mae=changes, diagnostic_pass=bool(joint))
                if active:
                    row["board_sha256"] = panel(directory / "compare.png", {case: {
                        "target": target, "reference": reference, "ordinary 13": ordinary,
                        "statistics trial": candidate, "published 80 pct": desired}})
            if case in original_walls:
                row["original_wall_sha256"] = original_walls[case]["sha256"]
            results[case] = row
    finally:
        segmenter.close()
    return results


def run(base, source, prior, out, reverse):
    started = monotonic()
    original = checked_json(prior / "results.json", BASELINE_SHA)
    source_index = checked_sources(source)
    if source_index != original["sources"] or original["strength"] != STRENGTH:
        raise ValueError("Changed source identities or strength")
    torch.set_num_threads(4)
    checks = synthetic_controls()
    images = fixtures(base, source)
    order = sorted(images, reverse=reverse)
    out.mkdir()
    with serving(research13(out / "original-data")) as server:
        walls = export(server, images, out, [name for name in order if name.startswith("wall-")], False, started)
    with serving(research13(out / "candidate-data")) as server:
        install_trial(server.store.engine)
        grades = export(server, images, out, order, True, started)
    cases = evaluate(source, prior, out, images, original["cases"], walls, grades)
    accepted = sum(row["diagnostic_pass"] for row in cases.values())
    report = dict(previous=BASELINE_SHA, probe=digest(Path(__file__)), protocol=digest(PROTOCOL),
                  checkpoint=CHECKPOINT, strength=STRENGTH, synthetic=checks, cases=cases,
                  active=sum(row["active"] for row in cases.values()), accepted=accepted,
                  joint_pass_count=sum(row.get("comparison", {}).get("candidate", {}).get("joint", False)
                                       for row in cases.values()))
    json_to(out / "results.json", report)
    seconds = monotonic()-started
    if seconds > BUDGET_SECONDS:
        raise TimeoutError("Border statistics budget")
    print({"active": report["active"], "accepted": accepted, "seconds": seconds}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "source", "prior", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(**vars(args))
