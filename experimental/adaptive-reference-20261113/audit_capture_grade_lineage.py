"""Check role and file identity across existing capture and grading development sets."""

from argparse import ArgumentParser
import json
from math import hypot, isclose
from pathlib import Path

from probe_authored_portrait_axis_limits import cohort
from probe_target_mirror_chroma import checked_json, digest


RECORDS = {
    "continuous": ("real-cap-grade-b/results.json", "ca83bd894485daf577791befe84b4820e9f7282c870ae6004f1f639d76998cf6"),
    "continuous_inputs": ("warm-codec-training-input/inputs.json", "d77f64acc54aaca27852ea61fdf1d61a1c388dba049dcbc364ea39042eebc6e5"),
    "synclight": ("equalizer-matched-light-native-20261205-a/manifest.json", "547bdb2ca0cc6c70a82ed5032dfc207574a349db0115dc875a0f3226095520e0"),
    "grass": ("equalizer-grass-crossed-native-20261205-a/native-results.json", "3fc985f5c1e75c4ab823d61017e2a396a20a89e4eb1efcc7b02bbb082c45e792"),
    "snow": ("equalizer-crossed-capture-native-20261205-a/native-results.json", "3a28817d180fdf71a4f9aa49d369f21fd4ab085970dabfe5135a0ab07f2d3768"),
    "admission": ("opposed-capture-edit-admission-a/results.json", "67d26f71ebc4021d7b415004296e6f96ea2a96bc10e6a4bd62d987b8ea08d0ab"),
    "controls": ("global-warm-light-look-overlap-a/admission.json", "1cdf1856636e8285434e657623f785997eff220f217b5bbb15341ce37720439e"),
    "kingston": ("mit-complete-lamp-20261205-a/screen.json", "33a4a68c4eae80281117626a927e9efaddfe372ce2e486f6179124945dabaefe"),
    "authored": ("authored-reference-original-axes-20261206-a/evidence.json", "006f9b7467ab2e7043c8424e5eaea0d4eef41f94d4415540f6100a2d9a533276"),
}


def verify_capture_rows(base, inputs):
    record = inputs["continuous"]
    root = base / Path(RECORDS["continuous_inputs"][0]).parent
    owners = {}
    for name, item in inputs["continuous_inputs"]["references"].items():
        owners[name] = item["family"]
        for role in ("base", "captured"):
            row = item["states"]["png"][f"{role}-off"]
            if digest(root / row["file"]) != row["sha256"] or record["sources"][name][role] != row["sha256"]:
                raise ValueError(f"Changed photographic role: {name} {role}")
    results = {}
    for family, arms in record["training"].items():
        train = {case for case, owner in owners.items() if owner != family}
        held = set(owners) - train
        rows = len(train) * 2 * 27
        if not held or any(set(arm["training_groups"]) != train or arm["samples"] != rows for arm in arms.values()):
            raise ValueError(f"Changed development fold: {family}")
        results[family] = {"train_groups": sorted(train), "held_groups": sorted(held), "rows_per_arm": rows}
    return {"owners": owners, "folds": results, "captures": len({s for x in record["sources"].values() for s in x.values()})}


def verify_selective_grade_rows(base, inputs):
    by_role = {role: set(inputs["synclight"][role]) for role in ("train", "holdout")}
    if by_role["train"] & by_role["holdout"]:
        raise ValueError("SyncLight scene leakage")
    counts = {"train": 0, "holdout": 0}
    role_states = {}
    mit_states = set()
    for source in ("synclight", "grass", "snow"):
        directory = base / Path(RECORDS[source][0]).parent
        for name, view in inputs[source]["outputs"].items():
            if digest(directory / f"{name}.png") != view["sha256"]:
                raise ValueError(f"Changed source render: {source} {name}")
            if source == "synclight":
                scene, light, state = name.split("-")
                (role,) = tuple(key for key, group in by_role.items() if scene in group)
                counts[role] += 1
                role_states.setdefault(f"{scene}-{light}", set()).add(state)
            else:
                mit_states.add(view["sha256"])
                if name.endswith("-off") and view["sha256"] != inputs["grass"]["outputs"][name]["sha256"]:
                    raise ValueError(f"Author settings alter the unedited MIT file: {name}")
    if any(labels != {"off", "grass", "snow"} for labels in role_states.values()):
        raise ValueError("Incomplete SyncLight label set")
    return {"synclight_scene_groups": by_role, "synclight_output_count": counts,
            "synclight_capture_count": len(role_states), "mit_capture_count": len(inputs["grass"]["align"]),
            "mit_distinct_outputs": len(mit_states)}


