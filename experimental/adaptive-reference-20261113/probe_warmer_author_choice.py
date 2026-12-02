"""Validate two published author revisions and test their actual workbench response."""

from argparse import ArgumentParser
from hashlib import sha1
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image
import torch

from audit_variable_lighting_author_warmth import compare, standard_xmp
from probe_gros_local_editor_channel import serving
from probe_portrait_published_edits import diagnose_alignment, history
from probe_portrait_warmth_only import load, read_targets, save_json
from probe_reference_relative_cast import digest, json_from
from probe_target_mirror_chroma import panel
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13, stable
from triplet_color import to_srgb
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, linear_rgb
from probe_paired_style_response import REGIONS, put


COHORT = {"warm": ("base", "edit", "P1020943.RW2"),
          "portrait": ("complex", "simple", "20260929_0074.NEF")}
SHA = {
    "warm-base.jpg": "ac4186cf37e396ba1328fb77054c678231cbe5540ab0b6d63c206100f765c2d4",
    "warm-edit.jpg": "d433e3bb39e6d6f4d0101ed94857859c8081368b6c11bb934aeb2c132dbef794",
    "warm-base.xmp": "944fa7cdfdaa6151e814be93c62488f97c6c614b967b7c7a713338276aa8d418",
    "warm-edit.xmp": "74660453c54f0118808fc1e090a96ec4b69d7c807b7bae24f807881bd5e6e29f",
    "portrait-complex.jpg": "a1453b74821ae77abdd6c5bdb3bf4441e8379b9c73eb382b1baa9569a3391f5e",
    "portrait-simple.jpg": "255bc918ce296c64a6672c5d0285bc3fbd2a37aaf9b6e42023cdb867a3b4f88f",
    "portrait-complex.xmp": "edb37962c5b95acd15296f9ab6775972fbf3e23d2e044e28e36261a9d2e684cf",
    "portrait-simple.xmp": "90f502f1ef796833c41579f26af974063219b13412134faee1543e4e96ce238d",
}
JPEG_ID = {"warm-base": "801cad2291f822b22776849d10c950c039ee216c",
           "warm-edit": "27437179477d8ce50ce133ee9a77893d7ff1599e",
           "portrait-complex": "2613d0b80abaf05a3b44e1faf5a8e66fb7ef8a3a",
           "portrait-simple": "ad47c90276bb3d64e61915611a3c0368d000f20e"}
HERE = Path(__file__).resolve().parent
VERSIONS = {"13": research13, "stable": stable}


def access(source):
    sizes = {name: (source / name).stat().st_size for name in SHA}
    if sum(sizes.values()) > 4_500_000:
        raise ValueError("Fetched source bytes exceed budget")
    for name, sha in SHA.items():
        if digest(source / name) != sha:
            raise ValueError(f"Unexpected upload identity for {name}")
    return sizes


def embedded_match(raw, sidecar):
    # The legacy parser accepts one complete standard packet. Extension-backed history stays unverified.
    if b"HasExtendedXMP" in raw or b"http://ns.adobe.com/xmp/extension/" in raw:
        return dict(status="extended-unverified")
    try:
        packet, _, _ = standard_xmp(raw)
    except ValueError:
        return dict(status="no-standard-packet")
    other = history(packet)
    embedded_sources = other[0]["sources"]
    if embedded_sources and embedded_sources != sidecar[0]["sources"]:
        return dict(status="mismatch", sources=embedded_sources)
    if not other[0]["has_history"]:
        return dict(status="no-edit-history", sources=embedded_sources)
    changes = compare(sidecar, other)
    equal = (not changes["changed_instances"] and changes["mask_history_equal"]
             and sidecar[0]["order"] == other[0]["order"] and sidecar[0]["sources"] == other[0]["sources"])
    return dict(status="match" if equal else "mismatch", comparison=changes)


