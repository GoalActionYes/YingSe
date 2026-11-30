"""Qualify two published portrait edits and replay approved pairs in both workbenches."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
from time import monotonic
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image
import torch

from audit_playraw_sky_xmp import DERIVED, DT, RDF, payload
from audit_variable_lighting_author_warmth import compare, standard_xmp
from probe_global_warm_light_look_overlap import cohorts
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13, stable
from triplet_color import to_srgb


SETS = {"linus": "20220629_Linus_150.ARW", "cinematic": "DSC05065.ARW"}
ROLES = ("first", "second")
SOURCE_BOXES = {"cheek": (.52, .48, .58, .54), "shirt": (.31, .73, .43, .78),
                "graffiti": (.12, .39, .19, .45)}
BUDGET = 360
LUMA = np.array([.2126, .7152, .0722], dtype=np.float32)


def history(packet):
    doc = ElementTree.fromstring(packet.rstrip(b"\0"))
    descriptions = list(doc.iter(RDF + "Description"))
    nodes = [node for node in descriptions if DT + "history_end" in node.attrib]
    if len(nodes) != 1:
        names = {node.get(DERIVED) for node in descriptions if node.get(DERIVED) is not None}
        return {"sources": sorted(names), "has_history": False}, {}, []
    node, = nodes
    end = int(node.attrib[DT + "history_end"])
    fields = ("params", "blendop_params")
    effective = {}
    masks = [dict(step.attrib) for step in node.findall(f"./{DT}masks_history/{RDF}Seq/{RDF}li")]
    for row in node.findall(f"./{DT}history/{RDF}Seq/{RDF}li"):
        attrs = {name.removeprefix(DT): value for name, value in row.attrib.items()}
        step = int(attrs["num"])
        if step >= end:
            continue
        key = f'{attrs["operation"]}/{attrs["multi_priority"]}'
        if key in effective and effective[key]["step"] >= step:
            raise ValueError("Effective history order changed")
        digests = {field: sha256(payload(attrs[field])).hexdigest() for field in fields}
        effective[key] = dict(digests, step=step, enabled=attrs["enabled"] == "1",
                              module_version=attrs["modversion"], blend_version=attrs["blendop_version"])
    return {"sources": [node.get(DERIVED)], "has_history": True, "end": end, "masks": len(masks),
            "enabled": sum(row["enabled"] for row in effective.values()),
            "order": [node.get(DT + key) for key in ("iop_order_version", "iop_order_list")]}, effective, masks


def inspect(source, entries, name):
    captures, sidecars, profiles, corroboration = {}, {}, {}, {}
    for role in ROLES:
        key = f"{name}-{role}"
        jpeg = source / f"{key}.jpg"
        raw = jpeg.read_bytes()
        cdn_sha = Path(entries[jpeg.name]["url"]).stem
        if sha1(raw).hexdigest() != cdn_sha:
            raise ValueError(f"Published JPEG identity changed: {key}")
        with Image.open(jpeg) as picture:
            if picture.format != "JPEG" or not picture.info.get("icc_profile"):
                raise ValueError("Published endpoint must be an ICC tagged JPEG")
            image, profiles[role] = to_srgb(picture)
            captures[role] = np.asarray(image)
        sidecars[role] = history((source / f"{key}.xmp").read_bytes())
        embedded, _, _ = standard_xmp(raw)
        in_jpeg = history(embedded)
        corroboration[role] = dict(source=in_jpeg[0]["sources"], has_history=in_jpeg[0]["has_history"])
        if in_jpeg[0]["has_history"]:
            differences = compare(sidecars[role], in_jpeg)
            corroboration[role].update(differences)
            if differences != dict(changed_instances={}, mask_history_equal=True) or (
                    in_jpeg[0]["order"] != sidecars[role][0]["order"]):
                raise ValueError(f"Embedded editing history disagrees with sidecar: {key}")
        if in_jpeg[0]["sources"] and in_jpeg[0]["sources"] != [SETS[name]]:
            raise ValueError(f"Embedded source differs from fixed source: {key}")

    same_source = all(item[0]["sources"] == [SETS[name]] for item in sidecars.values())
    alignment = diagnose_alignment(*captures.values())
    audit = dict(profiles=profiles, matching_sidecar_sources=same_source,
                 embedded=corroboration, sidecars={role: row[0] for role, row in sidecars.items()},
                 differences=compare(*sidecars.values()), alignment=alignment,
                 accepted=bool(same_source and alignment["same_coordinates"]))
    return captures, audit


def diagnose_alignment(first, second):
    if first.shape != second.shape:
        return dict(shapes=[list(first.shape), list(second.shape)], same_coordinates=False)
    h, w = first.shape[:2]
    smooth = [cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255,
                              (0, 0), 1.5) for img in (first, second)]
    inner = [np.ascontiguousarray(img[h//10:h-h//10, w//10:w-w//10]) for img in smooth]
    gradients = [np.stack([cv2.Sobel(img, cv2.CV_32F, 1, 0),
                           cv2.Sobel(img, cv2.CV_32F, 0, 1)]).reshape(-1) for img in inner]
    norms = [float(np.linalg.norm(grad)) for grad in gradients]
    similarity = float(gradients[0] @ gradients[1]) / (norms[0] * norms[1])
    window = cv2.createHanningWindow(inner[0].shape[::-1], cv2.CV_32F)
    shift, response = cv2.phaseCorrelate(*inner, window)
    return dict(shape=list(first.shape), gradient_cosine=similarity, shift=list(shift),
                phase_response=response, same_coordinates=similarity >= .90)


def stats(first, second, masks):
    results = {}
    for name, mask in masks.items():
        initial, changed = [frame[mask].astype(np.int16) for frame in (first, second)]
        delta = changed - initial
        results[name] = dict(pixels=len(initial), mae=float(np.abs(delta).mean()),
                             rgb_delta=np.median(delta, axis=0).tolist(),
                             luma_delta=float(np.median(delta @ LUMA)),
                             chroma=[float(np.ptp(pixels, axis=1).mean()) for pixels in (initial, changed)],
                             red_minus_blue_delta=float(np.median(delta[:, 0] - delta[:, 2])))
    return results


def source_areas(frame):
    h, w = frame.shape[:2]
    masks = {"whole": np.ones((h, w), dtype=bool)}
    for name, (x0, y0, x1, y1) in SOURCE_BOXES.items():
        zone = np.zeros((h, w), dtype=bool)
        zone[round(h*y0):round(h*y1), round(w*x0):round(w*x1)] = True
        masks[name] = zone
    return masks


def load_sources(source, manifest):
    rows = json.loads(manifest.read_bytes())
    entries = {row["file"]: row for row in rows}
    if set(entries) != {f"{name}-{role}.{ext}" for name in SETS for role in ROLES for ext in ("jpg", "xmp")}:
        raise ValueError("Unexpected source cohort")
    if len(rows) != 8 or sum(row["bytes"] for row in rows) > 5_000_000:
        raise ValueError("Source cohort exceeds budget")
    for row in rows:
        path = source / row["file"]
        if path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
            raise ValueError(f"Frozen source changed: {path}")
    return entries


def run(base, source, manifest, destination):
    started = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    entries = load_sources(source, manifest)
    inspections = {name: inspect(source, entries, name) for name in SETS}
    admitted = [name for name, (_, row) in inspections.items() if row["accepted"]]
    _, _, fallback, fallback_areas, _ = cohorts(base)["gros"]
    destination.mkdir()
    targets, cases = {}, {}
    for name in admitted:
        frames, _ = inspections[name]
        peers = [other for other in admitted if other != name]
        alternate = inspections[peers[0]][0]["first"] if peers else fallback
        areas = source_areas(alternate) if peers else fallback_areas
        folder = destination / name
        folder.mkdir()
        pictures = {role: Picture(folder / f"{role}.png", save(folder / f"{role}.png", pixels))
                    for role, pixels in frames.items()}
        path = folder / "target.png"
        cases[name] = Case(Picture(path, save(path, alternate)), pictures, {})
        targets[name] = (alternate, areas, peers[0] if peers else "gros-cold")
    replies = {}
    if cases:
        for arm, make in (("stable", stable), ("13", research13)):
            folder = destination / arm
            folder.mkdir()
            with serving(make(folder / "session")) as server:
                replies[arm] = export_cases(server, folder, cases)
                if arm == "13":
                    record_routes(folder / "session", replies[arm])

    output = {}
    for name, (target, areas, family) in targets.items():
        reference, _ = inspections[name]
        variants = {}
        for arm, receipt in replies.items():
            self_hash = receipt["identities"][cases[name].target.sha256]
            identity = destination / arm / f"identity-{cases[name].target.sha256}.png"
            np.testing.assert_array_equal(read_export(identity, self_hash, target.shape), target)
            variants[arm] = {role: read_export(destination / arm / "cases" / name / f"{role}.png",
                                               receipt["outputs"][name][role]["output"], target.shape)
                             for role in ROLES}
        board = panel(destination / name / "comparison.png",
                      {"reference": reference, "original": {"target": target}, **variants})
        output[name] = dict(target=family, board=board, source_regions=source_areas_summary(reference),
                            export_delta={key: stats(*by_role.values(), areas) for key, by_role in variants.items()})
    if monotonic() - started > BUDGET:
        raise TimeoutError("Exhausted source and output budget")
    json_to(destination / "results.json", dict(
        admitted=admitted, sources=entries, audit={name: row for name, (_, row) in inspections.items()},
        receipts=replies, comparison=output, script_sha256=digest(Path(__file__)),
        protocol_sha256=digest(Path(__file__).with_name("portrait-published-edits-protocol.md")),
    ))


def source_areas_summary(ordered_pair):
    first, second = ordered_pair.values()
    return stats(first, second, source_areas(first))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "source", "manifest", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    began = monotonic()
    run(args.base.absolute(), args.source.absolute(), args.manifest.absolute(), args.output.absolute())
    print(f"Elapsed: {monotonic() - began:.2f} seconds")