def check_admission(row):
    if "lamp_rgb8" not in row:
        return False
    lamp, edit = row["lamp_rgb8"], row["edit_rgb8"]
    scale = hypot(*lamp)
    span = hypot(*edit)
    ratio = span / scale if scale else None
    cosine = sum(a * b for a, b in zip(lamp, edit, strict=True)) / (scale * span) if scale and span else None
    values = {"direction": cosine is not None and cosine >= .90,
              "amplitude": ratio is not None and .75 <= ratio <= 1.25,
              "signal": min(sum(abs(x) for x in arm) / 3 for arm in (lamp, edit)) >= 3,
              "coverage": min(row["coverage"]) >= .8}
    if values != row["checks"] or all(values.values()) != row["passes"]:
        raise ValueError("Changed admission outcome")
    for field, score in (("ratio", ratio), ("cosine", cosine)):
        if score is not None and not isclose(score, row[field],abs_tol=1e-12):
            raise ValueError(f"Changed measured {field}")
    return all(values.values()) and row["mode"] == "pixel"


def verify_registered_controls(base, inputs, folds):
    admission = inputs["admission"]
    controls = inputs["controls"]
    training = inputs["continuous"]
    root = base / Path(RECORDS["controls"][0]).parent / "inputs"
    matches, overlap = {}, {}
    for family, row in controls.items():
        for name, checksum in row["inputs"].items():
            if digest(root / family / f"{name}.png") != checksum:
                raise ValueError(f"Changed control image: {family} {name}")
        check = admission["controls"][family]["verified_by_current_rule"]
        if check_admission(check):
            matches[family] = {"zone": row["selection_zone"], "cosine": check["cosine"], "ratio": check["ratio"]}
        same = [role for role in ("base", "captured")
                if row["originals"][role] == training["sources"].get(family, {}).get(role)]
        if same:
            overlap[family] = {"identical_off_versions": same, "folds_used_for_training":
                               [name for name, fold in folds.items() if family in fold["train_groups"]]}
    rows = [x for family in admission["comparisons"].values() for x in family.values()]
    if any(check_admission(row) != row["pixel_admitted"] for row in rows):
        raise ValueError("Changed registered-pixel admission outcome")
    return {"prior_matches": matches, "kingston": inputs["kingston"]["chosen"],
            "admitted_rows": sum(row["pixel_admitted"] for row in rows),
            "checked_rows": len(rows), "exact_training_reuse": overlap}


def verify_author_controls(base, record):
    for path, checksum in record["manifests"].values():
        if digest(base / path) != checksum:
            raise ValueError(f"Changed reference grade receipt: {path}")
    names = sorted(name for name, *_ in cohort(base))
    if set(names) != set(record["cases"]):
        raise ValueError("Changed author cohort")
    return {"paired_publications": {prefix: [x for x in names if x.startswith(prefix + "-")]
                                    for prefix in ("gold", "repid")},
            "ordinary_joint": sum(c["13"]["passed"]["joint"] for c in record["cases"].values()),
            "original_pair_joint": sum(c["full"]["passed"]["joint"] for c in record["cases"].values())}


def run(base, out, reverse):
    inputs = {key: checked_json(base / RECORDS[key][0], RECORDS[key][1]) for key in sorted(RECORDS, reverse=reverse)}
    continuous = verify_capture_rows(base, inputs)
    selective = verify_selective_grade_rows(base, inputs)
    selective["synclight_scene_groups"] = {k: sorted(v) for k, v in selective["synclight_scene_groups"].items()}
    result = {"receipt_identity": RECORDS, "continuous": continuous, "selective": selective,
              "controls": verify_registered_controls(base, inputs, continuous["folds"]),
              "author": verify_author_controls(base, inputs["authored"])}
    with out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(json.dumps({key: result[key] for key in ("controls", "author")}, ensure_ascii=False))


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("base", type=Path)
    arg.add_argument("out", type=Path)
    arg.add_argument("--reverse", action="store_true")
    run(**vars(arg.parse_args()))
