"""Compare fixed principal-axis conventions on the ordinary two-image development suite."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from time import monotonic
from zipfile import ZipFile

import numpy as np

from probe_target_mirror_chroma import checked_rgb, digest, json_to, save
from probe_warmth_development_workbench import CHECKPOINT, STRENGTH
from spatial_render import finish_spatial
from verify_real_reference_regression import evaluate, fixtures


PROTOCOL = Path(__file__).with_name("colour-axis-matching-protocol.md")
WHEEL_SHA = "87b9d7ffea3ddffb20d57d0404906f6e822795f2178463730ef385351a23b05b"
BUDGET = 150


class SingularColourCovariance(ValueError):
    pass


def principal_axes(rgb):
    pixels = rgb.reshape(-1, 3).astype(np.float64)
    center = pixels.mean(axis=0)
    covariance = np.cov(pixels, rowvar=False)
    values, axes = np.linalg.eigh(covariance)
    if values[0] <= 0.:
        raise SingularColourCovariance("nonpositive colour variance")
    return pixels, center, covariance, values[::-1], axes[:, ::-1]


def render(source, reference, transfer):
    target, target_center, target_covariance, target_values, target_axes = principal_axes(source)
    _, reference_center, reference_covariance, reference_values, reference_axes = principal_axes(reference)
    signed_dots = np.sum(target_axes * reference_axes, axis=0)
    aligned_axes = reference_axes * np.where(signed_dots < 0., -1., 1.)
    transform = (aligned_axes * np.sqrt(reference_values / target_values)) @ target_axes.T
    aligned = (target - target_center) @ transform.T + reference_center
    aligned = np.rint(aligned.reshape(source.shape).clip(0, 255)).astype(np.uint8)
    native = transfer(source, reference)

    native_target_axes = np.linalg.eig(target_covariance)[1]
    native_reference_axes = np.linalg.eig(reference_covariance)[1]
    native_dots = np.sum(native_target_axes * native_reference_axes, axis=0)
    frames = {name: finish_spatial(source, frame, STRENGTH)
              for name, frame in (("pccm", native), ("aligned", aligned))}
    native_determinant = np.linalg.det(native_reference_axes @ native_target_axes.T)
    diagnostics = {
        "pccm_axis_dots_real": native_dots.real.tolist(),
        "pccm_axis_dots_imaginary": native_dots.imag.tolist(),
        "aligned_axis_dots": np.abs(signed_dots).tolist(),
        "pccm_axis_basis_determinant": [float(native_determinant.real), float(native_determinant.imag)],
        "aligned_transform_determinant_sign": int(np.sign(np.linalg.det(transform))),
        "alignment_output_mae": float(np.abs(frames["pccm"].astype(np.int16) - frames["aligned"]).mean()),
    }
    return frames, diagnostics


def controls(transfer):
    rng = np.random.default_rng(205)
    original = rng.integers(45, 190, (32, 32, 3), dtype=np.uint8)
    reference = (original.astype(np.int16) + (10, 0, -10)).astype(np.uint8)
    same, _ = render(original, original, transfer)
    shift, _ = render(original, reference, transfer)
    predicted = finish_spatial(original, reference, STRENGTH)
    for name in same:
        np.testing.assert_array_equal(same[name], original)
        np.testing.assert_array_equal(shift[name], predicted)
    return {"identity": True, "global_shift": [10, 0, -10], "both_arms_exact": True}


def predict(out, cases, transfer, started):
    arms = {name: {"outputs": {}, "identities": {}} for name in ("pccm", "aligned")}
    diagnostics = {}
    for item in cases:
        target = item.case.target
        rgb = checked_rgb(target.path, target.sha256)
        for name, arm in arms.items():
            arm["outputs"][item.name] = {}
            (out / name / "cases" / item.name).mkdir(parents=True)
        if target.sha256 not in arms["pccm"]["identities"]:
            same, _ = render(rgb, rgb, transfer)
            for name, frame in same.items():
                arms[name]["identities"][target.sha256] = save(out / name / f"identity-{target.sha256}.png", frame)

        diagnostics[item.name] = {}
        for role, picture in item.case.references.items():
            reference = checked_rgb(picture.path, picture.sha256)
            try:
                frames, proof = render(rgb, reference, transfer)
            except SingularColourCovariance as err:
                diagnostics[item.name][role] = {"missing": str(err)}
                continue
            diagnostics[item.name][role] = proof
            for name, frame in frames.items():
                item_dir = out / name / "cases" / item.name
                arms[name]["outputs"][item.name][role] = {"output": save(item_dir / f"{role}.png", frame)}
            if monotonic() - started > BUDGET:
                raise TimeoutError("Exceeded preregistered local compute budget")
        print(item.name, len(arms["pccm"]["outputs"][item.name]), flush=True)
    receipt = out / "predictions.json"
    data = json.dumps({"arms": arms, "axis_diagnostics": diagnostics}, indent=2, sort_keys=True, allow_nan=False)
    receipt.write_bytes((data + "\n").encode("utf-8"))
    return receipt


def assess(base, out, cases, receipt):
    arms = receipt["arms"]
    expected = {item.name: set(item.case.references) for item in cases}
    missing = [name for name, roles in expected.items() if set(arms["pccm"]["outputs"][name]) != roles]
    # The shared evaluator compares the two MIT target states together.
    if any(name.startswith("mit-") for name in missing):
        missing = sorted(set(missing) | {name for name in expected if name.startswith("mit-")})
    selected = tuple(item for item in cases if item.name not in missing)
    result = {}
    for name, data in arms.items():
        if not any(item.name.startswith("mit-") for item in selected):
            result[name] = {"complete_pass": False, "missing": missing, "room_comparison_missing": True}
            continue
        results, lamps = evaluate(base, out / name, selected, data, False)
        regressions = [
            {"case": case, "zone": zone, "check": check, **entry}
            for case, row in results.items()
            for zone, checks in row["changes_vs_13"].items()
            for check, entry in checks.items()
            if entry["lost_pass"] or (entry["mae_delta"] is not None and entry["mae_delta"] > 3.)
        ]
        lamp_pass = all(v <= 3. for region in lamps["candidate"].values() for v in region.values())
        notable_lamp_regressions = sum(
            v > baseline_drifts[role] + 3. or (baseline_drifts[role] <= 3. < v)
            for zone, baseline_drifts in lamps["13"].items()
            for role, v in lamps["candidate"][zone].items()
        )
        result[name] = {"cases": results, "mit_target_light_drift": lamps, "mit_target_light_passed": lamp_pass,
                        "missing": missing, "regressions_vs_13": regressions,
                        "notable_target_light_regressions": notable_lamp_regressions,
                        "complete_pass": not missing and lamp_pass and not regressions
                        and not notable_lamp_regressions and all(row["passed"] for row in results.values())}
    return result


def run(base, wheel, out, reverse):
    started = monotonic()
    if digest(wheel) != WHEEL_SHA:
        raise ValueError("Unexpected colortrans wheel")
    out.mkdir()
    # The wheel opens its version file with a filesystem path.
    runtime = out / "upstream"
    with ZipFile(wheel) as archive:
        archive.extractall(runtime)
    sys.path.insert(0, str(runtime.resolve()))
    import colortrans
    if Path(colortrans.__file__).resolve() != runtime.resolve() / "colortrans" / "__init__.py":
        raise ValueError("colortrans did not come from the pinned wheel")
    transfer = colortrans.transfer_pccm
    sanity = controls(transfer)
    cases = tuple(fixtures(base))
    receipt_path = predict(out, cases[::-1] if reverse else cases, transfer, started)
    receipt = json.loads(receipt_path.read_bytes())
    result = assess(base, out, cases, receipt)
    if monotonic() - started > BUDGET:
        raise TimeoutError("Exceeded preregistered local compute budget")
    json_to(out / "results.json", {"wheel_sha256": WHEEL_SHA, "baseline": CHECKPOINT, "strength": STRENGTH,
                                  "controls": sanity, "prediction_sha256": digest(receipt_path),
                                  "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
                                  "methods": result})
    for name, row in result.items():
        print(name, sum(case["passed"] for case in row.get("cases", {}).values()),
              "complete", row["complete_pass"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "wheel", "out"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