def inspect_group(source, family):
    first, second, original_name = COHORT[family]
    images, histories, proof, profiles = {}, {}, {}, {}
    for role in (first, second):
        name = f"{family}-{role}"
        path = source / f"{name}.jpg"
        data = path.read_bytes()
        if sha1(data).hexdigest() != JPEG_ID[name]:
            raise ValueError(f"JPEG hash differs from published URL: {name}")
        with Image.open(path) as photo:
            if photo.format != "JPEG":
                raise ValueError(f"Expected JPEG: {name}")
            decoded, profiles[role] = to_srgb(photo)
            images[role] = np.asarray(decoded)
        histories[role] = history((source / f"{name}.xmp").read_bytes())
        proof[role] = embedded_match(data, histories[role])
    alignment = diagnose_alignment(images[first], images[second])
    same_source = all(item[0]["has_history"] and [original_name] == item[0]["sources"]
                      for item in histories.values())
    coordinate_match = (alignment["same_coordinates"] and alignment["phase_response"] >= .10
                        and max(map(abs, alignment["shift"])) <= 2.)
    accepted = (coordinate_match and same_source
                and all(row["status"] not in ("mismatch", "extended-unverified") for row in proof.values()))
    facts = dict(raw=original_name, same_source=same_source, profiles=profiles, embedded=proof, alignment=alignment,
                 changes=compare(histories[first], histories[second]),
                 effective={role: value[0] for role, value in histories.items()}, admitted=accepted)
    return images, facts


def readings(first, last, original=None):
    names = [first, last] if original is None else [first, last, original]
    support = np.logical_and.reduce([np.all((a >= 16) & (a <= 239), axis=-1) for a in names])
    coverage = float(support.mean())
    report = dict(coverage=coverage, count=int(support.sum()), evidence=False)
    if coverage < .5:
        return report
    a, b = [pic[support].astype(np.int16) for pic in (first, last)]
    d = b-a
    log_a, log_b = (np.log(linear_rgb(pic[:, (0, 2)])) for pic in (a,b))
    red_blue = float(np.median(d[:, 0]-d[:, 2]))
    hue = float(np.median((log_b[:, 0]-log_b[:, 1]) - (log_a[:, 0]-log_a[:, 1])))
    report.update(luma_delta=float(np.median(d @ WEIGHTS)/10000),
                  rb_delta=red_blue, log_rb_delta=hue,
                  evidence=bool(abs(hue) >= .01 and abs(red_blue) >= 1. and np.sign(hue) == np.sign(red_blue)))
    if original is not None:
        orig = original.astype(np.int16)
        variants = {}
        for label, frame in (("first",first),("second",last)):
            diff = (frame.astype(np.int16) - orig) @ WEIGHTS
            variants[label] = dict(luma_mae=float(np.abs(diff).mean()/10000),
                                   clip=int(np.any((frame == 255) & (original != 255),axis=2).sum()))
        report["relative_to_target"] = variants
    return report


def score_all(out, names, photos, targets, exports, create_boards=False):
    bounds = json_from(BOUNDS, REGIONS)
    report = {}
    for key, (family, target_name) in names.items():
        target = targets[target_name]
        first, second, _ = COHORT[family]
        reference = readings(photos[family][first], photos[family][second])
        zones = ("whole","cheek_left","cheek_right","screen_left","screen_right") if target_name == "gros" else ("whole","cheek")
        versions = {}
        board = {"reference": photos[family], "target": {"original": target}}
        for version, receipt in exports.items():
            target_sha = receipt["targets"][key]
            same = read_export(out / version / f"identity-{target_sha}.png", receipt["identities"][target_sha], target.shape)
            np.testing.assert_array_equal(same, target)
            frames = [read_export(out/version/"cases"/key/f"{role}.png", receipt["outputs"][key][role]["output"], target.shape)
                      for role in (first, second)]
            board[version] = dict(zip((first, second), frames, strict=True))
            rows = {}
            for zone in zones:
                areas = (target, *frames) if zone == "whole" else tuple(crop(image,target_name,zone,bounds)
                                                                       for image in (target,*frames))
                result = readings(*areas[1:], areas[0])
                result["follows_reference"] = bool(reference["evidence"] and result["evidence"]
                                                  and np.sign(reference["log_rb_delta"]) == np.sign(result["log_rb_delta"]))
                rows[zone] = result
            versions[version] = rows
        path = out/"comparisons"/f"{key}.png"
        if create_boards:
            path.parent.mkdir(exist_ok=True)
            panel(path, board)
        report[key] = dict(reference=reference, target=target_name, versions=versions, board=digest(path))
    return report


