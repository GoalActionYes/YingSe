"""Check framed outputs from disk and render a separate known-layout demonstration."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_target_white_frame import loaded
from probe_target_mirror_chroma import panel, save
from reference_color_app.aligned_reference import fit_aligned
from verify_clemons_frontal_warmth import fingerprint, rgb


def delta(a, b):
    return float(np.mean(np.abs(a.astype(np.int32) - b.astype(np.int32))))


def registered(name, spec, masks):
    if name == "linus":
        box = (104, 104, 1760, 2096)
        x, y, right, bottom = box
        selection = np.s_[y:bottom, x:right]
        full = spec["full"]
        core = full[selection]
        return full, core, box, {label: area[selection] for label, area in masks.items()}
    content = spec["core"]
    height, width = content.shape[:2]
    edge = int(round(.06 * min(height, width)))
    extent = (edge, edge, edge+width, edge+height)
    full = np.full((height+2*edge, width+2*edge, 3), 255, dtype=np.uint8)
    full[edge:edge+height, edge:edge+width] = content
    return full, content, extent, masks


def metrics(image, base, crop, target, box, matte, regions):
    x, y, right, bottom = box
    inner = image[y:bottom, x:right]
    return dict(frame_vs_target=delta(image[matte], base[matte]),
                content_vs_unframed=delta(inner, crop), whole_vs_layout=delta(image, target),
                whole_vs_target=delta(image, base),
                region_vs_target={label:delta(inner[mask], base[y:bottom,x:right][mask])
                                  for label, mask in regions.items()})


def verify_family(name, family, spec, guides, masks, left):
    base, core, box, regions = registered(name, spec, masks)
    x, y, right, bottom = box
    interior = np.s_[y:bottom, x:right]
    matte = np.ones(base.shape[:2], dtype=bool)
    matte[interior] = False
    assets = left/"inputs"
    np.testing.assert_array_equal(rgb(assets/"core.png", family["core_sha"]), core)
    np.testing.assert_array_equal(rgb(assets/"framed.png", family["target_sha"]), base)
    assert tuple(family["bounds"]) == box
    assert tuple(family["full_shape"]) == base.shape
    assert set(family["cases"]) == set(guides)
    position = {}
    inside = ~np.all(core == 255, axis=-1)
    nonwhite = {key: float(side.mean()) for key, side in
                zip(("top", "bottom", "left", "right"), (inside[0], inside[-1], inside[:, 0], inside[:, -1]),
                    strict=True)}
    seen = {"bounds": list(box), "inner_nonwhite": nonwhite, "cases": {}, "fit_certified": {}}
    for role, row in family["cases"].items():
        guide = rgb(assets/f"guide-{role}.png", family["refs"][role]).astype(np.uint8)
        np.testing.assert_array_equal(guide, guides[role])
        seen["fit_certified"][role] = [fit_aligned(target, guide)["accepted"] for target in (base, core)]
        picture = {arm: rgb(left/f"{role}-{arm}.png", sha) for arm, sha in row["files"].items()}
        sub = picture["unframed"]
        expected = base.copy()
        expected[interior] = sub
        candidate = picture["candidate"]
        upper = row["trace"]
        bounds = upper.get("bounds")
        if upper["route"] == "framed":
            attached = rgb(assets/f"protected-input-{role}.png", family["core_sha"])
            np.testing.assert_array_equal(attached, core)
            assert bounds == list(box)
        else:
            assert upper["route"] == "ordinary" and bounds is None
            np.testing.assert_array_equal(candidate, picture["ordinary"])
        assert row["size"] == (candidate.shape == base.shape)
        assert row["frame_exact"] == np.array_equal(candidate[matte], base[matte])
        assert row["content_exact"] == np.array_equal(candidate[interior], sub)
        np.testing.assert_array_equal(picture["frame_only"][matte], base[matte])
        np.testing.assert_array_equal(picture["frame_only"][interior], picture["ordinary"][interior])
        for arm in ("ordinary", "frame_only", "candidate"):
            check = metrics(picture[arm], base, sub, expected, box, matte, regions)
            assert check == row["effect"][arm]
        seen["cases"][role] = dict(
            complete=all(row[key] for key in ("size", "frame_exact", "content_exact")) and bounds == list(box),
            ordinary_frame=delta(picture["ordinary"][matte], base[matte]),
            ordinary_content=delta(picture["ordinary"][interior], sub),
            known_layout=delta(expected, picture["ordinary"]),
        )
        if name != "linus":
            control = family["white_content"][role]
            preserved = rgb(left/f"{role}-negative.png", control["sha"])
            recovered = control["trace"]["route"] == "ordinary" and np.array_equal(preserved, sub)
            assert recovered == control["passed"]
        position[role] = (picture, expected)

    for name, control in family["controls"].items():
        control_image = rgb(left/f"{name}.png", control["sha"])
        trace = control["trace"]
        if name == "manual":
            manual_core = rgb(left/"manual-unframed.png", control["core_sha"])
            assert control["state"] == {"basic": {"brightness": -15.}}
            match = np.all(control_image[matte] == 242) and np.array_equal(control_image[interior], manual_core)
        else:
            assert trace["route"] == "original"
            assert trace["exact_identity"] == (name == "same")
            match = np.array_equal(control_image, base)
        assert bool(match) == control["exact"]
    seen["controls"] = {name: row["exact"] for name, row in family["controls"].items()}
    seen["white_content"] = {name: row["passed"] for name, row in family["white_content"].items()}
    return seen, (base, position)


def known_demo(folder, material):
    # Explicit historical box, used only to visualize the limit outside automatic detection.
    target, comparisons = material
    folder.mkdir()
    groups = {"target": {"original frame": target}}
    ids = {}
    for role, (picture, known) in comparisons.items():
        ids[role] = save(folder/f"{role}-given-layout.png", known)
        groups[role] = dict(
            ordinary=picture["ordinary"].astype(np.uint8),
            frame_only=picture["frame_only"].astype(np.uint8),
            detected=picture["candidate"].astype(np.uint8),
            given_layout=known,
        )
    return dict(outputs=ids, board=panel(folder/"comparison.png", groups))


def run(base, first, second, demo):
    same = fingerprint(first)
    assert same == fingerprint(second)
    report = json.loads((first/"results.json").read_bytes())
    specs, guides, masks = loaded(base)
    assert set(report["results"]) == set(specs)
    data, pictures = {}, {}
    for family, row in report["results"].items():
        data[family], pictures[family] = verify_family(family, row, specs[family], guides[family], masks[family],
                                                      first/family)
    ordinary = [key for key, row in data.items() if any(
        max(case["ordinary_frame"], case["ordinary_content"]) > 3. for case in row["cases"].values())]
    changed = [key for key, row in data.items() if any(
        case["ordinary_content"] > 3. for case in row["cases"].values())]
    layouts = all(all(case["complete"] for case in row["cases"].values()) and all(row["controls"].values())
                  and all(row["white_content"].values()) for row in data.values())
    assert report["composition_controls"] == layouts
    assert report["ordinary_interference"] == ordinary and report["content_interference"] == changed
    assert report["passed"] == (layouts and all(report["negatives"].values())
                                  and len(ordinary) >= 2 and "linus" in ordinary)
    control = known_demo(demo, pictures["linus"])
    summary = dict(frozen_results_sha256=same["results.json"], frozen_files=len(same),
                   groups=data, given_layout=control)
    (demo/"verification.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "demo"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
