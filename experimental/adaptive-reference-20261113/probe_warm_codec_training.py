"""Fit small, matched warm-edit readouts with and without JPEG augmentation."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_ai_flash_face_replay import LIGHTING_RESULT, load_lights
from probe_ai_flash_depth_replay import EXPORT_SHA
from probe_centered_chroma_quantiles import INPUT_HASH, render
from probe_fuji_classic_chrome import areas
from probe_global_warm_light_look_overlap import ROLES
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_reference_channel_noise import detail_statistic, linear
from probe_reference_local_contrast import scalar_checks
from probe_shared_warm_look_shading_bend import LOOK, measure
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, research13, stable
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("warm-codec-training-protocol.md")
UW_RESULT = "962caa3cb2801bb0a0ebcd0a293590834af6736706d6f216d0853f8640c45937"
FAMILIES = ("mit", "gros", "ambient")
ENCODINGS = ("png", "jpeg")
MODELS = ("png_training", "jpeg_training")
TARGET = "0480"
LUMA = np.array([.2126, .7152, .0722], dtype=np.float64)


def write_json(path, report):
    path.write_bytes((json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode())


def jpeg(photo):
    result = BytesIO()
    Image.fromarray(photo).save(result, format="JPEG", quality=85, subsampling=2)
    return result.getvalue()


def describe(photo):
    display = photo / 255.
    color = (display @ LUMA, display[..., 0] - display[..., 2],
             display[..., 1] - (display[..., 0] + display[..., 2]) / 2)
    quantiles = [value for plane in color for value in np.quantile(plane, (.25, .50, .75))]
    detail = detail_statistic(linear(photo))["features"]
    quantiles.extend((detail[0] if detail is not None else 0., float(detail is None)))
    return [float(value) for value in quantiles]


def reference_groups(base, table):
    old = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(old / "inputs.json", INPUT_HASH)
    groups = {}
    for family in ("mit", "gros"):
        raw = {role: checked_rgb(old / "inputs" / family / "png" / f"{role}.png",
                                 inputs[family]["png"][role]["input"]) for role in ROLES}
        groups[family] = (family, raw)
    for scene, source in sorted(load_lights(base).items()):
        raw = {f"{light}-{state}": frame if state == "off" else apply_table(frame, table)
               for light, frame in (("base", source["studio"]), ("captured", source["ambient"]))
               for state in ("off", "on")}
        groups[f"ambient-{scene}"] = ("ambient", raw)
    uw = base / "uw-screen-light-control-v1"
    registered = checked_json(uw / "results.json", UW_RESULT)
    for name, record in registered["sources"].items():
        raw = {role: checked_rgb(uw / name / f"{role}.png", record["reference_png"][role]) for role in ROLES}
        for light in ("base", "captured"):
            np.testing.assert_array_equal(raw[f"{light}-on"], apply_table(raw[f"{light}-off"], table))
        groups[f"uw-{name}"] = ("uw", raw)
    if len(groups) != 7:
        raise ValueError("Changed registered source groups")
    return groups


def prepare(base, out):
    start = monotonic()
    tables, look_ids, _ = read_tables(base / "openstill-look-intake-source")
    groups = reference_groups(base, tables[LOOK])
    refs = {}
    out.mkdir()
    portrait = base / "ai-flash-portrait-a"
    original_id = checked_json(portrait / "exports.json", EXPORT_SHA)["13"]["targets"][TARGET]
    original = checked_rgb(portrait / "inputs" / f"{TARGET}-off.png", original_id)
    original_file = out / "target.png"
    target = Picture(original_file, save(original_file, original))
    for group, (family, photos) in sorted(groups.items()):
        refs[group] = {"family": family, "states": {}}
        folder = out / "references" / group
        folder.mkdir(parents=True)
        for encoding in ENCODINGS:
            rows = {}
            for role in ROLES:
                path = folder / f"{role}.{encoding}"
                if encoding == "jpeg":
                    path.write_bytes(jpeg(photos[role]))
                else:
                    save(path, photos[role])
                identity = digest(path)
                decoded = checked_rgb(path, identity)
                rows[role] = {"file": path.relative_to(out).as_posix(), "sha256": identity, "features": describe(decoded)}
            refs[group]["states"][encoding] = rows
    write_json(out / "inputs.json", {"target": target.sha256, "target_file": "target.png",
                                    "source_target_sha256": original_id, "look": look_ids[LOOK], "references": refs,
                                    "uw_reference_manifest": UW_RESULT, "ambient_reference_manifest": LIGHTING_RESULT,
                                    "protocol": digest(PROTOCOL)})
    cases = {f"{group}/{encoding}": Case(target, {role: Picture(out / info["file"], info["sha256"])
                                                  for role, info in rows.items()}, {})
             for group, record in refs.items() for encoding, rows in record["states"].items()}
    baseline = {}
    for name, factory in (("1.3", stable), ("13", research13)):
        root = out / name
        root.mkdir()
        with serving(factory(root)) as server:
            baseline[name] = export_cases(server, root, cases)
    write_json(out / "exports.json", baseline)
    print("prepared", len(cases) * len(ROLES), "references per workbench", f"{monotonic() - start:.2f}s", flush=True)


def fit_models(data, excluded):
    members = {family: [row for row in data.values() if row["family"] == family]
               for family in FAMILIES if family != excluded}
    photographs = [row for rows in members.values() for row in rows]
    uncompressed = np.array([item["features"] for group in photographs for item in group["states"]["png"].values()])
    weights = np.repeat([1. / (len(members[row["family"]]) * len(ROLES)) for row in photographs], len(ROLES))
    means = np.average(uncompressed, axis=0, weights=weights)
    spread = np.maximum(np.sqrt(np.average(np.square(uncompressed - means), axis=0, weights=weights)), .02)
    arms = {}
    for name in MODELS:
        views = ENCODINGS if name == "jpeg_training" else ("png",)
        x, y, w = [], [], []
        for group in photographs:
            for encoding in views:
                for role, row in sorted(group["states"][encoding].items()):
                    x.append(row["features"])
                    y.append(1. if role.endswith("-on") else -1.)
                    w.append(1. / (len(members[group["family"]]) * len(views) * len(ROLES)))
        x = (np.array(x) - means) / spread
        design = np.c_[np.ones(x.shape[0]), x]
        weight = np.asarray(w)
        penalty = np.diag(np.r_[0., np.ones(x.shape[1])])
        coefficients = np.linalg.solve(design.T @ (weight[:, None] * design) + penalty,
                                       design.T @ (weight * np.asarray(y)))
        if not np.isfinite(coefficients).all():
            raise ValueError("Nonfinite warm readout")
        arms[name] = {"training_views": len(x), "coefficients": coefficients.tolist()}
    return {"excluded_family": excluded, "fit_families": tuple(members),
            "mean": means.tolist(), "scale": spread.tolist(), "arms": arms}


def predict(features, model, arm):
    normalized = (np.asarray(features) - model["mean"]) / model["scale"]
    score = float(np.r_[1., normalized] @ model["arms"][arm]["coefficients"])
    return score, "on" if score >= 0 else "off"


def results(base, frozen, out, reverse):
    start = monotonic()
    manifest = json.loads((frozen / "inputs.json").read_bytes())
    baseline = json.loads((frozen / "exports.json").read_bytes())
    data = manifest["references"]
    original = checked_rgb(frozen / manifest["target_file"], manifest["target"])
    tables, look_ids, _ = read_tables(base / "openstill-look-intake-source")
    if look_ids[LOOK] != manifest["look"] or digest(PROTOCOL) != manifest["protocol"]:
        raise ValueError("Changed look or protocol")
    table = tables[LOOK]
    wanted = apply_table(original, table)
    models = {family: fit_models(data, family) for family in (*FAMILIES, "uw")}
    out.mkdir()
    predictions, files, routes = {}, {}, {}
    for group, entry in sorted(data.items(), reverse=reverse):
        for encoding in ENCODINGS:
            case = f"{group}/{encoding}"
            folder = out / case
            folder.mkdir(parents=True)
            model = models[entry["family"]]
            references = entry["states"][encoding]
            predictions[case], files[case], routes[case] = {}, {}, {}
            for arm in MODELS:
                predictions[case][arm], files[case][arm] = {}, {}
                for role, reference in sorted(references.items()):
                    photo = checked_rgb(frozen / reference["file"], reference["sha256"])
                    score, state = predict(reference["features"], model, arm)
                    result = render(photo, original, wanted, state, original)
                    predictions[case][arm][role] = {"score": score, "state": state,
                                                     "correct": state == role.rsplit("-", 1)[1]}
                    files[case][arm][role] = save(folder / f"{arm}-{role}.png", result)
                same = render(original, original, wanted, "on", original)
                np.testing.assert_array_equal(same, original)
                files[case][arm]["same"] = save(folder / f"{arm}-same.png", same)
            for mode, receipt in baseline.items():
                same = read_export(frozen / mode / f"identity-{manifest['target']}.png",
                                   receipt["identities"][manifest["target"]], original.shape)
                np.testing.assert_array_equal(same, original)
                for role, row in receipt["outputs"][case].items():
                    if row["reference"] != references[role]["sha256"] or receipt["targets"][case] != manifest["target"]:
                        raise ValueError(f"Unexpected source identity in {case} {mode}")
                routes[case][mode] = receipt["outputs"][case]
    write_json(out / "predictions.json", {"models": models, "decisions": predictions})
    write_json(out / "renders.json", files)
    masks = areas(original, "portrait")
    if min(int(mask.sum()) for mask in masks.values()) < 128:
        raise ValueError("Missing held target measurements")
    cases = {}
    for case, decision in sorted(predictions.items()):
        folder = out / case
        old = {mode: {role: read_export(frozen / mode / "cases" / case / f"{role}.png",
                                        row["output"], original.shape) for role, row in rows.items()}
               for mode, rows in routes[case].items()}
        old["half"] = {role: finish_spatial(original, frame, .5) for role, frame in old["13"].items()}
        candidate = {arm: {role: read_export(folder / f"{arm}-{role}.png", files[case][arm][role], original.shape)
                           for role in ROLES} for arm in MODELS}
        for arm in MODELS:
            same = read_export(folder / f"{arm}-same.png", files[case][arm]["same"], original.shape)
            np.testing.assert_array_equal(same, original)
        stack = {**old, **candidate}
        scores = {arm: measure(original, wanted, values, masks) for arm, values in stack.items()}
        previous = scalar_checks(scores["13"])
        lost = {arm: [key for key, value in scalar_checks(scores[arm]).items() if previous[key] and not value]
                for arm in MODELS}
        group, encoding = case.split("/")
        originals = data[group]["states"][encoding]
        panel_inputs = {role: {"reference": checked_rgb(frozen / row["file"], row["sha256"]), "original": original,
                               "13": old["13"][role], "PNG fit": candidate["png_training"][role],
                               "JPEG-augmented fit": candidate["jpeg_training"][role]}
                        for role, row in originals.items()}
        board = panel(folder / "compare.png", {"target endpoints": {"original": original, "expected warm": wanted},
                                               **panel_inputs})
        cases[case] = {"family": data[group]["family"], "scores": scores, "lost": lost,
                       "board_sha256": board, "correct": {arm: sum(item["correct"] for item in rows.values())
                                                         for arm, rows in decision.items()}}
    if monotonic() - start > 180:
        raise TimeoutError("Fixed fit and scoring budget exceeded")
    by_family = {}
    for family in (*FAMILIES, "uw"):
        split = {}
        for codec in ENCODINGS:
            names = [case for case, row in cases.items() if row["family"] == family and case.endswith("/" + codec)]
            split[codec] = {arm: {state: [sum(item["correct"] for case in names
                                              for key, item in predictions[case][arm].items() if key.endswith("-" + state)),
                                          2 * len(names)]
                                  for state in ("off", "on")} for arm in MODELS}
        by_family[family] = split
    complete = {arm: sum(row["scores"][arm]["exact_gate"] for row in cases.values())
                for arm in ("1.3", "13", "half", *MODELS)}
    losses = {arm: sum(len(row["lost"][arm]) for row in cases.values()) for arm in MODELS}
    totals = {codec: {arm: sum(row["correct"][arm] for case, row in cases.items() if case.endswith("/" + codec))
                      for arm in MODELS} for codec in ENCODINGS}
    lost_png = sorted(f"{case}/{state}" for case, rows in predictions.items() if case.endswith("/png")
                      for state, old in rows["png_training"].items()
                      if old["correct"] and not rows["jpeg_training"][state]["correct"])
    support = all(4 * hits >= 3 * n for row in by_family.values()
                  for hits, n in row["jpeg"]["jpeg_training"].values())
    advance = (support and not lost_png and totals["jpeg"]["jpeg_training"] - totals["jpeg"]["png_training"] >= 4
               and complete["jpeg_training"] == len(cases))
    write_json(out / "results.json", {"driver": digest(Path(__file__)), "protocol": digest(PROTOCOL),
                                    "baseline_receipt": digest(frozen / "exports.json"), "input_sha256": digest(frozen / "inputs.json"),
                                    "look": manifest["look"], "target": manifest["target"], "by_family": by_family,
                                    "totals": totals, "complete": complete, "losses": losses, "lost_png": lost_png,
                                    "advance": advance, "cases": cases, "models": models})
    print(totals, complete, "advance", advance, f"{monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    p = commands.add_parser("results")
    p.add_argument("base", type=Path)
    p.add_argument("frozen", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--reverse", action="store_true")
    args = vars(parser.parse_args())
    command = args.pop("command")
    (prepare if command == "prepare" else results)(**args)
