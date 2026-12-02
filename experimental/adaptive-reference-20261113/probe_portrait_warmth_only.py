"""Preflight an explicit warmth-only scope against registered photo outputs."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from probe_camera_exposure_direction import AXIS, INTAKE, read_sets
from probe_dast_exposure_response import STATES, midtone, verified_png
from probe_paired_style_axis_control import CONTROL, PARENT, PARENT_DIR, look_at
from probe_paired_style_response import EXPORTS, REGIONS, fit, grade, put, read_photo, readouts, training_set
from probe_reference_relative_cast import digest, json_from
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint


ARMS = ("two_axis", "warmth_only")
D_PREP = "7e5137f4e559daf39e4f4f09a7500637beb897713257c4d7101de20a0d9dbf97"
D_13 = "892a26347772b7649adb73593cc1740b5efac9bdafc51aff548aa5b4d32aec0c"
WHITE = "96efebcc6fb0cdeda458d7e5bee4d8045f101da134d199ba1efdaf249b90b420"
TONAL = "d756aaf356d7ccd57cd724419061b2739f3f1f3e30e5e84beb1013d5ebb54a73"
MANUAL = "48f02e30ace7ad90e0c33f99bd46017ab0fe4ad5fe7a6cb65ccdb606015c4d2a"
BUDGET = 300
HERE = Path(__file__).resolve().parent


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def archive(base, path, sha):
    if digest(base / path) != sha:
        raise ValueError(f"Archive file changed: {path}")
    return {"path": path, "sha": sha, "new": False}


def new_png(out, path, pixels):
    return {"path": path, "sha": put(out / path, pixels), "new": True}


def load(base, out, record):
    return read_photo((out if record["new"] else base) / record["path"], record["sha"])


def render(base, out, prefix, target, reference, model, old=None, keep_warm=None):
    weights = readouts(reference, model)["native"]["paired"]
    if weights is None:
        raise ValueError(f"Insufficient reference support: {prefix}")
    two_axis, warmth_only = (grade(target, pair) for pair in (weights, (weights[0], 0.)))
    files = {}
    for arm, calculated, previous in zip(ARMS, (two_axis, warmth_only), (old, keep_warm), strict=True):
        if previous is not None:
            np.testing.assert_array_equal(load(base, out, previous), calculated)
        files[arm] = previous or new_png(out, f"{prefix}/{arm}.png", calculated)
    return dict(weights=weights, files=files)


def read_targets(base):
    name = "clemons-frontal-warmth-a/exports.json"
    meta = json_from(base / name, EXPORTS)
    targets = {name: archive(base, f"portrait-white-balance-choice-a/inputs/{name}.png", sha)
               for name, sha in meta["13"]["targets"].items() if name in ("gros", "linus")}
    return targets, meta


def controlled_entries(base, out, references, model, study, axis, targets, baseline):
    result = {}
    for target_name, families in axis.items():
        target = load(base, out, targets[target_name])
        for family, row in families.items():
            key = f"{target_name}/{family}"
            result[key] = {}
            for capture, states in references[family].items():
                for role in ("off", "on"):
                    ident = f"{capture}-{role}"
                    known = row["exports"]["exposure_known"][ident]["output"]
                    prefix = f"{key}/{ident}"
                    path = f"paired-style-axis-control-full-a/{key}"
                    prior = row["exports"]["frozen"][ident]
                    old = (archive(base, f"{PARENT_DIR}/{prefix}.png", prior["archive"]) if "archive" in prior
                           else archive(base, f"{path}/frozen/{ident}.png", prior["output"]))
                    locked = archive(base, f"{path}/exposure_known/{ident}.png", known)
                    entry = render(base, out, prefix, target, states[role], model, old, locked)
                    np.testing.assert_allclose(entry["weights"], study["inputs"][family][capture][role]["native"]["paired"],
                                               atol=1e-10, rtol=1e-9)
                    if family.startswith("clemons"):
                        for variant in ("13", "stable"):
                            identity = baseline[variant]["outputs"][target_name][ident]["output"]
                            reference = baseline[variant]["outputs"][target_name][ident]["reference"]
                            entry["files"][variant] = archive(
                                base, f"clemons-frontal-warmth-a/{variant}/cases/{target_name}/{ident}.png", identity)
                        entry["reference"] = archive(base, f"clemons-frontal-warmth-a/inputs/{ident}.png", reference)
                    result[key][ident] = entry
    return result


def camera_entries(base, out, targets, model):
    prep = "dast-exposure-prepared-v1"
    site = "dast-exposure-response-v1"
    manifest = json_from(base / prep / "inputs.json", D_PREP)["groups"]
    prior = json_from(base / site / "results.json", D_13)
    result = {"dast": {}, "phone": {}}
    for source, old in zip(manifest, prior["groups"], strict=True):
        group = source["group"]
        assert group == old["group"]
        target_id = source["target_group"]
        target_entry = manifest[target_id - 1]
        target = archive(base, f"{prep}/{target_id}/nominal.png", target_entry["frames"]["nominal"])
        mask = archive(base, f"{prep}/{target_id}/nominal-mask.png", target_entry["target_mask_sha256"])
        parsed = load(base, out, target)
        entries = {}
        for state in STATES:
            reference = archive(base, f"{prep}/{group}/{state}.png", source["frames"][state])
            entry = render(base, out, f"dast/{group}/{state}", parsed, load(base, out, reference), model)
            entry["files"]["13"] = archive(base, f"{site}/{group}/{state}.png", old["output_sha256"][state])
            entry["reference"] = reference
            entries[state] = entry
        result["dast"][str(group)] = dict(target=target, mask=mask, entries=entries)
    root = "phone-exposure-bracket-source-checked"
    phone = json_from(base / root / "intake.json", INTAKE)["scenes"]
    original = load(base, out, targets["gros"])
    for scene in ("Scene-01", "Scene-02"):
        states = {}
        for state, number in (("nominal", 15), ("dim", 16)):
            ref = archive(base, f"{root}/{scene}/{number}.jpg", phone[scene]["frames"][str(number)]["sha256"])
            with Image.open(base / ref["path"]) as file:
                photo = np.asarray(ImageOps.exif_transpose(file).convert("RGB"))
            entry = render(base, out, f"phone/{scene}/{state}", original, photo, model)
            entry["reference"] = ref
            states[state] = entry
        result["phone"][scene] = dict(target=targets["gros"], entries=states)
    return result


def author_entries(base, out, references, model, study, targets):
    white = "portrait-white-balance-choice-a"
    tonal = "portrait-author-tonal-a"
    receipts = {
        "warmth": json_from(base / white / "exports.json", WHITE),
        "exposure": json_from(base / tonal / "results.json", TONAL)["exports"],
    }
    entries = {}
    for name, target in targets.items():
        original = load(base, out, target)
        for kind, roles in references.items():
            entry = {}
            for role, reference in roles.items():
                slug = f"{name}/{kind}/{role}"
                old = archive(base, f"{PARENT_DIR}/{slug}.png", study["rendered"][name][kind]["hashes"][role])
                if kind == "warmth":
                    row = render(base, out, f"author/{slug}", original, reference, model, old)
                    bundle, marker = white, ("window" if role == "off" else "wall")
                else:
                    row = dict(files={"two_axis": old})
                    bundle, marker = tonal, ("first" if role == "off" else "second")
                receipt = receipts[kind]["13"]["outputs"][name][marker]
                row["reference"] = archive(base, f"{bundle}/inputs/{marker}.png", receipt["reference"])
                row["files"]["13"] = archive(base, f"{bundle}/13/cases/{name}/{marker}.png", receipt["output"])
                entry[role] = row
            entries[f"{name}/{kind}"] = entry
    return entries


def measure(target, image, mask=None):
    if mask is None:
        original, output = (value.reshape(-1, 3) for value in (target, image))
    else:
        original, output = target[mask], image[mask]
    if not len(original):
        raise ValueError("No usable pixels in frozen region")
    diff = output.astype(np.int32) - original
    luminance = (diff @ WEIGHTS) / 10000.
    return dict(rgb=float(np.abs(diff).mean()), luma=float(np.abs(luminance).mean()),
                chroma=float(np.abs(diff[:, (0, 2)] - luminance[:, None]).mean()),
                new_clip=int(np.any((output == 255) & (original != 255), axis=1).sum()),
                pixels=len(original))


def read_controlled(base, out, key, entries, targets, axis, bounds):
    name, family = key.split("/")
    target = load(base, out, targets[name])
    truth = {role: grade(target, CONTROL["gros" if family == "gros" else "clemons"][role]) for role in ("off", "on")}
    zones = tuple(axis[name][family]["scores"]["frozen"]["zones"])
    if family != "gros":
        zones = (*zones, "whole")
    views = {}
    available = tuple(next(iter(entries.values()))["files"])
    for arm in available:
        states = {}
        for ident, row in entries.items():
            capture, role = ident.rsplit("-", 1)
            states.setdefault(capture, {})[role] = load(base, out, row["files"][arm])
        views[arm] = states
    result = {}
    for arm, states in views.items():
        result[arm] = {}
        for zone in zones:
            reading = look_at(states, truth, target, name, zone, bounds)
            def cut(pixels):
                return pixels if zone == "whole" else crop(pixels, name, zone, bounds)
            orig = cut(target)
            changes = {}
            for capture, pair in states.items():
                changes[capture] = {}
                for role, image in pair.items():
                    values = measure(orig, cut(image))
                    baseline = values if arm == "two_axis" else result["two_axis"][zone]["changes"][capture][role]
                    values["passed"] = values["luma"] <= 3. and values["new_clip"] <= baseline["new_clip"]
                    changes[capture][role] = values
            result[arm][zone] = dict(score=reading, changes=changes,
                                    passed=reading["passed"] and all(item["passed"] for roles in changes.values()
                                                                    for item in roles.values()))
    return result


def read_cameras(base, out, family, cases, bounds):
    result = {}
    for group, case in cases.items():
        target = load(base, out, case["target"])
        region = midtone(target)
        if family == "dast":
            record = case["mask"]
            mask = verified_png(base / record["path"], record["sha"]) > 0
            areas = {"whole": region, "skin": mask & region}
        else:
            areas = {"whole": region, **{zone: crop(region, "gros", zone, bounds)
                                         for zone in ("cheek_left", "cheek_right")}}
        result[group] = {}
        for arm in case["entries"]["nominal"]["files"]:
            nominal = load(base, out, case["entries"]["nominal"]["files"][arm])
            result[group][arm] = {}
            for state, row in case["entries"].items():
                result[group][arm][state] = {}
                image = load(base, out, row["files"][arm])
                raw = load(base, out, row["files"]["two_axis"])
                for zone, mask in areas.items():
                    photos = (target, image, nominal, raw)
                    if family == "phone" and zone != "whole":
                        photos = tuple(crop(frame, "gros", zone, bounds) for frame in photos)
                    original, output, anchor, comparison = photos
                    absolute = measure(original, output, mask)
                    drift = measure(anchor, output, mask)
                    clip = measure(original, comparison, mask)["new_clip"]
                    passed = absolute["luma"] <= 3. and absolute["chroma"] <= 3. and drift["chroma"] <= 3.
                    result[group][arm][state][zone] = dict(absolute=absolute, drift=drift,
                                                           passed=passed and absolute["new_clip"] <= clip)
    return result


def read_authors(base, out, entries, targets, bounds):
    data = {}
    for key, states in entries.items():
        name, kind = key.split("/")
        orig = load(base, out, targets[name])
        data[key] = {}
        for arm in states["off"]["files"]:
            before, after = (load(base, out, states[role]["files"][arm]) for role in ("off", "on"))
            report = {}
            for zone in (("cheek",) if name == "linus" else ("cheek_left", "cheek_right")):
                a, b = (crop(pic, name, zone, bounds) for pic in (before, after))
                mask = np.all((a >= 16) & (a <= 239) & (b >= 16) & (b <= 239), axis=-1)
                delta = b[mask].astype(np.int32) - a[mask]
                axis = delta[:, 0]-delta[:, 2] if kind == "warmth" else -(delta @ WEIGHTS) / 10000.
                report[zone] = dict(coverage=float(mask.mean()), change=float(np.median(axis)) if len(axis) else None)
            reports = {role: measure(orig, image)
                       for role, image in (("off", before), ("on", after))}
            passed = all(zone["change"] is not None and zone["coverage"] >= .5 and zone["change"] >= 1.
                         for zone in report.values())
            if kind == "warmth":
                passed = passed and all(item["luma"] <= 3. and item["new_clip"] == 0 for item in reports.values())
            data[key][arm] = dict(zones=report, endpoints=reports, passed=passed)
    return data


def stats(base, out, data, axis, bounds):
    targets = data["targets"]
    controlled = {key: read_controlled(base, out, key, items, targets, axis, bounds)
                  for key, items in data["controlled"].items()}
    cameras = {name: read_cameras(base, out, name, entries, bounds) for name, entries in data["cameras"].items()}
    authors = read_authors(base, out, data["author"], targets, bounds)
    zero_preserved = all(np.array_equal(load(base, out, targets[name]), load(base, out, file))
                         for name, file in data["zero_control"].items())
    prior_same_image = np.array_equal(load(base, out, targets["gros"]), load(base, out, data["prior_13_same"]))
    group_counts = {arm: sum(arm in arms and all(row["passed"] for row in arms[arm].values())
                            for arms in controlled.values()) for arm in ("two_axis", "warmth_only", "13", "stable")}
    both_sources = all(any(key.endswith(family) and all(row["passed"] for row in arms["warmth_only"].values())
                           for key, arms in controlled.items()) for family in ("clemons09", "clemons10", "gros"))
    camera_failures = {family: [[group, state, zone] for group, arms in cases.items()
                                for state, readings in arms["warmth_only"].items()
                                for zone, row in readings.items() if not row["passed"]]
                       for family, cases in cameras.items()}
    author_passed = all(items["warmth_only" if key.endswith("warmth") else "two_axis"]["passed"]
                        for key, items in authors.items())
    verdict = dict(controlled=group_counts, sources=both_sources, camera_failures=camera_failures,
                   author_direction=author_passed, zero_control=zero_preserved,
                   prior_13_same=prior_same_image)
    return dict(controlled=controlled, cameras=cameras, author=authors, verdict=verdict)


def plate(base, out, title, target, entries):
    labels = ("Reference", "Target", "Version 13", "Two axes", "Warmth only")
    size = (235, 200)
    canvas = Image.new("RGB", (len(labels) * (size[0]+12) + 12, 46+len(entries)*(size[1]+25)), "#1c2024")
    pen = ImageDraw.Draw(canvas)
    pen.text((12, 10), title, fill="white")
    for i, label in enumerate(labels):
        pen.text((12+i*(size[0]+12), 29), label, fill="white")
    for j, (name, row) in enumerate(entries.items()):
        files = row["files"]
        items = (row["reference"], target, files.get("13"), files["two_axis"], files["warmth_only"])
        y = 46 + j*(size[1]+25)
        for i, item in enumerate(items):
            if item is not None:
                with Image.open((out if item["new"] else base) / item["path"]) as source:
                    image = ImageOps.contain(source.convert("RGB"), size)
                    canvas.paste(image, (12+i*(size[0]+12), y))
        pen.text((12, y+size[1]+4), name, fill="white")
    canvas.save(out / (title + ".png"))


def run(base, out):
    start = monotonic()
    study = json_from(base / PARENT_DIR / "results.json", PARENT)
    axis = json_from(base / "paired-style-axis-control-full-a/results.json", AXIS)["data"]
    targets, baseline = read_targets(base)
    dataset, proof = training_set(base)
    assert proof == study["enrollment"]
    model = fit(dataset)
    controlled, authored = read_sets(base)
    out.mkdir()
    data = dict(targets=targets)
    data["controlled"] = controlled_entries(base, out, controlled, model, study, axis, targets, baseline)
    data["cameras"] = camera_entries(base, out, targets, model)
    data["author"] = author_entries(base, out, authored, model, study, targets)
    data["zero_control"] = {name: new_png(out, f"zero-control/{name}.png", grade(load(base, out, record), (0., 0.)))
                            for name, record in targets.items()}
    manual_study = json_from(base / "portrait-manual-reach-a/results.json", MANUAL)
    data["prior_13_same"] = archive(base, "portrait-manual-reach-a/same.png", manual_study["same"])
    manual = manual_study["cases"]["captured-golden-hour"]
    data["manual_context"] = {role: archive(base, f"portrait-manual-reach-a/captured-golden-hour/{role}.png", identity)
                              for role, identity in (("13", manual["13"]), ("basic_orange", manual["basic_orange"]["png"]))}
    save_json(out / "exports.json", data)
    results = stats(base, out, data, axis, json_from(BOUNDS, REGIONS))
    results["exports"] = digest(out / "exports.json")
    results["code"] = digest(Path(__file__))
    results["protocol"] = digest(HERE / "portrait-warmth-only-protocol.md")
    save_json(out / "results.json", results)
    for key, data_set in data["author"].items():
        if key.endswith("warmth"):
            name = key.split("/")[0]
            plate(base, out, f"Artist warmth - {name}", targets[name], data_set)
    for case, view in data["cameras"]["dast"].items():
        plate(base, out, f"DAST group {case}", view["target"], view["entries"])
    for case, view in data["cameras"]["phone"].items():
        plate(base, out, f"Phone {case}", view["target"], view["entries"])
    for key in ("gros/clemons09", "linus/gros"):
        name, family = key.split("/")
        matching = {}
        for ident, row in data["controlled"][key].items():
            capture, role = ident.rsplit("-", 1)
            if family == "clemons09" and capture != "09-3220":
                continue
            if family == "gros":
                if capture not in ("gros2-cold", "gros4-cold"):
                    continue
                reference = new_png(out, f"local-reference/{ident}.png", controlled[family][capture][role])
                row = dict(row, reference=reference)
            matching[ident] = row
        plate(base, out, f"Controlled - {name} {family}", targets[name], matching)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Warmth-only output exceeded the fixed budget")
    print(results["verdict"], flush=True)


def audit(base, first, second):
    exact = fingerprint(first)
    assert exact == fingerprint(second)
    refs = json.loads((first / "exports.json").read_bytes())
    results = json.loads((first / "results.json").read_bytes())
    assert results["exports"] == digest(first / "exports.json")
    assert results["code"] == digest(Path(__file__))
    assert results["protocol"] == digest(HERE / "portrait-warmth-only-protocol.md")
    bounds = json_from(BOUNDS, REGIONS)
    scores = stats(base, first, refs, json_from(base / "paired-style-axis-control-full-a/results.json", AXIS)["data"], bounds)
    assert all(results[key] == row for key, row in scores.items())
    # Recheck the camera color endpoints with scalar channel equations and independent masks.
    count = 0
    for family, cases in refs["cameras"].items():
        for group, row in cases.items():
            target = load(base, first, row["target"]).astype(np.float64)
            mask = midtone(target)
            for state, entry in row["entries"].items():
                for arm, file in entry["files"].items():
                    output = load(base, first, file).astype(np.float64)
                    delta = output[mask] - target[mask]
                    luminance = .2126*delta[:, 0] + .7152*delta[:, 1] + .0722*delta[:, 2]
                    target_color = np.column_stack((delta[:, 0]-luminance, delta[:, 2]-luminance))
                    expected = scores["cameras"][family][group][arm][state]["whole"]["absolute"]
                    np.testing.assert_allclose((np.abs(luminance).mean(), np.abs(target_color).mean()),
                                               (expected["luma"], expected["chroma"]), atol=1e-10, rtol=0)
                    count += 1
    print({"identical_files": len(exact), "independent_camera_rows": count, "verdict": scores["verdict"]}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("repeat", nargs="?", type=Path)
    args = parser.parse_args()
    if args.repeat:
        audit(args.base, args.first, args.repeat)
    else:
        run(args.base, args.first)
