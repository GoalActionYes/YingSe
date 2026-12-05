"""Compare a signed Lightroom parent preview with its published earlier file."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import c2pa
import numpy as np
import torch

from probe_commons_authored_portrait_replay import admit, regions, replay
from probe_gros_local_editor_channel import serving
from probe_paired_style_response import put
from probe_portrait_warmth_only import load, read_targets
from probe_reference_signed_parent import color_parent, comparison, decode, digest, read_frozen
from probe_social_signed_edit_profile import BINDING, OFFICIAL, inspect, pinned_media, root_context
from probe_target_mirror_chroma import CHECKPOINT, panel
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export
from reference_color_app.server import make_server
from segment import Segmenter
from spatial_workbench import make_spatial_workbench


FILES = {
    "crater-lake-cr.jpg": (618091, "24687b5fd298d3843319359f774f4504047236a4"),
    "crater-lake.jpeg": (730786, "57f2d1b77660cfed9c5943522adefe2b568f4eee"),
    "car-es-Ps-Cr.jpg": (580124, "cf50babb40001b73750d7bace7e795a18f1c6d82"),
}
MANIFEST_SHA = "a5c03c2d08b3811584675a541cf3e8816f376a056ce6c154425fec04bc8eb435"
PROTOCOL = Path(__file__).with_name("contentauth-real-edit-protocol.md")


def read_external(current, manifest, ctx):
    with c2pa.Reader("image/jpeg", BytesIO(current), manifest_data=manifest, context=ctx) as reader:
        record = json.loads(reader.json())
        active = record["manifests"][record["active_manifest"]]
        checks = record["validation_results"]["activeManifest"]
        successes = {item["code"] for item in checks.get("success", [])}
        failures = {item["code"] for item in checks.get("failure", [])}
        actions, identifier = color_parent(active)
        binding = BINDING <= successes and not failures.difference({"signingCredential.untrusted"})
        trusted = binding and record["validation_state"] == "Trusted" and not failures and (
            "signingCredential.trusted" in successes)
        row = dict(state=record["validation_state"], embedded=reader.is_embedded(), binding=binding,
                   trusted=trusted, failures=sorted(failures), actions=actions,
                   unique_linked_parent=bool(identifier))
        if not binding or not identifier:
            return row, None
        with BytesIO() as preview:
            reader.resource_to_stream(identifier, preview)
            contents = preview.getvalue()
        return dict(row, preview_sha256=digest(contents), preview_bytes=len(contents)), contents


def export(out, source, variants, cases):
    receipts = {}
    for arm in ("stable", "spatial"):
        path = out / arm
        if arm == "stable":
            worker = make_server(path / "session")
        else:
            worker = make_spatial_workbench(path / "session", enhanced=True)
            if worker.store.engine.checkpoint_sha != CHECKPOINT:
                worker.server_close()
                raise ValueError("Wrong frozen 13 checkpoint")
        with serving(worker) as server:
            receipts[arm] = export_cases(server, path, cases)

    frames = {}
    for name in source:
        frames[name] = {}
        for arm, receipt in receipts.items():
            frames[name][arm] = {}
            for state in variants:
                record = receipt["outputs"][name][state]
                path = out / arm / "cases" / name / f"{state}.png"
                frames[name][arm][state] = read_export(path, record["output"], tuple(record["shape"]))
    return frames, receipts


def score(assets, original, masks):
    def error(a, b, mask):
        return float(np.abs(a[mask].astype(np.int16) - b[mask]).mean())
    rows = {}
    for zone in ("whole", "face", "pale"):
        mask = masks[zone]
        count = int(mask.sum())
        if count < 256:
            rows[zone] = {"pixels": count, "available": False}
            continue
        rows[zone] = dict(pixels=count, available=True,
                          stable_off_mae=error(assets["stable"]["off"], original, mask),
                          spatial_off_mae=error(assets["spatial"]["off"], original, mask))
        if "parent" in assets and "earlier" in assets:
            rows[zone].update(replay_mae=error(assets["parent"], assets["earlier"], mask),
                              earlier_edit_mae=error(assets["earlier"], original, mask),
                              parent_edit_mae=error(assets["parent"], original, mask))
    return rows


def run(base, source, out, reverse):
    started = monotonic()
    torch.set_num_threads(4)
    photos = {name: pinned_media(source / name, *identity) for name, identity in FILES.items()}
    manifest = read_frozen(source / "crater-lake-cr.c2pa", MANIFEST_SHA)
    trust = base / "social-signed-profile-source-20261204/C2PA-TRUST-LIST.pem"
    original, current, car = (photos[key] for key in ("crater-lake.jpeg", "crater-lake-cr.jpg", "car-es-Ps-Cr.jpg"))
    with root_context(trust, OFFICIAL) as ctx:
        lineage, preview = read_external(current, manifest, ctx)
        earlier, _ = inspect(original, ctx)
        control, _ = inspect(car, ctx)
    if not preview:
        raise ValueError("Linked parent unavailable after initial admission")
    quality, (parent, before, after) = comparison(original, current, preview)
    geometry = {"earlier": admit(before, after), "parent": admit(parent, after)}
    use_preview = quality["matched"] and all(item[1] for item in geometry.values())

    out.mkdir(parents=True)
    variants = {name: Picture(out / "inputs" / f"{name}.png", put(out / "inputs" / f"{name}.png", decode(data)))
                for name, data in (("off", original), ("on", current))}
    preview_sha = put(out / "inputs" / "parent.png", parent)
    target_records, _ = read_targets(base)
    targets = {name: load(base, out, target_records[name]) for name in sorted(target_records, reverse=reverse)}
    cases = {}
    for name, pixels in targets.items():
        path = out / "inputs" / f"{name}.png"
        cases[name] = Case(Picture(path, put(path, pixels)), variants, {})
    results, receipts = export(out, targets, variants, cases)

    segmenter = Segmenter()
    measurements, exports, pictures = {}, {}, {}
    try:
        for name, target in targets.items():
            frames = results[name]
            estimates, fit = {}, {}
            for arm, donor in (("earlier", before), ("parent", parent)):
                if use_preview:
                    frame, fit[arm] = replay(donor, after, target)
                    if frame is not None:
                        frames[arm] = frame
                        estimates[arm] = put(out / f"{name}-{arm}.png", frame)
            exports[name] = dict(fit=fit, estimated=estimates)
            measurements[name] = score(frames, target, regions(segmenter, target))
            pictures[name] = {"target": target, "1.3": frames["stable"]["on"], "13": frames["spatial"]["on"],
                              **{k: frames[k] for k in ("earlier", "parent") if k in frames}}
    finally:
        segmenter.close()

    panel(out / "compare.png", dict(sorted(pictures.items())))
    input_hashes = {name: digest(data) for name, data in photos.items()}
    report = dict(files=input_hashes, manifest=MANIFEST_SHA, lineage=lineage, earlier=earlier,
                  photoshop_control=control, parent_check=quality, geometry=geometry,
                  used_offline_preview=use_preview, automatic_admission=lineage["trusted"] and use_preview,
                  preview_png=preview_sha, exports=exports, baseline_exports=receipts,
                  measurements=measurements, checkpoint=CHECKPOINT, trust=OFFICIAL,
                  protocol=digest(PROTOCOL.read_bytes()), code=digest(Path(__file__).read_bytes()))
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if monotonic() - started > 360:
        raise TimeoutError("Exceeded preregistered budget")
    print(json.dumps(dict(trusted=lineage["trusted"], parent=quality,
                          geometry={key: flag for key, (_, flag) in geometry.items()},
                          estimates={key: sorted(entry["estimated"]) for key, entry in exports.items()})), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.source, args.out, args.reverse)
