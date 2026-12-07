"""Measure non-clipped specular and matte probes with equal-area reference controls."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
import json

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion

from probe_cave_face_print_matched_light import CASES, from_linear, score, to_linear
from probe_reference_toned_monochrome import CHECKPOINT, SOURCES, digest, panel, read, save
from spatial_render import SpatialEngine, finish_spatial


REVISION = "f3c61c735473b90bf971aed3eb2168db682c4d5e"
PROTOCOL = Path(__file__).with_name("specular-probe-intervention-protocol.md")
SCENES = ("14n_copyroom1", "everett_living2")
LIGHTS = (14, 24)
MATERIALS = ("mirror", "matte")
ARMS = ("stock", *MATERIALS)
LUMA = np.array((.2126, .7152, .0722))
GAIN = np.array((1.12, 1.0, .88))
MASKS = {
    "14n_copyroom1/dir_14_matte_mask.png": (2299, "deaf35acc2c07287cb45525948f801fbd45fd878be1277601c3272718de57060"),
    "14n_copyroom1/dir_14_mirror_mask.png": (2274, "ca7455e0ecd2ce23db3ae36b16ccadaa8028f76a233e81f68df8c834bfbf1301"),
    "14n_copyroom1/dir_24_matte_mask.png": (2292, "06efdc778cc0ef59b55240891ac710996fe30ce237f0a5619ec92c721a4f2cc9"),
    "14n_copyroom1/dir_24_mirror_mask.png": (2274, "ca7455e0ecd2ce23db3ae36b16ccadaa8028f76a233e81f68df8c834bfbf1301"),
    "everett_living2/dir_14_matte_mask.png": (1989, "adfe39717784fbd1490d3a579ae02e4f147276bab1279a2cb56a61ed4dfa961d"),
    "everett_living2/dir_14_mirror_mask.png": (1989, "23a5b739845d2bc07a4ebacdc3e1116b9f8c092094c8e6bcdb3e9a87026963dd"),
    "everett_living2/dir_24_matte_mask.png": (1989, "adfe39717784fbd1490d3a579ae02e4f147276bab1279a2cb56a61ed4dfa961d"),
    "everett_living2/dir_24_mirror_mask.png": (1989, "23a5b739845d2bc07a4ebacdc3e1116b9f8c092094c8e6bcdb3e9a87026963dd"),
}


def mask_image(path, expected_shape, reference):
    size, identity = MASKS[reference]
    if path.stat().st_size != size or digest(path) != identity:
        raise ValueError(f"Annotation identity changed: {reference}")
    with Image.open(path) as image:
        mask = np.asarray(image.convert("L"))
    if mask.shape != expected_shape or set(np.unique(mask)) != {0, 255}:
        raise ValueError(f"Annotation shape or binary encoding changed: {reference}")
    return mask > 0


def pick(mask, count):
    yy, xx = np.nonzero(mask)
    radius = (yy - yy.mean())**2 + (xx - xx.mean())**2
    selected = np.argsort(radius, kind="stable")[:count]
    return yy[selected], xx[selected]


def valid_masks(mask_dir, scene, frames):
    all_valid = np.logical_and.reduce([((f >= 16) & (f <= 239)).all(axis=-1) for f in frames.values()])
    candidates, audits = {}, {}
    for role in MATERIALS:
        masks = []
        for light, frame in frames.items():
            name = f"{scene}/dir_{light}_{role}_mask.png"
            masks.append(mask_image(mask_dir / name, frame.shape[:2], name))
        common = binary_erosion(masks[0] & masks[1], iterations=2)
        candidates[role] = common & all_valid
        audits[role] = {"source_counts": [int(m.sum()) for m in masks],
                        "interior_count": int(common.sum()), "eligible_count": int(candidates[role].sum())}
    if (candidates["mirror"] & candidates["matte"]).any():
        raise ValueError("The two materials overlap")
    count = min(int(m.sum()) for m in candidates.values())
    if count < 128:
        return None, audits
    return {name: pick(mask, count) for name, mask in candidates.items()}, audits


def neutralize(frame, where):
    selected = frame[where]
    luma = selected @ LUMA
    result = frame.copy()
    result[where] = np.rint(luma).astype(np.uint8)[:, None]
    if (np.abs(result[where] @ LUMA - luma) > .5000001).any():
        raise ValueError("The intervention modified luminance beyond quantization")
    return result


def inspect_sources(base, mask_dir, out):
    origin = base / "mid-new-room-ranges-v1"
    old = json.loads((origin / "results.json").read_bytes())
    summaries, variants, boards = {}, {}, {}
    for scene in SCENES:
        originals = {light: read(origin / f"{scene}-{light}.jpg", old[scene]["members"][str(light)]["sha256"])
                     for light in LIGHTS}
        points, areas = valid_masks(mask_dir, scene, originals)
        summaries[scene] = {"areas": areas, "qualified": points is not None}
        photos = {}
        for light, frame in originals.items():
            photos[light] = {"stock": frame}
            if points is not None:
                for role, pos in points.items():
                    photos[light][role] = neutralize(frame, pos)
                    areas[role].setdefault("mean_luma_chroma_by_light", {})[light] = {
                        "luma": float((frame[pos] @ LUMA).mean()),
                        "chroma_norm": float(np.linalg.norm(
                            frame[pos] - (frame[pos] @ LUMA)[:, None], axis=1).mean()),
                        "matched_count": len(pos[0]),
                    }
            boards[f"{scene} {light}"] = photos[light]
            for arm, image in photos[light].items():
                save(out / f"{scene}-{light}-{arm}-reference.png", image)
        variants[scene] = photos
    return summaries, variants, boards


def grade(engine, target, scene, guides, out, case, reverse):
    result = {}
    for arm in reversed(ARMS) if reverse else ARMS:
        frames = {}
        for light in LIGHTS[::-1] if reverse else LIGHTS:
            if arm not in guides[light]:
                continue
            off = guides[light][arm]
            on = from_linear(to_linear(off) * GAIN)
            frames[light] = {phase: finish_spatial(target, engine.prepare(target, sample).apply(target), .8)
                             for phase, sample in (("off", off), ("on", on))}
            for phase, frame in frames[light].items():
                save(out / f"{case}-{scene}-{arm}-{light}-{phase}.png", frame)
        if frames:
            result[arm] = frames
    return result


def measure(target, cases, ideal, corners):
    measures = {}
    for arm, states in cases.items():
        by_light = {light: score(target, {"D65": frames["off"], "A": states[other]["off"],
                                         "digital": frames["on"]}, ideal, corners)
                    for (light, frames), other in zip(sorted(states.items()), reversed(LIGHTS), strict=True)}
        names = ("left_cheek", "right_cheek", "left_screen", "right_screen")
        delta = np.abs(states[14]["off"].astype(np.int16) - states[24]["off"])
        drift = {zone: float(delta[y0:y1, x0:x1].mean())
                 for zone, (x0, y0, x1, y1) in zip(names, corners, strict=True)}
        measures[arm] = {"by_light": by_light, "off_drift_rgb_mae": drift, "worst_off_drift": max(drift.values())}
    return measures


def run(base, mask_dir, out, reverse):
    start = monotonic()
    out.mkdir()
    inputs, guides, source_board = inspect_sources(base, mask_dir, out)
    panel(out / "references.png", source_board, columns=3)
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Unexpected checkpoint")
    records, pictures = {}, {}
    for name in sorted(CASES, reverse=reverse):
        path, identity = SOURCES[name]
        target = read(base / path, identity)
        expected = finish_spatial(target, from_linear(to_linear(target) * GAIN), .8)
        records[name] = {}
        for scene in SCENES[::-1] if reverse else SCENES:
            frames = grade(engine, target, scene, guides[scene], out, name, reverse)
            records[name][scene] = measure(target, frames, expected, CASES[name][2])
            for phase in ("off", "on"):
                pictures[f"{name} {scene} {phase}"] = {
                    "target or ideal": target if phase == "off" else expected,
                    **{f"{arm} 24": frames[arm][24][phase] for arm in ARMS if arm in frames},
                }
    panel(out / "grades.png", {name: pictures[name] for name in sorted(pictures)}, columns=4)
    result = {"upstream_revision": REVISION, "mask_files": MASKS, "reference_audit": inputs,
              "protocol_sha256": digest(PROTOCOL), "script_sha256": digest(Path(__file__)),
              "checkpoint_sha256": CHECKPOINT, "scores": records,
              "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - start
    if elapsed > 180:
        raise TimeoutError("Exceeded the fixed budget")
    (out / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print({scene: row["qualified"] for scene, row in inputs.items()}, f"{elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "mask_dir", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
