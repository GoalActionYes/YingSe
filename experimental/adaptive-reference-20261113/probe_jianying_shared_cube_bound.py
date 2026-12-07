"""Find the minimum error of a shared RGB mapping on identical observed colors."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_jianying_cross_target_luma_rank import PROFILES, REFERENCES
from probe_jianying_heldout_mapping import VIEWPORT, preview_files, training_masks
from probe_jianying_portrait_strength import REGIONS, decode, digest
from probe_target_mirror_chroma import panel, save
from reference_color_app.media import ffmpeg_path
from io import BytesIO


PROTOCOL = Path(__file__).with_name("jianying-shared-cube-bound-protocol.md")
PACK_RGB = np.array([65536, 256, 1], dtype=np.int32)


def observations(base, docs, name):
    folder_name, manifest_name = PROFILES[name]
    source = base / folder_name
    manifest = docs / manifest_name
    evidence = json.loads(manifest.read_bytes())
    native = evidence["jianying"]
    if native["build"] != "11.9.3.14954" or native["preview_slider_display"] != 80:
        raise ValueError("Unexpected preview version or slider")
    refs = {key: digest(source / key) for key in REFERENCES}
    if refs != {key: evidence["inputs_sha256"][key] for key in REFERENCES}:
        raise ValueError("Reference identity changed")
    views, calibration = preview_files(source, evidence, evidence.get("measurement_regions", REGIONS))
    shape = views["off"].shape[:2]
    with Image.open(BytesIO(decode(ffmpeg_path(), source / "jianying-bypass.mp4"))) as movie:
        actual = np.array(movie.convert("RGB").resize((shape[1], shape[0]), Image.Resampling.BILINEAR))
    _, masks = training_masks(shape, evidence.get("measurement_regions", REGIONS))
    inner = np.zeros(shape, dtype=bool)
    inner[8:-8, 8:-8] = True
    masks["full_inner"] = inner
    return {"preview_off": views["off"], "mp4_off": actual}, views, masks, {
        "manifest_sha256": digest(manifest), "reference_sha256": refs,
        "bypass_regional_red_blue_gap": calibration, "viewport_xyxy": VIEWPORT,
    }


def sorted_groups(colors):
    codes = colors.astype(np.int32) @ PACK_RGB
    order = np.argsort(codes, kind="stable")
    values, starts = np.unique(codes[order], return_index=True)
    ends = np.r_[starts[1:], len(order)]
    return values, starts, ends, order


def bounds(inputs, targets):
    # Each shot groups its pixels by exact input RGB. The median minimizes L1 loss.
    first, second = (sorted_groups(value) for value in inputs)
    common, in_first, in_second = np.intersect1d(first[0], second[0], return_indices=True)
    matched = [np.zeros(len(values), dtype=bool) for values in inputs]
    shared = [np.zeros(values.shape, dtype=np.uint8) for values in inputs]
    local = [np.zeros(values.shape, dtype=np.uint8) for values in inputs]
    errors = {"shared": np.zeros(2), "per_shot": np.zeros(2)}
    for first_group, second_group in zip(in_first, in_second, strict=True):
        selected = [group[3][group[1][index]:group[2][index]]
                    for group, index in zip((first, second), (first_group, second_group), strict=True)]
        observed = [target[index].astype(np.int16) for target, index in zip(targets, selected, strict=True)]
        median = np.rint(np.median(np.concatenate(observed), axis=0)).astype(np.uint8)
        for shot, (index, pixels) in enumerate(zip(selected, observed, strict=True)):
            own_median = np.rint(np.median(pixels, axis=0)).astype(np.uint8)
            matched[shot][index] = True
            shared[shot][index] = median
            local[shot][index] = own_median
            errors["shared"][shot] += np.abs(pixels - median).sum()
            errors["per_shot"][shot] += np.abs(pixels - own_median).sum()

    coverage = [float(mask.mean()) for mask in matched]
    total_pixels = sum(len(shot) for shot in inputs)
    support_pixels = sum(int(mask.sum()) for mask in matched)
    result = {"identical_color_groups": len(common), "coverage": coverage, "support_pixels": support_pixels,
              "full_pixels": total_pixels, "measurement": {}}
    for name, values in errors.items():
        result["measurement"][name] = {
            "pooled_mae_floor_full": float(values.sum() / (3 * total_pixels)),
            "pooled_mae_on_support": float(values.sum() / (3 * support_pixels)) if support_pixels else None,
            "absolute_error_sums_by_shot": values.tolist(),
        }
    return result, shared, local, matched


def check_controls():
    colors = np.array([[48, 90, 101], [121, 87, 56], [48, 90, 101]], dtype=np.uint8)
    grade = colors + np.array([2, 4, 8], dtype=np.uint8)
    inputs = [colors, colors[::-1]]
    identity, *_ = bounds(inputs, [grade, grade[::-1]])
    conflict, *_ = bounds(inputs, [grade, grade[::-1] + 12])
    assert identity["measurement"]["shared"]["pooled_mae_floor_full"] == 0
    assert conflict["measurement"]["shared"]["pooled_mae_floor_full"] == 6
    assert conflict["measurement"]["per_shot"]["pooled_mae_floor_full"] == 0


def run(base, docs, out, reverse):
    began = monotonic()
    check_controls()
    profiles = {profile: observations(base, docs, profile) for profile in sorted(PROFILES, reverse=reverse)}
    shots = [profiles[profile] for profile in sorted(profiles)]
    if shots[0][3]["reference_sha256"] != shots[1][3]["reference_sha256"]:
        raise ValueError("The two shoots did not use the same source references")
    out.mkdir()
    measures, boards = {}, {}
    for proxy in sorted(shots[0][0], reverse=reverse):
        for role in sorted(("cyan", "warm"), reverse=reverse):
            state = measures.setdefault(role, {})
            state[proxy] = {}
            for zone in sorted(shots[0][2], reverse=reverse):
                masks = [shot[2][zone] for shot in shots]
                inputs = [shot[0][proxy][mask] for shot, mask in zip(shots, masks, strict=True)]
                targets = [shot[1][role][mask] for shot, mask in zip(shots, masks, strict=True)]
                readings, shared, local, matched = bounds(inputs, targets)
                state[proxy][zone] = readings
                if zone == "full_inner":
                    for i, (name, shot) in enumerate(zip(sorted(profiles), shots, strict=True)):
                        panels = {"off": shot[0][proxy], "native": shot[1][role]}
                        for method, values in (("shared", shared), ("per shot", local)):
                            canvas = np.full(shot[1][role].shape, 24, dtype=np.uint8)
                            canvas[np.flatnonzero(masks[i])[matched[i]] // canvas.shape[1],
                                   np.flatnonzero(masks[i])[matched[i]] % canvas.shape[1]] = values[i][matched[i]]
                            panels[method + " matched"] = canvas
                        boards[f"{role} {proxy}/{name}"] = panels
                        for view, image in panels.items():
                            save(out / f"{role}-{proxy}-{name}-{view.replace(' ', '-')}.png", image)
    panel(out / "comparison.png", {name: boards[name] for name in sorted(boards)}, columns=4)
    receipt = {"protocol_sha256": digest(PROTOCOL), "shots": sorted(profiles),
               "inputs": {key: value[3] for key, value in profiles.items()}, "results": measures,
               "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - began
    if elapsed > 120:
        raise TimeoutError("Shared RGB bound exceeded its budget")
    (out / "results.json").write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                      encoding="utf-8")
    print(f"Both native preview sets, 2 roles and 2 inputs measured in {elapsed:.2f} seconds.", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for key in ("base", "docs", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
