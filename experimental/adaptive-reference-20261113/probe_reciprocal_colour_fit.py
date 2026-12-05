"""Check whether the 13 workbench's reversed grade provides a useful color direction."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.spatial import cKDTree
import torch

from probe_reference_class_ablation import (
    CHANNELS, CHECKPOINT, actual_png, captures, checked_json, checked_rgb, digest, evaluate,
    json_to, panel, read_manifest, research13, save, score, serving, suite_checks, upload,
)
from probe_reference_person_background import protective_errors
from probe_warmth_development_workbench import STRENGTH

ARMS = ("13", "reciprocal", "equal_rms")
SECONDS = 360
PROTOCOL = Path(__file__).with_name("reciprocal-colour-fit-protocol.md")


def quantize(values):
    return np.rint(np.clip(values, 0, 255)).astype(np.uint8)


def rms(delta):
    return float(np.sqrt(np.mean(np.square(delta.astype(float)))))


def reverse_mapping(source, rendered):
    if source.shape != rendered.shape:
        raise ValueError("Reverse PNG changed the original reference shape")
    height, width = source.shape[:2]
    y, x = np.ogrid[:height, :width]
    fold = ((y // 16 + x // 16) % 2 == 0)
    usable = np.all((source >= 4) & (source <= 251) & (rendered >= 4) & (rendered <= 251), axis=2)
    learn = np.flatnonzero(usable & fold)
    test = usable & ~fold
    checks = {"training_pixels": len(learn), "validation_pixels": int(test.sum())}
    if len(learn) < 512 or checks["validation_pixels"] < 256:
        return None, checks | {"exit": "too_few_unclipped_pixels"}
    if len(learn) > 131072:
        learn = learn[(np.arange(131072) * len(learn)) // 131072]
    samples = source.reshape((-1, 3))[learn]
    x = samples.astype(float) / 255
    y = rendered.reshape((-1, 3))[learn].astype(float) / 255
    origin = x.mean(axis=0)
    center = x - origin
    ridge = .0001 * np.eye(3)
    slope = np.linalg.solve(center.T @ center / len(x) + ridge,
                            center.T @ (y - y.mean(axis=0)) / len(x) + ridge)
    shift = y.mean(axis=0) - origin @ slope
    error = float(np.abs(source[test] @ slope + shift * 255 - rendered[test]).mean())
    full = np.eye(3) + (slope - np.eye(3)) / STRENGTH
    singular = np.linalg.svd(full, compute_uv=False)
    determinant = float(np.linalg.det(full))
    checks |= {"fit_pixels": len(samples), "heldout_mae_rgb8": error, "slope_80": slope.tolist(),
               "shift_80": shift.tolist(), "singular_values_full": singular.tolist(), "full_determinant": determinant}
    if error > 3:
        return None, checks | {"exit": "reference_fit_over_3_rgb8"}
    if singular.min() < .25 or singular.max() > 4 or determinant <= 0:
        return None, checks | {"exit": "inverse_condition"}
    palette = np.unique(np.rint(samples.astype(float) / 4).astype(np.uint8), axis=0).astype(float) * 4
    return (np.linalg.inv(full), shift / STRENGTH, palette), checks | {"exit": "accepted"}


def render(target, baseline, mapping):
    if mapping is None:
        return baseline.copy(), baseline.copy(), {"active_fraction": 0., "equal_scale": 1.}
    inverse, offset, palette = mapping
    reverse_guess = (target / 255. - offset) @ inverse
    valid = ((reverse_guess >= 0) & (reverse_guess <= 1)).all(axis=2)
    weights = np.zeros(target.shape[:2])
    distance, _ = cKDTree(palette).query(reverse_guess[valid] * 255., distance_upper_bound=16.)
    weights[valid] = np.maximum(1. - distance / 16., 0.)
    graded = target + STRENGTH * (reverse_guess * 255. - target)
    mixed = baseline + .5 * weights[..., None] * (graded - baseline)
    original_delta = baseline.astype(float) - target
    amplitude = rms(original_delta)
    equal_scale = rms(mixed - target) / amplitude if amplitude else 1.
    candidate = quantize(mixed)
    equal = quantize(target + equal_scale * original_delta)
    np.testing.assert_array_equal(candidate[weights == 0], baseline[weights == 0])
    return candidate, equal, {
        "active_fraction": float((weights > 0).mean()),
        "mean_weight": float(weights.mean()),
        "equal_scale": equal_scale,
        "rms_rgb8": {name: rms(image.astype(float) - target)
                     for name, image in (("13", baseline), ("reciprocal", candidate), ("equal_rms", equal))},
    }


def predict(server, out, cases, reverse, started):
    records = {}
    for tag, (target, references, prior) in sorted(cases.items(), reverse=reverse):
        if monotonic() - started > SECONDS:
            break
        folder = out / tag
        folder.mkdir(parents=True)
        original = checked_rgb(target.path, target.sha256)
        target_id = upload(server, original)
        same, same_hash = actual_png(server, target_id, target_id, folder / "same.png")
        np.testing.assert_array_equal(same, original)
        record = dict(target=target.sha256, same=same_hash, roles={})
        records[tag] = record
        for role, reference in sorted(references.items(), reverse=reverse):
            if monotonic() - started > SECONDS:
                break
            role_dir = folder / role
            role_dir.mkdir()
            observed = checked_rgb(reference.path, reference.sha256)
            original_grade = checked_rgb(prior[role].path, prior[role].sha256)
            backward, backward_sha = actual_png(
                server, upload(server, observed), target_id, role_dir / "reverse.png",
            )
            mapping, checks = reverse_mapping(observed, backward)
            candidate, equal, measures = render(original, original_grade, mapping)
            files = {"13": original_grade, "reciprocal": candidate, "equal_rms": equal}
            record["roles"][role] = dict(
                reference=reference.sha256, expected_13=prior[role].sha256, reverse=backward_sha,
                png={arm: save(role_dir / f"{arm}.png", rgb) for arm, rgb in files.items()},
                fit=checks, correction=measures,
            )
            json_to(out / "predictions.json", records)
        print(tag, {role: item["fit"]["exit"] for role, item in record["roles"].items()}, flush=True)
    return records


def score_cases(base, out, cases, records, archives, manifest):
    all_scores = {}
    for tag, (target, references, _) in sorted(cases.items()):
        original = checked_rgb(target.path, target.sha256)
        roles = records.get(tag, {}).get("roles", {})
        if roles.keys() != references.keys():
            all_scores[tag] = {"missing": sorted(references.keys() - roles.keys())}
            continue
        folder = out / tag
        outputs = {arm: {key: checked_rgb(folder / key / f"{arm}.png", receipt["png"][arm])
                         for key, receipt in sorted(roles.items())} for arm in ARMS}
        for role, receipt in roles.items():
            observed = checked_rgb(references[role].path, references[role].sha256)
            backward = checked_rgb(folder / role / "reverse.png", receipt["reverse"])
            fitted, diagnostics = reverse_mapping(observed, backward)
            if diagnostics != receipt["fit"]:
                raise ValueError(f"Unable to reconstruct the reverse fit: {tag}, {role}")
            candidate, equal, metrics = render(original, outputs["13"][role], fitted)
            np.testing.assert_array_equal(candidate, outputs["reciprocal"][role])
            np.testing.assert_array_equal(equal, outputs["equal_rms"][role])
            if metrics != receipt["correction"]:
                raise ValueError(f"Unable to reconstruct the color correction: {tag}, {role}")
        suite, key = tag.split("/")
        if suite == "public":
            scores = {arm: score(key, original, frames["match"]) for arm, frames in outputs.items()}
            gates = {arm: {name: row[name] for name in ("effect", "preservation")}
                     for arm, row in scores.items()}
            expected = {}
        else:
            scores, wanted = evaluate(tag, base, original, outputs, manifest, archives)
            gates = {arm: {**suite_checks(suite, values),
                           **{f"{zone}/joint": row["passed"] for zone, row in values.items()}}
                     for arm, values in scores.items()}
            expected = {"expected": wanted}
        old = protective_errors(suite, scores["13"])
        new = protective_errors(suite, scores["reciprocal"])
        all_scores[tag] = dict(
            scores=scores,
            passed={arm: all(row.values()) for arm, row in gates.items()},
            lost=[item for item, passed in gates["13"].items() if passed and not gates["reciprocal"][item]],
            regressed={item: new[item] - previous for item, previous in old.items() if new[item] - previous > 1},
            comparison=panel(folder / "compare.png", {"input": {"original": original, **expected}, **outputs}),
        )
    complete = {name: [tag for tag, row in all_scores.items() if row.get("passed", {}).get(name)]
                for name in ARMS}
    novel = sorted(set(complete["reciprocal"]).difference(complete["13"], complete["equal_rms"]))
    no_regressions = all(not row.get("lost") and not row.get("regressed") for row in all_scores.values())
    return all_scores, complete, bool(novel) and no_regressions and all("missing" not in row for row in all_scores.values())


def run(base, out, reverse):
    started = monotonic()
    archives = {name: (base / folder, checked_json(base / folder / "results.json", sha))
                for name, (folder, sha) in CHANNELS.items()}
    manifest = read_manifest()
    cases = captures(base, archives, manifest)
    out.mkdir()
    torch.set_num_threads(4)
    with serving(research13(out / "session")) as server:
        records = predict(server, out, cases, reverse, started)
    scores, passes, advance = score_cases(base, out, cases, records, archives, manifest)
    json_to(out / "results.json", dict(
        checkpoint=CHECKPOINT, protocol=digest(PROTOCOL), driver=digest(Path(__file__)),
        predictions=digest(out / "predictions.json"), scores=scores, passes=passes, advance=advance,
    ))
    print(passes, "advance", advance, f"{monotonic() - started:.2f} s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    run(**vars(cli.parse_args()))
