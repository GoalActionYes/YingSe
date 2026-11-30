"""Cross a traced mild color edit with every frame in two frontal capture sequences."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from itertools import combinations
from pathlib import Path
from time import monotonic
from zlib import crc32
import zipfile

import numpy as np
from PIL import Image, ImageOps
import torch

from audit_clemons_light_labels import ARCHIVE_SIZE, ETAG, URL, exif_thumbnail
from audit_gros_portrait_light import PublicRange, exposure
from build_portrait_product_comparison import ARCHIVES, BASELINES, CODE
from probe_gros_local_editor_channel import frozen_json, serving
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_hdm_hdr_equal_luminance import encode, linear_rgb
from probe_portrait_published_edits import source_areas
from probe_sparks_shared_chroma import LUMA, chroma
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes, research13, stable
from spatial_render import finish_spatial
from triplet_color import to_srgb


CAPTURES = {"09": range(3220, 3225), "10": range(3245, 3250)}
PREVIEW_INDEX = "1e6483124eb12cebcec8222a02029fc08ccd88ac5e28ad1905d2ad162cd91834"
MATCHING = "68efc8231bfa73fec901212de7912fd785d082f8bd0a3bb9694d44b25a5a9a8b"
GAIN = np.array([1., 1., .907896471825135])
LIMIT = 50 * 1024**2
BUDGET = 360


def fetch(archive_dir, out, proxy):
    previews = checked_json(archive_dir / "preview-index.json", PREVIEW_INDEX)
    matching = checked_json(archive_dir / "matching.json", MATCHING)
    members = {f"{group}-{frame}": f"sort-by-person/{group}/IMG_{frame}.JPG"
               for group, frames in CAPTURES.items() for frame in frames}
    if matching["matched"]["center_4400k_25"]["matched"] != members["09-3222"]:
        raise ValueError("Unexpected author-labeled frontal anchor")
    thumbnails = {member: name for member, name, error in previews["previews"] if error is None}
    reader = PublicRange(LIMIT, proxy, url=URL, archive_size=ARCHIVE_SIZE, archive_tag=ETAG)
    out.mkdir()
    photos = {}
    with zipfile.ZipFile(reader) as archive:
        for alias, name in members.items():
            entry = archive.getinfo(name)
            if not 0 < entry.file_size <= 6 * 1024**2:
                raise ValueError(f"JPEG size exceeds declared bounds: {name}")
            payload = archive.read(entry)
            if len(payload) != entry.file_size or crc32(payload) != entry.CRC:
                raise ValueError(f"JPEG CRC or length differs: {name}")
            with Image.open(archive_dir / "previews" / thumbnails[name]) as prior:
                np.testing.assert_array_equal(np.asarray(exif_thumbnail(payload)), np.asarray(prior))
            technical = exposure(payload)
            path = out / f"{alias}.jpg"
            path.write_bytes(payload)
            photos[alias] = dict(bytes=len(payload), crc32=entry.CRC, sha256=sha256(payload).hexdigest(),
                                 source=name, exposure=technical,
                                 lamp="4400 K / 25%" if alias == "09-3222" else None)
            print(f"Verified {alias}", flush=True)
    json_to(out / "intake.json", dict(dataset="10.17632/t2y7cm69m6.1", archive_etag=ETAG, previews=PREVIEW_INDEX,
                                     matching=MATCHING, transfer_bytes=reader.transferred, photos=photos))


def look(image):
    return encode(linear_rgb(image) * GAIN)


def make_inputs(base, source, intake, out):
    archive, exports, results = ARCHIVES["authored"]
    old = base / archive
    m = checked_json(old / "results.json", results)
    np.testing.assert_array_equal(GAIN, m["held_out_gain_fit"]["gain"])
    receipt = checked_json(old / "exports.json", exports)["13"]
    refs, sources, fixed = {}, {}, {}
    for alias, row in intake["photos"].items():
        imagefile = source / f"{alias}.jpg"
        if digest(imagefile) != row["sha256"]:
            raise ValueError(f"Source changed after intake: {alias}")
        with Image.open(imagefile) as im:
            normalized, policy = to_srgb(ImageOps.exif_transpose(im).convert("RGB"))
            normalized.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            image = np.asarray(normalized)
        if image.shape != (1024, 683, 3):
            raise ValueError(f"Expected fixed frontal geometry: {alias}")
        sources[alias] = dict(preparation=policy, shape=list(image.shape))
        for state, prepared in (("off", image), ("on", look(image))):
            name = f"{alias}-{state}"
            path = out / f"{name}.png"
            refs[name] = Picture(path, save(path, prepared))
            sources[alias][state] = refs[name].sha256
    cases = {name: Case(Picture(old / "inputs" / f"{name}.png", receipt["targets"][name]), refs, {})
             for name in ("gros", "linus")}
    for name, case in cases.items():
        fixed[name] = checked_rgb(case.target.path, case.target.sha256)
    return cases, fixed, sources


def delta(before, after):
    return np.subtract(after, before, dtype=np.int16)


def color(value):
    return chroma(value, value @ LUMA)


def response(before, after, expected):
    measured = color(delta(before, after))
    reference = color(expected)
    meaningful = bool(np.abs(reference).mean() >= 1.)
    projection = float((measured * reference).sum() / (reference * reference).sum()) if meaningful else None
    error = float(np.abs(measured - reference).mean())
    return dict(projection=projection, chroma_response_mae=error, expected_chroma_mae=float(np.abs(reference).mean()),
                passed=meaningful and .75 <= projection <= 1.25 and error <= 3.)


def observed_baseline_diagnostics(values):
    ordered = list(values)
    common = np.logical_and.reduce([np.all((im >= 16) & (im <= 239), axis=-1)
                                    for pair in values.values() for im in pair.values()])
    support = float(common.mean())
    if support < .5:
        return dict(common=support, readout=None)
    measured, rebased, rb = {}, {}, {}
    for alias, pair in values.items():
        before, after = pair["off"][common], pair["on"][common]
        synthetic = finish_spatial(before[None], look(before)[None], STRENGTH)[0]
        rebased[alias] = response(before, after, delta(before, synthetic))
        measured[alias] = color(delta(before, after))
        first, second = linear_rgb(before), linear_rgb(after)
        change = second / second.sum(axis=1, keepdims=True) - first / first.sum(axis=1, keepdims=True)
        rb[alias] = float(np.median(change[:, 0] - change[:, 2]))
    variation = max(float(np.abs(measured[a] - measured[b]).mean()) for a, b in combinations(ordered, 2))
    return dict(common=support, readout=dict(rebased=rebased, signed_linear_rb=rb, on_off_chroma_span=variation))


def examine(original, expected, images, masks, aliases):
    regions = {}
    for zone, mask in masks.items():
        source = original[mask]
        want = delta(source, expected[mask])
        values = {alias: {role: images[f"{alias}-{role}"][mask] for role in ("off", "on")} for alias in aliases}
        styles = {alias: response(pair["off"], pair["on"], want) for alias, pair in values.items()}
        shifts = {}
        for a, b in combinations(aliases, 2):
            difference = delta(values[a]["off"], values[b]["off"])
            shifts[f"{a}/{b}"] = dict(chroma=float(np.abs(color(difference)).mean()),
                                     rgb=float(np.abs(difference).mean()), luma=float(np.abs(difference @ LUMA).mean()))
        drift = {alias: float(np.abs(delta(source, pair["off"])).mean()) for alias, pair in values.items()}
        diagnostic = observed_baseline_diagnostics(values)
        regions[zone] = dict(styles=styles, capture=shifts, drift_rgb=drift, diagnostic=diagnostic,
                             passed=all(row["passed"] for row in styles.values())
                             and all(row["chroma"] <= 3. for row in shifts.values())
                             and diagnostic["readout"] is not None)
    return regions


def verify_and_score(cases, fixed, receipts, sources, out):
    bounds = frozen_json(Path(__file__).with_name("gros-local-editor-cross-regions.json"), REGIONS)
    decisions = {}
    for name, case in cases.items():
        target = fixed[name]
        expected = finish_spatial(target, look(target), STRENGTH)
        zones = areas_and_weight(bounds["3"], bounds["screen"])[0] if name == "gros" else source_areas(target)
        masks = {zone: mask for zone, mask in zones.items() if zone.startswith(("cheek", "screen"))}
        frames = {}
        for arm, receipt in receipts.items():
            identity = case.target.sha256
            if receipt["targets"][name] != identity:
                raise ValueError("Export used a different target")
            same = read_export(out / arm / f"identity-{identity}.png", receipt["identities"][identity], target.shape)
            np.testing.assert_array_equal(same, target)
            frames[arm] = {}
            for role, row in receipt["outputs"][name].items():
                method, model = BASELINES[arm]
                if row["analysis"] != dict(method=method, model=model, code=CODE):
                    raise ValueError("Unexpected workbench route")
                if row["reference"] != case.references[role].sha256:
                    raise ValueError("Export used a different reference")
                frames[arm][role] = read_export(out / arm / "cases" / name / f"{role}.png", row["output"], target.shape)
        decisions[name] = {}
        for group, sequence in CAPTURES.items():
            aliases = [f"{group}-{frame}" for frame in sequence]
            scores = {arm: examine(target, expected, images, masks, aliases) for arm, images in frames.items()}
            decisions[name][group] = scores
            boards = {"target": {"original": target, "fixed edit": expected}}
            for state in ("off", "on"):
                keys = [f"{alias}-{state}" for alias in aliases]
                boards[f"reference/{state}"] = {role: checked_rgb(case.references[role].path, sources[alias][state])
                                                  for role, alias in zip(keys, aliases)}
                for arm, images in frames.items():
                    boards[f"{arm}/{state}"] = {role: images[role] for role in keys}
            panel(out / f"{name}-{group}-comparison.png", boards)
    return decisions


def run(base, source, out):
    start = monotonic()
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("Expected 80 percent strength")
    intake = checked_json(source / "intake.json", digest(source / "intake.json"))
    selected = {f"{group}-{frame}" for group, frames in CAPTURES.items() for frame in frames}
    if set(intake["photos"]) != selected or intake["archive_etag"] != ETAG or intake["matching"] != MATCHING:
        raise ValueError("Wrong capture archive")
    prepared = out / "inputs"
    prepared.mkdir(parents=True)
    cases, fixed, inputs = make_inputs(base, source, intake, prepared)
    receipts = {}
    for arm, factory in (("stable", stable), ("13", research13)):
        version = out / arm
        version.mkdir()
        with serving(factory(version / "session")) as server:
            receipts[arm] = export_cases(server, version, cases)
            record_routes(version / "session", receipts[arm])
    json_to(out / "exports.json", receipts)
    decisions = verify_and_score(cases, fixed, receipts, inputs, out)
    if monotonic() - start > BUDGET:
        raise TimeoutError("Study exceeded its full-run budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(intake=digest(source / "intake.json"), strength=STRENGTH, gain=GAIN.tolist(),
                                      script=digest(script), protocol=digest(script.with_name("clemons-frontal-warmth-protocol.md")),
                                      inputs=inputs, scores=decisions, exports=digest(out / "exports.json")))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    gather = commands.add_parser("fetch")
    gather.add_argument("archive", type=Path)
    gather.add_argument("out", type=Path)
    gather.add_argument("--proxy")
    evaluate = commands.add_parser("run")
    evaluate.add_argument("base", type=Path)
    evaluate.add_argument("source", type=Path)
    evaluate.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.mode == "fetch":
        fetch(args.archive, args.out, args.proxy)
    else:
        run(args.base, args.source, args.out)
