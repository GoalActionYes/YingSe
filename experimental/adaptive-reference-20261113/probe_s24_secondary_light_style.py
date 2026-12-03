"""Compare ordinary references and paired style replay on mixed-light scenes."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
from urllib.request import ProxyHandler, build_opener

from fetch_s24_calibrated_pilot import API, MIB, REPO, REVISION, request, sha


SCENES = ("img_0002", "img_0014")
STYLES = (1, 2, 3)
PROTOCOL = Path(__file__).with_name("s24-secondary-light-style-protocol.md")


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def fetch(folder, proxy):
    opener = build_opener(ProxyHandler({"https": proxy})) if proxy else build_opener()
    jobs = {}
    for style in STYLES:
        role = f"srgb_images_style_{style}"
        catalog = json.loads(request(opener, f"{API}/tree/{REVISION}/train/{role}?limit=30", 32768))
        objects = {PurePosixPath(row["path"]).stem: row for row in catalog}
        for key in SCENES:
            row = objects[key]
            if row["path"] != f"train/{role}/{key}.jpg" or not 0 < row["size"] <= 3 * MIB:
                raise ValueError("Unexpected S24 object")
            jobs[f"{key}-{style}.jpg"] = row
    transfer = sum(row["size"] for row in jobs.values())
    if transfer > 18 * MIB:
        raise ValueError("S24 media budget exceeded")
    folder.mkdir()
    write(folder / "plan.json", dict(revision=REVISION, protocol_sha256=sha(PROTOCOL.read_bytes()),
                                      files=jobs, transfer_bytes=transfer))

    def retrieve(entry):
        name, row = entry
        data = request(opener, f"{REPO}/resolve/{REVISION}/{row['path']}", row["size"])
        if len(data) != row["size"] or sha(data) != row["lfs"]["oid"]:
            raise ValueError(f"Incorrect published identity: {name}")
        (folder / name).write_bytes(data)
        print(f"Verified {name}: {len(data)} bytes", flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(retrieve, jobs.items()))


def region_score(original, expected, off, on, mask):
    import numpy as np

    count = int(mask.sum())
    if count < 256:
        return dict(pixels=count, reason="low_support", passed=False)
    original, expected, off, on = (frame[mask].astype(np.float64) for frame in (original, expected, off, on))
    actual = on - off
    desired = expected - original
    edit = float(np.abs(desired).mean())
    energy = float(np.square(desired).sum())
    projection = float(np.sum(actual * desired) / energy) if energy else None
    errors = dict(off=float(np.abs(off - original).mean()),
                  on=float(np.abs(on - expected).mean()),
                  response=float(np.abs(actual - desired).mean()))
    graded = edit > 1.
    return dict(pixels=count, expected_change=edit, measured=graded, projection=projection,
                errors=errors, passed=max(errors.values()) <= 3. and (
                    not graded or projection is not None and .75 <= projection <= 1.25))


def run(assets, masks, out):
    from time import monotonic

    import numpy as np
    from PIL import Image
    import torch

    from probe_facd_range import dhash
    from probe_s24_calibrated_pilot import decode_image, light_info, small, structure_score, target_regions
    from probe_s24_donor_delta import matrix, render
    from probe_target_mirror_chroma import STRENGTH, digest, panel, save
    from probe_warmth_development_workbench import (
        Case, Picture, export_cases, read_export, record_routes, research13, serving,
    )
    from spatial_render import finish_spatial

    started = monotonic()
    torch.set_num_threads(4)
    plan = json.loads((assets / "plan.json").read_bytes())
    if STRENGTH != .8 or plan["revision"] != REVISION or plan["protocol_sha256"] != digest(PROTOCOL):
        raise ValueError("Unexpected input version or strength")

    def load(scene, style):
        path = assets / f"{scene}-{style}.jpg"
        row = plan["files"][path.name]
        if path.stat().st_size != row["size"] or digest(path) != row["lfs"]["oid"]:
            raise ValueError(f"Changed source: {path.name}")
        return decode_image(path)

    base = {key: load(key, 1) for key in SCENES}
    hash_distance = int(np.count_nonzero(dhash(base[SCENES[0]]) != dhash(base[SCENES[1]])))
    if hash_distance <= 10:
        raise ValueError("Frozen scenes may be near duplicates")
    out.mkdir()
    references = {}
    for key, donor in (SCENES, SCENES[::-1]):
        frames = base[donor], load(donor, 2), load(donor, 3)
        geometry = [structure_score(small(frames[0]), small(frame)) for frame in frames[1:]]
        same_shape = all(frame.shape == frames[0].shape for frame in frames)
        references[key] = dict(donor=donor, geometry=geometry, same_shape=same_shape)
    normal, pairs = out / "workbench", out / "paired"
    normal.mkdir()
    pairs.mkdir()
    cases = {}
    for key, entry in references.items():
        donor = entry["donor"]
        folder = out / "inputs" / key
        folder.mkdir(parents=True)
        path = folder / "target.png"
        target = Picture(path, save(path, base[key]))
        pictures, pairs_hash = {}, {}
        for style in STYLES:
            path = folder / f"style-{style}.png"
            donor_grade = base[donor] if style == 1 else load(donor, style)
            pictures[str(style)] = Picture(path, save(path, donor_grade))
            if entry["same_shape"] and (style == 1 or entry["geometry"][style - 2]["passed"]):
                pairs_hash[str(style)] = save(pairs / f"{key}-{style}.png",
                                              render(base[key], matrix(base[donor], donor_grade)))
        entry["paired_sha256"] = pairs_hash
        cases[key] = Case(target, pictures, {})
    with serving(research13(normal / "session")) as server:
        exported = export_cases(server, normal, cases)
        record_routes(normal / "session", exported)
    write(out / "export-receipt.json", dict(workbench=exported, references=references))

    prior = Path(__file__).parents[2] / "docs/research/2026-11-18-s24-mixed-light-evidence.json"
    masks_receipt = json.loads(prior.read_bytes())
    rows = {}
    for key, entry in references.items():
        target = base[key]
        mask_path, meta_path = masks / f"{key}.png", masks / f"{key}.json"
        frozen = masks_receipt["cases"][key]["files"]
        if digest(mask_path) != frozen["masks"]["sha256"] or digest(meta_path) != frozen["data"]["sha256"]:
            raise ValueError("Changed previously registered mask or metadata")
        with Image.open(mask_path) as mask:
            secondary = np.asarray(mask.convert("L")) != 0
        if secondary.shape != target.shape[:2]:
            raise ValueError(f"Mask and working pixels differ in size for {key}")
        regions = target_regions(target, secondary)
        selected = dict(whole=regions["whole"], neutral_proxy=regions["neutral_proxy"],
                        dominant=~secondary, secondary=secondary)
        baseline = {style: read_export(normal / "cases" / key / f"{style}.png",
                                       exported["outputs"][key][str(style)]["output"], target.shape)
                    for style in STYLES}
        paired = {int(style): read_export(pairs / f"{key}-{style}.png", checksum, target.shape)
                  for style, checksum in entry["paired_sha256"].items()}
        half = {style: np.rint((image.astype(np.float32) + target) / 2).astype(np.uint8)
                for style, image in baseline.items()}
        methods = {"13": baseline, "half": half, "paired": paired}
        identity = cases[key].target.sha256
        self_image = read_export(normal / f"identity-{identity}.png", exported["identities"][identity], target.shape)
        if not np.array_equal(self_image, target) or not np.array_equal(paired[1], target):
            raise ValueError("Same-picture control has changed")
        holdout = np.ones(secondary.shape, dtype=bool)
        holdout[::8, ::8] = False
        results = {}
        for style in STYLES[1:]:
            grade = load(key, style)
            check = structure_score(small(target), small(grade))
            if grade.shape != target.shape or not check["passed"]:
                results[str(style)] = dict(geometry=check, admitted=False)
                continue
            expected = finish_spatial(target, grade, .8)
            # Offline diagnostic. Neither the requested grade nor the mask was available to export.
            own = render(target, matrix(target, grade))
            evidence = {}
            for name, mask in selected.items():
                score = {arm: region_score(target, expected, frames[1], frames[style], mask & holdout)
                         for arm, frames in methods.items() if style in frames}
                score["own_fit"] = region_score(target, expected, target, own, mask & holdout)
                evidence[name] = score
            tiles = {"input": {"target": target,
                               "reference": load(entry["donor"], style),
                               "target example": expected},
                     "output": {arm: frames[style] for arm, frames in methods.items() if style in frames}}
            tiles["output"]["offline own fit"] = own
            tag = f"{key}-{style}"
            plots = panel(out / f"{tag}-compare.png", tiles)
            hashes = {"expected": save(out / f"{tag}-expected.png", expected),
                      "own_fit": save(out / f"{tag}-own-fit.png", own),
                      "half": save(out / f"{tag}-half.png", half[style])}
            results[str(style)] = dict(geometry=check, admitted=True, zones=evidence,
                                       board_sha256=plots, png=hashes)
        rows[key] = dict(lighting=light_info(json.loads(meta_path.read_bytes())),
                         secondary_pixels=int(secondary.sum()), same_image=True, styles=results)
    if monotonic() - started > 360.:
        raise TimeoutError("Exceeded preparation and export budget")
    write(out / "results.json", dict(strength=STRENGTH, reference_hash_distance=hash_distance,
                                     plan_sha256=digest(assets / "plan.json"),
                                     exports_sha256=digest(out / "export-receipt.json"),
                                     scenes=rows))
    print(f"Finished in {monotonic() - started:.1f} s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("fetch")
    get.add_argument("assets", type=Path)
    get.add_argument("--proxy")
    grade = commands.add_parser("run")
    for param in ("assets", "masks", "out"):
        grade.add_argument(param, type=Path)
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(args.assets, args.proxy)
    else:
        run(args.assets.resolve(), args.masks.resolve(), args.out.resolve())