def run(base, source, out):
    start = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    sizes = access(source)
    inspected = {family: inspect_group(source,family) for family in COHORT}
    admitted = {family: images for family,(images,row) in inspected.items() if row["admitted"]}
    targets = {name: load(base,out,receipt) for name,receipt in read_targets(base)[0].items()}
    out.mkdir()
    inputs = {}
    inputs["targets"] = {name: put(out/"inputs"/f"{name}.png",photo) for name,photo in targets.items()}
    inputs["references"] = {family: {role: put(out/"inputs"/f"{family}-{role}.png",photo)
                                     for role,photo in images.items()} for family,images in admitted.items()}
    cases, names = {}, {}
    for family, references in inputs["references"].items():
        for name,sha in inputs["targets"].items():
            key = f"{family}-{name}"
            names[key] = (family,name)
            cases[key] = Case(Picture(out/"inputs"/f"{name}.png",sha),
                              {role:Picture(out/"inputs"/f"{family}-{role}.png",digest) for role,digest in references.items()}, {})
    exports = {}
    for version, factory in VERSIONS.items():
        if cases:
            folder = out/version
            with serving(factory(folder/"session")) as server:
                exports[version] = export_cases(server,folder,cases)
                if version == "13":
                    record_routes(folder/"session",exports[version])
    save_json(out/"results.json", dict(files={name:dict(bytes=sizes[name],sha=sha) for name,sha in SHA.items()},
                                     inspections={key: row for key,(_,row) in inspected.items()},
                                     receipts=exports, inputs=inputs, names=names,
                                     scores=score_all(out,names,admitted,targets,exports,create_boards=True),
                                     script=digest(Path(__file__)),protocol=digest(HERE/"warmer-author-choice-protocol.md")))
    if monotonic()-start > 360.:
        raise TimeoutError("Exceeded experiment budget")
    print({name: row["admitted"] for name,(_,row) in inspected.items()},flush=True)


def audit(a,b):
    hashes = fingerprint(a)
    assert hashes == fingerprint(b)
    data = json.loads((a/"results.json").read_bytes())
    assert data["script"] == digest(Path(__file__))
    assert data["protocol"] == digest(HERE/"warmer-author-choice-protocol.md")
    images = {}
    for key,refs in data["inputs"]["references"].items():
        images[key] = {}
        for role,sha in refs.items():
            path = a/"inputs"/f"{key}-{role}.png"
            assert digest(path) == sha
            with Image.open(path) as photo:
                images[key][role] = np.asarray(photo)
    targets = {}
    for target,sha in data["inputs"]["targets"].items():
        path = a/"inputs"/f"{target}.png"
        assert digest(path) == sha
        with Image.open(path) as photo:
            targets[target] = np.asarray(photo)
    assert data["scores"] == score_all(a,data["names"],images,targets,data["receipts"])
    count = 0
    bounds = json_from(BOUNDS, REGIONS)
    def check_chroma(first, second, origin, measured):
        photos = (first, second, origin) if origin is not None else (first, second)
        support = np.min(np.stack(photos),axis=(0,3)) >= 16
        support &= np.max(np.stack(photos),axis=(0,3)) <= 239
        assert measured["count"] == int(np.count_nonzero(support))
        if "log_rb_delta" in measured:
            f, s = (linear_rgb(image[support][:, (0,2)]) for image in (first, second))
            ratio = (s[:,0]*f[:,1])/(s[:,1]*f[:,0])
            np.testing.assert_allclose(np.median(np.log(ratio)), measured["log_rb_delta"], atol=1e-10, rtol=0)
    for key,(family,_) in data["names"].items():
        first,second,_ = COHORT[family]
        a_ref,b_ref = (images[family][role] for role in (first,second))
        check_chroma(a_ref,b_ref,None,data["scores"][key]["reference"])
        for version, receipt in data["receipts"].items():
            target_name = data["scores"][key]["target"]
            target = targets[target_name]
            ends = [read_export(a/version/"cases"/key/f"{role}.png", receipt["outputs"][key][role]["output"], target.shape)
                    for role in (first,second)]
            for zone, measured in data["scores"][key]["versions"][version].items():
                photos = (*ends, target) if zone == "whole" else tuple(crop(image,target_name,zone,bounds)
                                                                        for image in (*ends,target))
                check_chroma(*photos, measured)
                count += 1
    print({"identical_files":len(hashes),"case_count":len(data["scores"]),"independent_output_zones":count},flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--repeat",type=Path)
    args = parser.parse_args()
    if args.repeat:
        audit(args.out,args.repeat)
    else:
        run(args.base,args.source,args.out)
