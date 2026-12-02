"""Check the frozen warmth score for order errors before clipping."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from probe_camera_exposure_direction import read_sets
from probe_paired_style_axis_control import PARENT, PARENT_DIR
from probe_paired_style_response import features, fit, grade, preview, put, read_photo, training_set
from probe_portrait_warmth_only import archive, load, save_json
from probe_reference_relative_cast import digest, json_from
from verify_clemons_frontal_warmth import fingerprint


STUDY = "shared-warm-look-shading-bend-a"
INPUTS = "023beb1e8273565b1c6e26808badcbb40abdde93358a6de78a40593114bce252"
EXPORTS = "d62f20c2d7a127c09d8dfd35011e6511708bc0d0a707739ac02fbd4031b9e7b6"
PRESSURE = "f6cd713cb7340c93e3f1704648b1b79eac1d2f5daa43f64f5e10775e0d38f9b8"
HERE = Path(__file__).resolve().parent
ROLES = ("base-off", "base-on", "captured-off", "captured-on")


def raw_scores(photo, model, expected=None):
    center, spread, slopes = model
    values = features(preview(photo))
    raw = None if values is None else ((values-center)/spread @ slopes["paired"]).tolist()
    clipped = None if raw is None else np.clip(raw, [-.16, -.24], [.16, .24]).tolist()
    if expected is not None:
        np.testing.assert_allclose(clipped, expected, atol=1e-9, rtol=1e-8)
    return dict(raw=None if raw is None else raw[0], clipped=None if clipped is None else clipped[0])


def ranks(rows, field):
    neg = {key: r[field] for key, r in rows.items() if key.endswith("-off") and r[field] is not None}
    pos = {key: r[field] for key, r in rows.items() if key.endswith("-on") and r[field] is not None}
    missing = [key for key, r in rows.items() if r[field] is None]
    flips, ties = [], []
    for a, val_a in neg.items():
        for b, val_b in pos.items():
            if val_a > val_b:
                flips.append([a,b])
            elif val_a == val_b:
                ties.append([a,b])
    if not neg or not pos:
        return dict(negative=len(neg), positive=len(pos), missing=missing, reversals=flips, ties=ties)
    upper_negative = max(neg, key=neg.get)
    lower_positive = min(pos, key=pos.get)
    return dict(negative=len(neg), positive=len(pos), missing=missing, reversals=flips, ties=ties,
                worst_pair=[upper_negative, lower_positive],
                gap=pos[lower_positive]-neg[upper_negative],
                positives_at_zero_false=sum(v > neg[upper_negative] for v in pos.values()),
                false_at_full_recall=sum(v >= pos[lower_positive] for v in neg.values()))


def audit_rank(rows, field, report):
    off = np.array([r[field] for key, r in rows.items() if key.endswith("-off") and r[field] is not None])
    on = np.array([r[field] for key, r in rows.items() if key.endswith("-on") and r[field] is not None])
    differences = np.subtract.outer(np.sort(on), np.sort(off))
    assert (differences < 0).sum() == len(report["reversals"])
    assert (differences == 0).sum() == len(report["ties"])
    if len(on) and len(off):
        assert np.searchsorted(np.sort(off), on.min(), side="left") == len(off)-report["false_at_full_recall"]
        assert (on > off.max()).sum() == report["positives_at_zero_false"]
        assert on.min()-off.max() == report["gap"]


def diagnostics(base, model, previous):
    pairs, authors = read_sets(base)
    control = {}
    for family, cases in pairs.items():
        rows = {}
        for capture, photos in cases.items():
            for role in ("off", "on"):
                row = previous["inputs"][family][capture][role]["native"]["paired"]
                rows[f"{capture}-{role}"] = raw_scores(photos[role], model, row)
        control[family] = rows
    visible_author = {role: raw_scores(photo, model, previous["author"]["warmth"][role]["native"]["paired"])
                      for role, photo in authors["warmth"].items()}
    archive_ledger = json_from(base / "portrait-warmth-only-final-a/exports.json", PRESSURE)["cameras"]
    pressure = {}
    for family, cases in archive_ledger.items():
        pressure[family] = {}
        for key, case in cases.items():
            for role, entry in case["entries"].items():
                ref = entry["reference"]
                if family == "dast":
                    photo = load(base, base, ref)
                else:
                    assert digest(base / ref["path"]) == ref["sha"]
                    with Image.open(base / ref["path"]) as image:
                        photo = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
                pressure[family][f"{key}-{role}-off"] = raw_scores(photo, model, entry["weights"])
    return control, visible_author, pressure


def write_witness(base, out, key, target, references, rows, result):
    if result["missing"] or "worst_pair" not in result:
        return None
    negative, positive = result["worst_pair"]
    low, high = rows[positive]["raw"], rows[negative]["raw"]
    have_baseline = all(references[role].get("baseline") is not None for role in (negative, positive))
    labels = ["Reference", "Target"]
    if have_baseline:
        labels.append("Version 13")
    labels.extend(("Keep every warm edit", "Avoid every false warm edit"))
    canvas = Image.new("RGB", (260*len(labels), 490), "#1d2226")
    pen = ImageDraw.Draw(canvas)
    files = {}
    for index, role in enumerate((negative, positive)):
        evidence = references[role]
        score = rows[role]["raw"]
        a = grade(target, (.10 if score >= low else 0., 0.))
        b = grade(target, (.10 if score > high else 0., 0.))
        stem = out / key / role
        files[role] = dict(edit_priority=put(stem / "edit-priority.png", a),
                           cast_priority=put(stem / "cast-priority.png", b))
        with Image.open(base / evidence["reference"]["path"]) as file:
            photo = np.asarray(file.convert("RGB"))
        tiles = [photo, target]
        if have_baseline:
            tiles.append(load(base, out, evidence["baseline"]))
        tiles.extend((a, b))
        y = 14 + index*240
        for col, (label, pixels) in enumerate(zip(labels, tiles, strict=True)):
            x = 12+col*260
            pen.text((x,y), label, fill="white")
            canvas.paste(ImageOps.contain(Image.fromarray(pixels), (248,201)), (x,y+18))
        pen.text((12,y+220), f"{role}  score {score:+.6f}", fill="white")
    files["plate"] = put(out / key / "comparison.png", np.asarray(canvas))
    return files


def overlap(base, out, model):
    sources = json_from(base / STUDY / "inputs.json", INPUTS)
    receipt = json_from(base / STUDY / "exports.json", EXPORTS)["outputs"]
    output = {}
    for family, group in sources.items():
        target_path = archive(base, f"{STUDY}/inputs/{family}/target.png", group["target"]["input"])
        target = load(base, out, target_path)
        for fmt in ("png", "jpeg"):
            label = f"{family}/{fmt}"
            rows, photos = {}, {}
            for role in ROLES:
                item = receipt[label][role]
                assert group[fmt][role]["input"] == item["reference"]
                ref = archive(base, f"{STUDY}/inputs/{label}/{role}.{fmt}", item["reference"])
                with Image.open(base / ref["path"]) as file:
                    rows[role] = raw_scores(np.asarray(file.convert("RGB")), model)
                photos[role] = dict(reference=ref, baseline=archive(base, f"{STUDY}/13/cases/{label}/{role}.png",
                                                                   item["output"]))
            summary = {field: ranks(rows, field) for field in ("raw", "clipped")}
            ties = {lamp: (None if rows[lamp+"-on"]["raw"] is None or rows[lamp+"-off"]["raw"] is None else
                           rows[lamp+"-on"]["raw"] - rows[lamp+"-off"]["raw"]) for lamp in ("base","captured")}
            output[label] = dict(rows=rows, ranks=summary, within_lamp_delta=ties,
                                 images=write_witness(base,out,label,target,photos,rows,summary["raw"]))
    return output


def combine_sources(base, out, groups):
    result = {}
    sources = json_from(base / STUDY / "inputs.json", INPUTS)
    target = read_photo(base / STUDY / "inputs/gros/target.png", sources["gros"]["target"]["input"])
    for encoding in ("png", "jpeg"):
        rows, photos = {}, {}
        for family in ("mit", "gros"):
            label = f"{family}/{encoding}"
            for role, score in groups[label]["rows"].items():
                identity = f"{family}-{role}"
                rows[identity] = score
                photo = archive(base, f"{STUDY}/inputs/{label}/{role}.{encoding}",
                                sources[family][encoding][role]["input"])
                photos[identity] = {"reference": photo}
        summary = {field: ranks(rows, field) for field in ("raw", "clipped")}
        key = f"shared/{encoding}"
        result[key] = dict(rows=rows, ranks=summary, images=write_witness(base,out,key,target,photos,rows,summary["raw"]))
    return result


def run(base, out):
    timer = monotonic()
    old = json_from(base / PARENT_DIR / "results.json", PARENT)
    samples, ledger = training_set(base)
    assert ledger == old["enrollment"]
    model = fit(samples)
    out.mkdir()
    controls, author, pressure = diagnostics(base, model, old)
    groups = overlap(base, out, model)
    combined = combine_sources(base, out, groups)
    control_rank = {family: {field: ranks(rows, field) for field in ("raw","clipped")}
                    for family, rows in controls.items()}
    all_positives = {f"{family}/{key}": v for family, rows in controls.items() for key, v in rows.items()
                     if key.endswith("-on")}
    mixed = {family: {field:ranks(rows | all_positives, field) for field in ("raw","clipped")}
             for family,rows in pressure.items()}
    model_digest = sha256(np.concatenate((model[0], model[1], model[2]["paired"].ravel()))
                          .astype("<f8").tobytes()).hexdigest()
    report = dict(controls=controls, control_rank=control_rank, author=author, pressure=pressure,
                  stress_rank=mixed, near_overlap=groups, shared_source=combined, model=model_digest,
                  protocol=digest(HERE / "warmth-order-before-clip-protocol.md"),
                  code=digest(Path(__file__)))
    save_json(out / "results.json", report)
    if monotonic()-timer > 240.:
        raise TimeoutError("Exceeded the recorded CPU wall-clock budget")
    print({k: [round(v["ranks"]["raw"]["gap"],6) if "gap" in v["ranks"]["raw"] else None,
               len(v["ranks"]["raw"]["reversals"])] for k,v in (groups | combined).items()}, flush=True)


def audit(a, b):
    files = fingerprint(a)
    assert files == fingerprint(b)
    r = json.loads((a / "results.json").read_bytes())
    assert r["code"] == digest(Path(__file__))
    assert r["protocol"] == digest(HERE / "warmth-order-before-clip-protocol.md")
    output_groups = r["near_overlap"] | r["shared_source"]
    pairs = [(row["rows"], row["ranks"]) for row in output_groups.values()]
    pairs.extend((row, r["control_rank"][key]) for key, row in r["controls"].items())
    all_positives = {f"{family}/{key}": v for family, rows in r["controls"].items() for key, v in rows.items()
                     if key.endswith("-on")}
    pairs.extend((row | all_positives,r["stress_rank"][key]) for key,row in r["pressure"].items())
    for rows, table in pairs:
        for field, result in table.items():
            audit_rank(rows,field,result)
    for key,row in output_groups.items():
        if row["images"] is None:
            continue
        score_a, score_b = [row["rows"][role]["raw"] for role in row["ranks"]["raw"]["worst_pair"]]
        for role, checksums in row["images"].items():
            if role == "plate":
                assert digest(a / key / "comparison.png")==checksums
                continue
            for variant, sha in checksums.items():
                assert digest(a / key / role / (variant.replace("_","-")+".png")) == sha
        if score_a >= score_b:
            negative, positive = row["ranks"]["raw"]["worst_pair"]
            assert row["images"][negative]["cast_priority"] == row["images"][positive]["cast_priority"]
            assert row["images"][negative]["edit_priority"] == row["images"][positive]["edit_priority"]
    print({"identical_files":len(files),"rank_tables_verified":2*len(pairs)},flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeat", type=Path)
    args = parser.parse_args()
    if args.repeat:
        audit(args.output,args.repeat)
    else:
        run(args.base,args.output)
