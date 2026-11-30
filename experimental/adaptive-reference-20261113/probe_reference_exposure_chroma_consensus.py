"""Compare fixed-reference exposure variants while preserving output luma."""
from argparse import ArgumentParser
from pathlib import Path
from shutil import copyfile
from time import monotonic

import numpy as np
import torch

from probe_dast_radiometric_control import linear, srgb
from probe_sparks_shared_chroma import LUMA, chroma, render
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, digest, json_to, save
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, input_cases, read_export, read_manifest, score_cases,
)
from spatial_render import SpatialEngine, finish_spatial


ARCHIVE = "warmth-development-workbench-b"
BASELINE_SHA = "c8ca2e1a495337b5f93348d99e889548fa5731ddc29c3f517d042c4f7c830dea"
EXPOSURES = {"half-stop": 2 ** -.5, "one-stop": .5}
BUDGET = 300


def grade(engine, target, reference):
    return finish_spatial(target, engine.prepare(target, reference).apply(target), STRENGTH)


def rms(array):
    return float(np.sqrt(np.square(array).mean()))


def combine(target, baseline, variants):
    luma = baseline @ LUMA
    original_chroma = chroma(target, target @ LUMA)
    base_chroma = chroma(baseline, luma)
    sampled = [chroma(variant, variant @ LUMA) for variant in variants]
    consensus = np.median(np.stack([base_chroma, *sampled]), axis=0)
    candidate, candidate_limit = render(consensus, luma)
    baseline_rms = rms(base_chroma - original_chroma)
    candidate_rms = rms(chroma(candidate, candidate @ LUMA) - original_chroma)
    factor = min(1., candidate_rms / baseline_rms) if baseline_rms else 0.
    control, control_limit = render(original_chroma + factor * (base_chroma - original_chroma), luma)
    output = {"consensus": candidate, "matched_chroma": control}
    diagnostics = {
        "variant_chroma_mae": [float(np.abs(values - base_chroma).mean()) for values in sampled],
        "candidate_change_rgb8": float(np.abs(np.subtract(candidate, baseline, dtype=np.int16)).mean()),
        "luma_max_error": {name: float(np.abs(image @ LUMA - luma).max()) for name, image in output.items()},
        "chroma_rms": {"13": baseline_rms, "consensus": candidate_rms,
                       "matched_chroma": rms(chroma(control, control @ LUMA) - original_chroma)},
        "gamut_limited_fraction": {"consensus": candidate_limit, "matched_chroma": control_limit},
        "matched_chroma_factor": factor,
    }
    if max(diagnostics["luma_max_error"].values()) > .50001:
        raise ValueError("Unexpected luma change")
    return output, diagnostics


def candidate_grade(engine, target, reference, baseline):
    if np.array_equal(target, reference):
        return {"consensus": target.copy(), "matched_chroma": target.copy()}, {}, {}
    reference_linear = linear(reference)
    variants = {}
    for setting, factor in EXPOSURES.items():
        exposure = np.rint(srgb(reference_linear * factor)).astype(np.uint8)
        if (exposure > reference).any():
            raise ValueError("Reference exposure adjustment increased a channel")
        variants[setting] = grade(engine, target, exposure)
    frames, measurement = combine(target, baseline, list(variants.values()))
    return frames, measurement, variants


