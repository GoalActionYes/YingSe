"""Compare native-size target framing under the existing automatic still-image pipeline."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np
import torch

from probe_global_warm_light_look_overlap import cohorts
from probe_portrait_published_edits import LUMA, source_areas
from probe_target_mirror_chroma import CHECKPOINT, STRENGTH, checked_json, checked_rgb, json_to, panel, save
from spatial_render import SpatialEngine, finish_spatial
from spatial_store import SpatialStore


AUTHOR = "96efebcc6fb0cdeda458d7e5bee4d8045f101da134d199ba1efdaf249b90b420"
FILM = "4413ee3468586d3ab5e715013c5e86d9c24412781e8385e75d5664b6e50df260"
MANUAL = {"basic": {"brightness": -15.}}
BUDGET = 180


def frame_bounds(pixels):
    if pixels.ndim != 3 or pixels.shape[2] != 3 or not pixels.size:
        return None
    white = np.all(pixels == 255, axis=2)
    content_rows = np.flatnonzero(~white.all(axis=1))
    content_columns = np.flatnonzero(~white.all(axis=0))
    if not len(content_rows) or not len(content_columns):
        return None
    y0, y1 = int(content_rows[0]), int(content_rows[-1])+1
    x0, x1 = int(content_columns[0]), int(content_columns[-1])+1
    height, width = white.shape
    widths = (y0, height-y1, x0, width-x1)
    if min(widths) < 8 or max(widths)-min(widths) > max(2., .05*min(widths)):
        return None
    if any(5*edge > length for edge, length in zip(widths, (height, height, width, width), strict=True)):
        return None
    inner = (white[y0, x0:x1], white[y1-1, x0:x1], white[y0:y1, x0], white[y0:y1, x1-1])
    if any(side.mean() > .5 for side in inner):
        return None
    return (x0, y0, x1, y1)


def inset(bounds):
    x0, y0, x1, y1 = bounds
    return np.s_[y0:y1, x0:x1]


def mask_for(pixels, bounds):
    outside = np.ones(pixels.shape[:2], dtype=bool)
    outside[inset(bounds)] = False
    return outside


def with_frame(image):
    width = round(min(image.shape[:2])*.06)
    framed = np.pad(image, ((width, width), (width, width), (0, 0)), constant_values=255)
    h, w = image.shape[:2]
    return framed, (width, width, width+w, width+h)


def loaded(base):
    author = base / "portrait-white-balance-choice-a"
    film = base / "gros-film-b-cross-v2"
    auth = checked_json(author / "exports.json", AUTHOR)["13"]
    film_ids = checked_json(film / "results.json", FILM)["inputs"]["02-cold"]["hashes"]
    families = cohorts(base)
    linus = checked_rgb(author/"inputs/linus.png", auth["targets"]["linus"])
    sources = {
        "linus": dict(full=linus, historical_box=(104, 104, 1760, 2096), native=True,
                      baseline={s: auth["outputs"]["linus"][s]["output"] for s in ("window", "wall")}),
        "gros": dict(core=families["gros"][2], native=False),
        "mit": dict(core=families["mit"][2], native=False),
    }
    refs = {
        "author": {role: checked_rgb(author/"inputs"/f"{role}.png",
                    auth["outputs"]["linus"][role]["reference"]) for role in ("window", "wall")},
        "film": {role: checked_rgb(film/f"02-cold-{role}.png", film_ids[role]) for role in ("off", "on")},
    }
    guards = {"linus": source_areas(linus), "gros": families["gros"][3], "mit": families["mit"][3]}
    desired = {"linus": refs["author"], "gros": refs["film"], "mit": refs["film"]}
    return sources, desired, guards


class Renders:
    def __init__(self, store, assets):
        self.store = store
        self.assets = assets
        self.ids = {}

    def owned(self, path, identity):
        if identity not in self.ids:
            receipt = self.store.add_media(path)
            if receipt["sha256"] != identity:
                raise ValueError("Owned media differs from the frozen input")
            self.ids[identity] = receipt["id"]
        return self.ids[identity]

    def run(self, target, reference, strength=STRENGTH, settings=None, distinct=False):
        source_id = self.owned(*target[:2])
        guide_id = self.owned(*reference[:2])
        if distinct:
            independent = self.store.add_media(reference[0])
            assert independent["sha256"] == reference[1] and independent["id"] != source_id
            guide_id = independent["id"]
        receipt = self.store.analyze(source_id, guide_id)
        pixels, _ = self.store.decode(self.store.get_media(source_id))
        np.testing.assert_array_equal(pixels, target[2])
        out = self.store.render(receipt["id"], pixels, strength, settings)
        return out, {key: receipt["diagnostics"][key]
                     for key in ("exact_identity", "grid_sha256", "model_identity")}

    def register(self, name, pixels):
        path = self.assets / f"{name}.png"
        return path, save(path, pixels), pixels

    def protected(self, full, reference, name, strength=STRENGTH, settings=None):
        original = full[2]
        same = np.array_equal(original, reference[2])
        if strength == 0. or same:
            result, trace = self.run(full, reference, strength, settings, distinct=same)
            return result, dict(route="original", **trace)
        bounds = frame_bounds(original)
        if bounds is None:
            result, trace = self.run(full, reference, strength, settings)
            return result, dict(route="ordinary", **trace)
        area = inset(bounds)
        source = self.register(name, original[area])
        core, trace = self.run(source, reference, strength, settings)
        result = finish_spatial(original, original, 0., settings)
        result[area] = core
        return result, dict(route="framed", bounds=list(bounds), **trace)


def mae(a, b):
    return float(np.abs(np.subtract(a, b, dtype=np.int16)).mean())


def response(before, after, area):
    delta = np.subtract(after[area], before[area], dtype=np.int16)
    return dict(luma_mean=float((delta @ LUMA).mean()),
                red_blue_mean=float((delta[:, 0]-delta[:, 2]).mean()),
                rgb_mae=float(np.abs(delta).mean()))


def test_family(normal, candidate, work, spec, refs, areas, base):
    if spec["native"]:
        full, known = spec["full"], spec["historical_box"]
        core = np.ascontiguousarray(full[inset(known)])
        masks = {label: mask[inset(known)] for label, mask in areas.items()}
    else:
        core = spec["core"]
        full, known = with_frame(core)
        masks = areas
    known_area = inset(known)
    matte = mask_for(full, known)
    full_asset = normal.register("framed", full)
    core_asset = normal.register("core", core)
    guides = {role: normal.register(f"guide-{role}", image) for role, image in refs.items()}
    actual = {}
    receipt = {}
    for role, guide in guides.items():
        content, _ = normal.run(core_asset, guide)
        old, _ = normal.run(full_asset, guide)
        if spec["native"]:
            old_export = base/"portrait-white-balance-choice-a"/"13/cases/linus"/f"{role}.png"
            np.testing.assert_array_equal(old, checked_rgb(old_export, spec["baseline"][role]))
        fixed, route = candidate.protected(full_asset, guide, f"protected-input-{role}")
        restore_only = old.copy()
        restore_only[matte] = full[matte]
        wanted = full.copy()
        wanted[known_area] = content
        sizes = old.shape == fixed.shape == wanted.shape
        clean = sizes and np.array_equal(fixed[known_area], content)
        preserved = sizes and np.array_equal(fixed[matte], full[matte])
        pictures = dict(ordinary=old, frame_only=restore_only, candidate=fixed, unframed=content)
        files = {variant: save(work/f"{role}-{variant}.png", frame) for variant, frame in pictures.items()}
        overall = {arm: dict(
            frame_vs_target=mae(frame[matte], full[matte]),
            content_vs_unframed=mae(frame[known_area], content), whole_vs_layout=mae(frame, wanted),
            whole_vs_target=mae(frame, full),
            region_vs_target={zone:mae(frame[known_area][mask], core[mask]) for zone, mask in masks.items()},
        ) for arm, frame in pictures.items() if arm != "unframed"}
        actual[role] = pictures
        receipt[role] = dict(trace=route, size=sizes, frame_exact=preserved, content_exact=clean,
                             files=files, effect=overall)

    roles = tuple(guides)
    same, same_note = candidate.protected(full_asset, full_asset, "same-check")
    zero, zero_note = candidate.protected(full_asset, guides[roles[-1]], "zero-check", strength=0.)
    manual_core, _ = normal.run(core_asset, guides[roles[-1]], settings=MANUAL)
    manual, manual_note = candidate.protected(full_asset, guides[roles[-1]], "manual-check", settings=MANUAL)
    expect_manual = finish_spatial(full, full, 0., MANUAL)
    manual_ok = np.array_equal(manual[known_area], manual_core) and np.array_equal(manual[matte], expect_manual[matte])
    changed_manual_frame = not np.array_equal(manual[matte], full[matte])
    tests = dict(
        same=dict(trace=same_note, exact=np.array_equal(same, full), sha=save(work/"same.png", same)),
        zero=dict(trace=zero_note, exact=np.array_equal(zero, full), sha=save(work/"zero.png", zero)),
        manual=dict(trace=manual_note, exact=manual_ok and changed_manual_frame, state=MANUAL,
                    sha=save(work/"manual.png", manual), core_sha=save(work/"manual-unframed.png", manual_core)),
    )
    guard = {}
    if not spec["native"]:
        for role, guide in guides.items():
            frame, trace = candidate.protected(core_asset, guide, f"negative-input-{role}")
            guard[role] = dict(passed=trace["route"] == "ordinary" and np.array_equal(frame, actual[role]["unframed"]),
                               sha=save(work/f"{role}-negative.png", frame), trace=trace)
    modes = ("ordinary", "frame_only", "candidate", "unframed")
    switch = {mode: {zone: response(*[actual[role][mode] if mode == "unframed"
              else actual[role][mode][known_area] for role in roles], mask)
              for zone, mask in masks.items()} for mode in modes}
    board = panel(work/"comparison.png", {"target": {"framed":full, "content":core},
                  **{role: actual[role] for role in roles}})
    return dict(
        native=spec["native"], bounds=list(known), full_shape=list(full.shape),
        target_sha=full_asset[1], core_sha=core_asset[1], refs={key: row[1] for key, row in guides.items()},
        cases=receipt, controls=tests, white_content=guard, switch=switch, board=board,
    )


def synthetic_negatives(target):
    framed, _ = with_frame(target)
    width = round(min(target.shape[:2])*.06)
    one = np.pad(target, ((width, 0), (0, 0), (0, 0)), constant_values=255)
    near = np.pad(target, ((width, width), (width, width), (0, 0)), constant_values=254)
    cases = {"blank":np.full_like(target, 255), "one_edge":one, "near_white":near}
    toy = np.full((24, 24, 3), (22, 39, 71), dtype=np.uint8)
    def pad_value(spec):
        return np.pad(toy, (*spec, (0, 0)), constant_values=255)
    exact_limit = pad_value(((8, 8), (8, 8)))
    cases.update(too_thin=pad_value(((7, 7), (7, 7))), too_thick=pad_value(((9, 9), (9, 9))),
                 asymmetric=pad_value(((8, 11), (8, 8))))
    return {key: frame_bounds(value) is None for key, value in cases.items()} | {
        "exact_limits": frame_bounds(exact_limit) == (8, 8, 32, 32),
        "indistinguishable_exact_frame": frame_bounds(framed) is not None,
    }


def outcome(data, negatives):
    affected = [name for name, row in data.items() if any(
        max(v["effect"]["ordinary"]["frame_vs_target"], v["effect"]["ordinary"]["content_vs_unframed"]) > 3.
        for v in row["cases"].values())]
    affected_content = [name for name, row in data.items() if any(
        v["effect"]["ordinary"]["content_vs_unframed"] > 3. for v in row["cases"].values())]
    admitted = all(
        all(case["trace"]["route"] == "framed" and case["trace"]["bounds"] == family["bounds"]
            and case["size"] and case["frame_exact"] and case["content_exact"]
            for case in family["cases"].values())
        and all(test["exact"] for test in family["controls"].values())
        and all(item["passed"] for item in family["white_content"].values())
        for family in data.values())
    return dict(passed=admitted and all(negatives.values()) and len(affected) >= 2 and "linus" in affected,
                composition_controls=admitted, ordinary_interference=affected, content_interference=affected_content)


def run(base, out):
    start = monotonic()
    torch.set_num_threads(4)
    if STRENGTH != .8:
        raise ValueError("This probe uses 80 percent strength")
    sources, guides, masks = loaded(base)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Incorrect research checkpoint")
    out.mkdir()
    result = {}
    with TemporaryDirectory(prefix="framed-image-study-") as root:
        normal_store = SpatialStore(Path(root)/"ordinary", engine)
        candidate_store = SpatialStore(Path(root)/"protected", engine)
        for group, source in sources.items():
            folder = out/group
            folder.mkdir()
            assets = folder/"inputs"
            assets.mkdir()
            normal = Renders(normal_store, assets)
            candidate = Renders(candidate_store, assets)
            result[group] = test_family(normal, candidate, folder, source, guides[group], masks[group], base)
    negatives = synthetic_negatives(sources["gros"]["core"])
    summary = outcome(result, negatives)
    if monotonic() - start > BUDGET:
        raise TimeoutError("The frame study exceeded its compute budget")
    json_to(out/"results.json", dict(checkpoint=engine.checkpoint_sha, strength=STRENGTH,
                                   results=result, negatives=negatives, **summary))
    print(summary, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
