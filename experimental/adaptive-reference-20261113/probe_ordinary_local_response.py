"""Apply the frozen local response bound to ordinary two-workbench exports."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_author_contrast_local_response import controls, response_blend
from probe_authored_portrait_axis_limits import REPID, REPID_MASKS, checked_record
from probe_commons_authored_portrait_replay import admit, regions
from probe_lutbench_shared_look_coverage import measure
from probe_sage_gallery_colour_replay import CASES, MANIFEST_SHA, scored
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from segment import Segmenter
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).with_name("ordinary-local-response-protocol.md")
GALLERY = "sage-gallery-colour-replay-20261205-b"
GALLERY_RESULTS_SHA = "4f5838257df8013159a0bc008b58057fb6feaf172753e783547f38ec673a110e"
GALLERY_EXPORTS_SHA = "5405481292391466e5220e48b71eb6d062db2e1477109021470e048c81638d10"
GROUPS = {"gallery": tuple(sorted(CASES)), "repid": ("0804/original", "0804/plus25", "1831/original", "1831/plus25")}
PRESERVATION = {"face", "pale", "skin", "neutral", "light_skin", "light_material"}
ARMS = ("stable", "13")


def inputs(base, order):
    sources = base / "sage-gallery-source-20261205"
    manifest = checked_json(sources / "manifest.json", MANIFEST_SHA)
    files = {row["file"]: row["sha256"] for row in manifest}
    gallery = base / GALLERY
    normal = checked_json(gallery / "baseline.json", GALLERY_EXPORTS_SHA)
    repid = checked_record(base, "repid_exports")
    for key in order:
        group, token = key.split("/", 1)
        if group == "gallery":
            target, ref = (f"{token}_{r}.jpg" for r in ("content", "reference"))
            original = checked_rgb(sources / target, files[target])
            check = {"original": files[target], "reference": digest(sources / ref), "versions": {}}
            if check["reference"] != files[ref]:
                raise ValueError(f"Changed gallery reference: {token}")
            images = {}
            for arm in ARMS:
                expected = normal[arm][token]
                check["versions"][arm] = expected
                fileset = {short: checked_rgb(gallery / token / f"{arm}-{name}.png", expected[name])
                           for short, name in (("off", "identity"), ("on", "export"))}
                images[arm] = fileset
        else:
            subject, phase = token.split("/")
            source = base / REPID
            donor = "0804" if subject == "1831" else "1831"
            subject_sha = repid["input"][subject]["original"]["png"]
            donor_sha = repid["input"][donor][phase]["png"]
            original = checked_rgb(source / "inputs" / f"{subject}-original.png", subject_sha)
            if digest(source / "inputs" / f"{donor}-{phase}.png") != donor_sha:
                raise ValueError(f"Changed REPID reference: {token}")
            images, check = {}, {"original": subject_sha, "reference": donor_sha, "versions": {}}
            for arm in ARMS:
                record = repid["workbenches"][arm]
                state = record["outputs"][subject][phase]
                if record["targets"][subject] != subject_sha or state["reference"] != donor_sha:
                    raise ValueError(f"REPId export pair differs in {token} {arm}")
                identity = record["identities"][subject_sha]
                frames = {"off": checked_rgb(source / arm / f"identity-{subject_sha}.png", identity),
                          "on": checked_rgb(source / arm / "cases" / subject / f"{phase}.png", state["output"])}
                images[arm] = frames
                check["versions"][arm] = {"identity": identity, "export": state["output"]}
        if any(frame.shape != original.shape for arm in images.values() for frame in arm.values()):
            raise ValueError(f"Workbenches disagree on dimensions: {key}")
        for item in images.values():
            np.testing.assert_array_equal(item["off"], original)
        yield key, original, images, check


def score_groups(base, out, generated):
    sources = base / "sage-gallery-source-20261205"
    manifest = {row["file"]: row["sha256"] for row in checked_json(sources / "manifest.json", MANIFEST_SHA)}
    archived = checked_json(base / GALLERY / "results.json", GALLERY_RESULTS_SHA)
    repid = checked_record(base, "repid_report")
    if archived["strength"] != STRENGTH or repid["strength"] != STRENGTH:
        raise ValueError("Strength differs between workbench runs")
    repid_rows = repid["pairs"]
    segmenter = Segmenter()
    figures, scores, tallies = {}, {}, {name: {"scored": 0, "full": {arm: 0 for arm in
                                        ("stable", "13", "local", "uniform")}, "new_full": [], "qualified_use": [],
                                        "face_or_pale_worse": [], "face_or_pale_improved": []} for name in GROUPS}
    try:
        for key, row in generated.items():
            group, token = key.split("/", 1)
            source = Path(out) / key
            original = checked_rgb(source / "original.png", row["original"])
            photos = {arm: checked_rgb(source / f"{arm}.png", identity) for arm, identity in row["out"].items()}
            if group == "gallery":
                photo = f"{token}_result.jpg"
                published = checked_rgb(sources / photo, manifest[photo])
                _, aligned = admit(original, published)
                if aligned != archived["cases"][token]["aligned"]:
                    raise ValueError(f"Archived alignment changed in {key}")
                if not aligned:
                    scores[key] = {"aligned": False, "reason": "different target and published dimensions"}
                    figures[key] = {"ungraded": original, **photos}
                    continue
                expected = finish_spatial(original, published, STRENGTH)
                area_masks = {item: mask for item, mask in regions(segmenter, original).items()
                              if item in ("whole", "face", "pale")}
                values = {arm: scored(frame, original, expected, area_masks) for arm, frame in photos.items()}
                for arm in ARMS:
                    if values[arm] != archived["cases"][token]["metrics"][arm]:
                        raise ValueError(f"Archived gallery score changed in {key}/{arm}")
            else:
                subject, phase = token.split("/")
                if phase == "original":
                    expected = original
                else:
                    expected = checked_rgb(base / REPID / subject / "desired.png", repid_rows[subject]["files"]["desired"])
                mask_file = base / REPID / subject / "areas.npz"
                if digest(mask_file) != REPID_MASKS[subject]:
                    raise ValueError(f"Changed RePID mask identity: {subject}")
                with np.load(mask_file, allow_pickle=False) as layers:
                    area_masks = {region: layers[region] for region in layers.files}
                values = {}
                for arm, frame in photos.items():
                    scores_by_region = {region: measure(frame, original, expected, mask)
                                        for region, mask in area_masks.items()}
                    available = {region: row for region, row in scores_by_region.items() if row["available"]}
                    values[arm] = {"regions": scores_by_region, "joint": bool(available) and passed_image(available)}
            figures[key] = {"ungraded": original, **photos, "comparison": expected}
            scores[key] = {"aligned": True, "scores": values}
            baseline = values["13"]["regions"]
            proposed = values["local"]["regions"]
            previous_passed = {zone for zone, m in baseline.items() if passed_image({zone: m})}
            now_passed = {zone for zone, m in proposed.items() if passed_image({zone: m})}
            lost = sorted(previous_passed - now_passed)
            recovered = sorted(now_passed - previous_passed)
            scores[key].update({"new_failed_regions": lost, "new_passed_regions": recovered})
            changes = {zone: baseline[zone]["mae"] - proposed[zone]["mae"] for zone in PRESERVATION & set(baseline)
                       if baseline[zone]["available"] and proposed[zone]["available"]}
            wins = {zone: amount for zone, amount in changes.items() if amount >= 1}
            losses = {zone: amount for zone, amount in changes.items() if amount <= -1}
            group_stat = tallies[group]
            group_stat["scored"] += 1
            for arm, item in values.items():
                group_stat["full"][arm] += int(item["joint"])
            if values["local"]["joint"] and not values["13"]["joint"]:
                group_stat["new_full"].append(token)
            if wins:
                group_stat["face_or_pale_improved"].append(token)
            if losses:
                group_stat["face_or_pale_worse"].append(token)
            if wins and not lost and "whole" in now_passed:
                group_stat["qualified_use"].append(token)
            print(key, {arm: item["joint"] for arm, item in values.items()}, "losses", lost, "improvement", wins,
                  "worsened", losses, flush=True)
    finally:
        segmenter.close()
    charts = {name: panel(out / f"{name}-compare.png", {key: figure for key, figure in sorted(figures.items())
                    if key.startswith(name + "/")}) for name in GROUPS}
    return scores, tallies, charts


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    stages = controls()
    order = sorted(f"{group}/{case}" for group, cases in GROUPS.items() for case in cases)
    generated = {}
    for key, original, images, proof in inputs(base, reversed(order) if reverse else order):
        local, uniform, support = response_blend(images["stable"], images["13"])
        folder = out / key
        folder.mkdir(parents=True)
        paths = {arm: save(folder / f"{arm}.png", frame) for arm, frame in
                 (("stable", images["stable"]["on"]), ("13", images["13"]["on"]), ("local", local),
                  ("uniform", uniform))}
        generated[key] = {"sources": proof, "support": support, "out": paths, "original": save(folder / "original.png", original)}
    json_to(out / "predictions.json", generated)
    scores, counts, charts = score_groups(base, out, generated)
    elapsed = monotonic() - start
    if elapsed > 300:
        raise TimeoutError("Exceeded fixed five-minute budget")
    json_to(out / "results.json", {"script": digest(Path(__file__)), "protocol": digest(PROTOCOL),
                                   "cases": scores, "counts": counts, "charts": charts,
                                   "controls": stages, "predictions": digest(out / "predictions.json")})
    print("Counts", counts, "secs", round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