def run(base, out):
    began = monotonic()
    torch.set_num_threads(4)
    baseline_root = base / ARCHIVE
    frozen = checked_json(baseline_root / "exports.json", BASELINE_SHA)["13"]
    archives = {key: (base / folder, checked_json(base / folder / "results.json", checksum))
                for key, (folder, checksum) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT or STRENGTH != .8:
        raise ValueError("Unexpected baseline model or strength")

    out.mkdir()
    modes = ("13", "consensus", "matched_chroma")
    receipts = {name: {"targets": {}, "identities": {}, "outputs": {}} for name in modes}
    diagnostics = {}
    same_check = {}
    recomputed = {suite: 0 for suite in CASE_COUNTS}
    for tag, case in cases.items():
        if monotonic() - began > BUDGET:
            raise TimeoutError("Exceeded five-minute render budget")
        suite = tag.split("/")[0]
        picture = case.target
        target = checked_rgb(picture.path, picture.sha256)
        identity_name = f"identity-{picture.sha256}.png"
        previous = frozen["identities"][picture.sha256]
        if not np.array_equal(read_export(baseline_root/"13"/identity_name, previous, target.shape), target):
            raise ValueError("Historical identity path changed")
        if picture.sha256 not in same_check:
            unchanged, _, _ = candidate_grade(engine, target, target, target)
            same_check[picture.sha256] = all(np.array_equal(image, target) for image in unchanged.values())
            if not same_check[picture.sha256]:
                raise ValueError("Same image changed")
        for name, receipt in receipts.items():
            folder = out / name / "cases" / tag
            folder.mkdir(parents=True)
            receipt["targets"][tag] = picture.sha256
            receipt["outputs"][tag] = {}
            if picture.sha256 not in receipt["identities"]:
                receipt["identities"][picture.sha256] = save(out/name/identity_name, unchanged[name] if name != "13" else target)

        diagnostics[tag] = {}
        comparisons = out / "exposure-variants" / tag
        comparisons.mkdir(parents=True)
        for role, member in case.references.items():
            if frozen["targets"][tag] != picture.sha256 or frozen["outputs"][tag][role]["reference"] != member.sha256:
                raise ValueError("Unexpected archived pair identity")
            reference = checked_rgb(member.path, member.sha256)
            source = baseline_root/"13"/"cases"/tag/f"{role}.png"
            old_identity = frozen["outputs"][tag][role]["output"]
            baseline = read_export(source, old_identity, target.shape)
            if recomputed[suite] < 2:
                if not np.array_equal(grade(engine, target, reference), baseline):
                    raise ValueError(f"Direct render did not match the workbench: {tag}/{role}")
                recomputed[suite] += 1
            alternatives, measurement, variants = candidate_grade(engine, target, reference, baseline)
            variant_hashes = {setting: save(comparisons / f"{role}-{setting}.png", image)
                              for setting, image in variants.items()}
            diagnostics[tag][role] = dict(measurement, variants=variant_hashes)
            archived = out / "13" / "cases" / tag / f"{role}.png"
            copyfile(source, archived)
            outputs = {"13": old_identity}
            outputs.update({name: save(out / name / "cases" / tag / f"{role}.png", pixels)
                            for name, pixels in alternatives.items()})
            for name, identity in outputs.items():
                receipts[name]["outputs"][tag][role] = dict(reference=member.sha256, output=identity,
                                                               shape=target.shape)
        print(tag, flush=True)

    json_to(out/"exports.json", receipts)
    results, changes = score_cases(base, out, cases, archives, manifest, receipts)
    known_film = {}
    film_root, film = archives["film"]
    for subject in ("01", "02", "03"):
        tag = next(name for name in sorted(film["cases"]) if name.startswith(subject + "-from-"))
        expected = checked_rgb(film_root/f"{tag}-expected.png", film["cases"][tag]["expected_sha"])
        rebuilt, proof = combine(expected, expected, [expected, expected])
        known_film[tag] = all(np.array_equal(image, expected) for image in rebuilt.values())
        if not known_film[tag]:
            raise ValueError("Equal-chroma Film B control changed")
    if monotonic() - began > BUDGET:
        raise TimeoutError("Exceeded five-minute render and score budget")
    document = Path(__file__)
    summary = {name: {suite: sum(row["passes"][name] for tag,row in results.items() if tag.startswith(suite+"/"))
                      for suite in CASE_COUNTS} for name in modes}
    json_to(out/"results.json", dict(
        checkpoint=CHECKPOINT, protocol=digest(document.with_name("reference-exposure-chroma-consensus-protocol.md")),
        script=digest(document), baseline_receipt=BASELINE_SHA, output_receipt=digest(out/"exports.json"),
        direct_baseline_recomputes=recomputed, exposure_gains=EXPOSURES, same_image_controls=same_check,
        equal_film_controls=known_film,
        case_counts=CASE_COUNTS, complete_passes=summary, cases=results, changes=changes, diagnostics=diagnostics,
    ))
    print(summary, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(**vars(args))
