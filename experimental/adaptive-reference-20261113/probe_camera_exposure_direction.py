"""Project a measured camera-exposure direction out of the frozen portrait readout."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_dast_exposure_response import load_inputs
from probe_paired_style_axis_control import CONTROL, PARENT, PARENT_DIR, look_at
from probe_paired_style_response import (
    EXPORTS, LABELS, REGIONS, author_sets, features, fit, grade, preview, put, read_photo,
    recode, selected_sources, training_set, transform,
)
from probe_reference_relative_cast import digest, json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop


AXIS = "8f82b2a9adb75e22441535fd6dca2fc7cc917a183e6e8a9f3aec584f0968589b"
INTAKE = "6658de64078a34c70b14e3117608a2c0d7857f3471e509a59721ceac524079a6"
ARMS = ("legacy", "camera", "shrink")
VIEWS = ("native", "jpeg92")
SECS = 300
HERE = Path(__file__).resolve().parent


def camera_pairs(base):
    dast = load_inputs(base / "dast-example-v1/example-data.zip")
    cases = {f"dast-{index+1}": (photos["nominal"], photos["ue1"])
             for index, (_, photos) in enumerate(dast)}
    root = base / "phone-exposure-bracket-source-checked"
    manifest = json_from(root/"intake.json", INTAKE)["scenes"]
    phones = {}
    for scene in ("Scene-01", "Scene-02"):
        items = []
        for index, speed in ((15, 48), (16, 60)):
            path = root/scene/f"{index}.jpg"
            proof = manifest[scene]["frames"][str(index)]
            if digest(path) != proof["sha256"] or proof["metadata"]["shutter"] != 1/speed:
                raise ValueError("Unexpected phone exposure file")
            with Image.open(path) as f:
                items.append(np.array(ImageOps.exif_transpose(f).convert("RGB")))
        phones[scene] = tuple(items)
    return {"dast": cases, "phone": phones}


def read_sets(base):
    known = selected_sources(base)
    photos = {}
    for name in ("clemons09", "clemons10"):
        photos[name] = {key: {role: read_photo(*value) for role, value in row.items()}
                        for key, row in known[name].items()}
    gros = {}
    for group in ("gros2", "gros3", "gros4"):
        for light, given in known[group].items():
            photo = read_photo(*given["off"])
            gros[f"{group}-{light}"] = {
                "off": photo, "on": transform(photo, (.1, 0.)), "dark": transform(photo, (0., -.14)),
            }
    photos["gros"] = gros
    authors = {kind: {role: read_photo(*item) for role, item in cases.items()}
               for kind, cases in author_sets(base, known["mairi"]["author_choice"]).items()}
    return photos, authors


def vector(image, center, std, codec="native"):
    small = preview(image)
    xy = features(small if codec == "native" else recode(small))
    return None if xy is None else (xy-center)/std


def camera_direction(pairs, center, std):
    additions, detail = [], {}
    for name, source in pairs.items():
        detail[name] = {}
        for key, (normal, dim) in source.items():
            a, b = [vector(img, center, std) for img in (normal, dim)]
            if a is None or b is None:
                raise ValueError(f"Camera training pair has insufficient feature support: {key}")
            difference = b-a
            norm = np.linalg.norm(difference)
            if not norm > 1e-8:
                raise ValueError(f"Camera training pair has no feature variation: {key}")
            normalized = difference / norm
            additions.append(normalized/np.sqrt(len(source)))
            detail[name][key] = dict(normal=a.tolist(), dim=b.tolist(), norm=float(norm))
    _, singular, axes = np.linalg.svd(np.stack(additions), full_matrices=False)
    axis = axes[0]
    axis *= np.sign(axis[np.argmax(np.abs(axis))])
    return axis, dict(pairs=detail, direction=axis.tolist(), spectral_fraction=float(singular[0]**2/sum(singular**2)))


def alternatives(before, direction):
    after = before.copy()
    after[:, 1] -= np.dot(before[:, 1], direction) * direction
    shrink = before.copy()
    shrink[:, 1] *= np.linalg.norm(after[:, 1]) / np.linalg.norm(before[:, 1])
    return dict(zip(ARMS, (before, after, shrink), strict=True))


def responses(value, weights):
    limit = LABELS.max(axis=0)
    return {arm: None if value is None else np.clip(value@coef, -limit, limit).tolist()
            for arm, coef in weights.items()}


def archive_checks(sources, center, std, weights):
    report = {}
    def record(image, codec):
        return responses(vector(image, center, std, codec), weights)
    for codec in VIEWS:
        table = {}
        for key, (normal, dim) in sources.items():
            frames = {
                "normal": normal, "camera_dim": dim,
                "digital_dark": transform(normal, (0., -.14)),
                "digital_bright": transform(normal, (0., .14)),
            }
            table[key] = {role: record(img, codec) for role, img in frames.items()}
        report[codec] = table
    return report


def camera_gates(table):
    variants = {}
    for arm in ARMS:
        good = {}
        for mode, cases in table.items():
            shifts, gaps, calibrated, old = [], {}, [], []
            for name, row in cases.items():
                clean, dark, low, high = [row[role][arm] for role in
                                           ("normal", "camera_dim", "digital_dark", "digital_bright")]
                prior = [row[role]["legacy"] for role in ("normal", "camera_dim")]
                old_delta = None if None in prior else abs(prior[0][1]-prior[1][1])
                if any(v is None for v in (clean, dark, low, high)) or old_delta is None:
                    gaps[name] = None
                    continue
                absolute = abs(dark[1]-clean[1])
                old.append(old_delta)
                shifts.append(absolute)
                response = [(low[1]-clean[1])/-.14, (high[1]-clean[1])/.14]
                gaps[name] = dict(old=old_delta, current=absolute, edit_projections=response)
                calibrated.append(all(.75 <= item <= 1.25 for item in response))
            better = sum(value is not None and value["current"] < value["old"] for value in gaps.values())
            loss = bool(len(shifts) == len(cases) and np.median(old) > 0.
                        and np.median(shifts) <= .75 * np.median(old))
            gate = bool(loss and 4*better >= 3*len(cases) and 4*sum(calibrated) >= 3*len(cases))
            good[mode] = dict(passed=gate, edits=sum(calibrated), better=better, paired=gaps,
                              median=float(np.median(shifts)) if shifts else None,
                              old_median=float(np.median(old)) if old else None)
        variants[arm] = good
    return variants


def readings(sources, study, center, std, weights):
    results = {}
    for name, groups in sources.items():
        output = {}
        for case, translations in groups.items():
            output[case] = {}
            for role, img in translations.items():
                x = vector(img, center, std)
                found = responses(x, weights)
                expected = study[name][case][role]["native"]["paired"]
                np.testing.assert_allclose(found["legacy"], expected, rtol=1e-8, atol=1e-9)
                assert all(found[mode][0] == found["legacy"][0] for mode in ARMS)
                output[case][role] = found
        results[name] = output
    return results


def save_views(base, out, targets, predictions, axis, parent):
    registrations = {}
    for name, target in targets.items():
        for family, group in predictions.items():
            if family == "author" or (name == "gros" and family == "gros"):
                continue
            family_key = f"{name}/{family}"
            ordinary = axis[name][family]["exports"]["frozen"]
            registrations[family_key] = {}
            for case, roles in group.items():
                for role, arm_values in roles.items():
                    ident = f"{case}-{role}"
                    rows = {}
                    old = ordinary[ident]
                    folder = base/PARENT_DIR/name/family if "archive" in old else base/"paired-style-axis-control-full-a"/name/family/"frozen"
                    fingerprint = old.get("archive") or old["output"]
                    file = folder/f"{ident}.png"
                    frozen_frame = read_photo(file, fingerprint)
                    np.testing.assert_array_equal(frozen_frame, grade(target, arm_values["legacy"]))
                    rows["legacy"] = dict(path=file.relative_to(base).as_posix(), sha=fingerprint, archived=True)
                    for arm in ARMS[1:]:
                        output = grade(target, arm_values[arm])
                        stem = Path(name)/family/arm/f"{ident}.png"
                        rows[arm] = rows["legacy"] if np.array_equal(output, frozen_frame) else {
                            "path":stem.as_posix(), "sha":put(out/stem, output), "archived":False,
                        }
                    registrations[family_key][ident] = dict(params=arm_values, files=rows)
        for label in ("warmth", "exposure"):
            route = f"{name}/author-{label}"
            registrations[route] = {}
            for role, arms in predictions["author"][label].items():
                rows = {}
                identity = parent["rendered"][name][label]["hashes"][role]
                path = base/PARENT_DIR/name/label/f"{role}.png"
                old = read_photo(path, identity)
                # The angle and amount are inferred from this reference alone.
                np.testing.assert_array_equal(old, grade(target, arms["legacy"]))
                rows["legacy"] = dict(path=path.relative_to(base).as_posix(), sha=identity, archived=True)
                for arm in ARMS[1:]:
                    img = grade(target, arms[arm])
                    outname = Path(name)/f"author-{label}"/arm/f"{role}.png"
                    rows[arm] = rows["legacy"] if np.array_equal(old, img) else {
                        "path":outname.as_posix(), "sha":put(out/outname,img), "archived":False,
                    }
                registrations[route][role] = dict(params=arms, files=rows)
    return registrations


def read_view(record, base, output):
    return read_photo((base if record["archived"] else output)/record["path"], record["sha"])


def score(base, out, targets, registrations, axis):
    bounds = json_from(BOUNDS, REGIONS)
    results, directions = {}, {}
    for key, entries in registrations.items():
        name, group = key.split("/")
        target = targets[name]
        if group.startswith("author-"):
            label = group.split("-")[1]
            zones = ("cheek",) if name == "linus" else ("cheek_left", "cheek_right")
            directions[key] = {}
            for arm in ARMS:
                before, after = [read_view(entries[k]["files"][arm], base, out) for k in ("off", "on")]
                total = {}
                for zone in zones:
                    a, b = (crop(frame, name, zone, bounds) for frame in (before, after))
                    mask = np.all((a>=16)&(a<=239)&(b>=16)&(b<=239), axis=-1)
                    change = b[mask].astype(np.int32)-a[mask]
                    field = (change[:, 0]-change[:, 2]) if label == "warmth" else change@WEIGHTS/10000
                    total[zone] = dict(coverage=float(mask.mean()), delta=float(np.median(field)) if len(field) else None)
                sign = 1. if label == "warmth" else -1.
                directions[key][arm] = dict(zones=total, passed=all(r["delta"] is not None and sign*r["delta"] >= 1.
                                             and r["coverage"] >= .5 for r in total.values()))
            continue
        control = CONTROL["gros" if group == "gros" else "clemons"]
        expected = {role: grade(target, pair) for role, pair in control.items()}
        zones = tuple(axis[name][group]["scores"]["frozen"]["zones"])
        results[key] = {}
        for arm in ARMS:
            items = {}
            for case, entry in entries.items():
                tag, role = case.rsplit("-", 1)
                items.setdefault(tag,{})[role] = read_view(entry["files"][arm], base, out)
            scored = {zone: look_at(items,expected,target,name,zone,bounds) for zone in zones}
            results[key][arm] = dict(zones=scored, passed=all(item["passed"] for item in scored.values()))
        assert results[key]["legacy"] == axis[name][group]["scores"]["frozen"]
    return results, directions


def passing_checks(score):
    result = set()
    for zone, item in score["zones"].items():
        if item["common"] >= .5:
            result.add((zone, "coverage"))
        if item["off_span"] <= 3.:
            result.add((zone, "capture"))
        for case, state in item["cases"].items():
            for tag in ("warm", "dark"):
                if state[tag] is not None and state[tag]["passed"]:
                    result.add((zone, case, tag))
            result.update((zone, case, role, "endpoint") for role, row in state["ends"].items() if row["rgb"] <= 3.)
    return result


def verdict(groups, authors, counterfactual):
    passes = {arm: sum(row[arm]["passed"] for row in groups.values()) for arm in ARMS}
    losses = [[group, *item] for group, row in groups.items() for item in sorted(
        passing_checks(row["legacy"])-passing_checks(row["camera"]))]
    external = {name: all(stats["passed"] for stats in folded["gates"]["camera"].values())
                for name, folded in counterfactual.items()}
    artistic = all(row["camera"]["passed"] for row in authors.values())
    passed = (passes["camera"] > max(passes["legacy"], passes["shrink"])
              and not losses and all(external.values()) and artistic)
    return dict(passes=passes, losses=losses, camera_holdouts=external, artist=artistic, passed=passed)


def run(base, out):
    begin = monotonic()
    previous = json_from(base/PARENT_DIR/"results.json", PARENT)
    axis = json_from(base/"paired-style-axis-control-full-a/results.json", AXIS)["data"]
    training, proof = training_set(base)
    assert proof == previous["enrollment"]
    center, std, trained = fit(training)
    camera = camera_pairs(base)
    vector_full, evidence = camera_direction(camera, center, std)
    schemes = alternatives(trained["paired"],vector_full)
    validation = {}
    for held in camera:
        nuisance, trace = camera_direction({name: group for name, group in camera.items() if name != held}, center, std)
        measurements = archive_checks(camera[held],center,std,alternatives(trained["paired"],nuisance))
        validation[held] = dict(trace=trace, observations=measurements,gates=camera_gates(measurements))
    developed, authors = read_sets(base)
    predictions = readings(developed,previous["inputs"],center,std,schemes)
    predictions["author"] = readings({"author":{kind:pair for kind,pair in authors.items()}},
                                    {"author":previous["author"]},center,std,schemes)["author"]
    target_sha = json_from(base/"clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    targets = {name:read_photo(base/"portrait-white-balance-choice-a/inputs"/f"{name}.png",target_sha[name])
               for name in ("gros","linus")}
    out.mkdir()
    registrations = save_views(base,out,targets,predictions,axis,previous)
    with (out/"exports.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(registrations,f,indent=2,allow_nan=False)
        f.write("\n")
    scored, artists = score(base,out,targets,registrations,axis)
    result = verdict(scored,artists,validation)
    if monotonic()-begin > SECS:
        raise TimeoutError("Camera direction test exceeded the fixed budget")
    with (out/"results.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(dict(parent=PARENT,axis=AXIS,model={key:value.tolist() for key,value in schemes.items()},
                       calibration=evidence,folds=validation,groups=scored,authors=artists,verdict=result,
                       exports=digest(out/"exports.json"), script=digest(Path(__file__)),
                       protocol=digest(HERE/"camera-exposure-direction-protocol.md")),
                  f,indent=2,allow_nan=False)
        f.write("\n")
    print(result,flush=True)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("base","out"):
        parser.add_argument(name,type=Path)
    run(**vars(parser.parse_args()))
