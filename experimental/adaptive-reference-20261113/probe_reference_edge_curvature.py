"""Check RGB edge curvature as an observable cue for cross-scene reference editing."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from probe_canon_authored_cross_scene import reference_pairs
from probe_target_mirror_chroma import checked_rgb, digest

GROS_REPORT = "4413ee3468586d3ab5e715013c5e86d9c24412781e8385e75d5664b6e50df260"
FRAMINGS = ("png", "jpeg95")
LUMA = np.array([.2126, .7152, .0722])
MIN_EDGES = 64


def profiles(lines):
    left = lines[:, :2].mean(axis=1)
    right = lines[:, -2:].mean(axis=1)
    direction = right - left
    lengths = np.linalg.norm(direction, axis=1)
    enough = (lengths >= .05) & (np.abs(direction @ LUMA) >= .035)
    scores = np.full(len(lines), np.nan)
    selected = np.flatnonzero(enough)
    if len(selected) == 0:
        return scores
    direction = direction[selected]
    lengths = lengths[selected]
    change = lines[selected, 2:-2] - left[selected, None, :]
    position = np.sum(change * direction[:, None, :], axis=-1) / lengths[:, None] ** 2
    valid = ((np.diff(position, axis=1) >= -.08).all(axis=1) &
             ((position >= -.10) & (position <= 1.10)).all(axis=1) &
             (((position >= .15) & (position <= .85)).sum(axis=1) >= 2))
    bends = change - position[..., None] * direction[:, None, :]
    error = np.sqrt(np.mean(np.sum(bends ** 2, axis=-1), axis=-1)) / lengths
    scores[selected[valid]] = error[valid]
    return scores


def score_axis(image):
    y, x = np.indices(((image.shape[0] - 8) // 4, (image.shape[1] - 8) // 4))
    y = y.ravel() * 4 + 4
    x = x.ravel() * 4 + 4
    if not len(y):
        return np.empty(0)
    patch = image[y[:, None, None] + np.arange(-1, 2)[None, :, None],
                  x[:, None, None] + np.arange(-4, 5)[None, None, :]]
    valid = ((patch >= 5) & (patch <= 250)).all(axis=(1, 2, 3))
    linear = patch[valid].astype(np.float64) / 255
    linear = np.where(linear <= .04045, linear / 12.92, ((linear + .055) / 1.055) ** 2.4)
    scores = np.full(len(y), np.nan)
    scores[valid] = profiles(linear.mean(axis=1))
    return scores


def measure(frame):
    return np.concatenate((score_axis(frame), score_axis(frame.transpose(1, 0, 2))))


def summary(scores):
    found = scores[np.isfinite(scores)]
    return {"count": len(found), "p75": float(np.quantile(found, .75)) if len(found) >= MIN_EDGES else None}


def difference(off, on):
    a, b = summary(off), summary(on)
    common = np.isfinite(off) & np.isfinite(on)
    common_a, common_b = summary(off[common]), summary(on[common])
    return {
        "off": a, "on": b, "common_count": int(common.sum()),
        "delta": b["p75"] - a["p75"] if a["p75"] is not None and b["p75"] is not None else None,
        "common_delta": common_b["p75"] - common_a["p75"] if common_a["p75"] is not None else None,
    }


def jpeg(frame):
    buffer = BytesIO()
    Image.fromarray(frame).save(buffer, format="JPEG", quality=95, subsampling=0)
    buffer.seek(0)
    with Image.open(buffer) as image:
        return np.array(image.convert("RGB"))


def qualified(row, threshold):
    change = row["delta"]
    paired = row["common_delta"]
    return (threshold is not None and change is not None and paired is not None
            and abs(change) > threshold and change * paired > 0)


def synthetic_controls():
    left = np.array([.09, .16, .22])
    right = np.array([.77, .41, .46])
    t = np.array([0, 0, .18, .33, .5, .65, .82, 1, 1])
    base = left + t[:, None] * (right - left)
    arms = np.stack((base, base * [.85, .95, 1.16], base ** [2, .74, .43]))
    linear, gain, curved = profiles(arms)
    if not (linear < 1e-12 and gain < 1e-12 and curved >= .015):
        raise ValueError("The fixed controls do not separate linear gain from nonlinear tone")
    return {"linear_blend": float(linear), "linear_gain": float(gain), "nonlinear_tone": float(curved)}


def run(base, output, reverse):
    controls = synthetic_controls()
    gros = base / "gros-film-b-cross-v2"
    frozen = gros / "results.json"
    if digest(frozen) != GROS_REPORT:
        raise ValueError("Frozen Gros report changed")
    manifest = json.loads(frozen.read_bytes())["inputs"]
    frames = {}
    for name, row in sorted(manifest.items()):
        if not row["qualified"]:
            raise ValueError(f"Ineligible Gros input: {name}")
        frames[name] = {phase: checked_rgb(gros / f"{name}-{phase}.png", row["hashes"][phase])
                        for phase in ("off", "on")}
    authored = {key: {"off": row["unchanged"], "on": row["authored"]}
                for key, row in reference_pairs(base)}
    groups, identities = {}, {}
    for fmt in FRAMINGS[::-1] if reverse else FRAMINGS:
        source_score = {}
        for name, pair in sorted((frames | authored).items(), reverse=reverse):
            states = pair if fmt == "png" else {phase: jpeg(frame) for phase, frame in pair.items()}
            for phase, frame in sorted(states.items(), reverse=reverse):
                key = f"{fmt}/{name}/{phase}"
                if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[-1] != 3:
                    raise ValueError(f"Expected RGB8 pixels: {key}")
                identities[key] = {"sha256_rgb8": sha256(frame.tobytes()).hexdigest(), "shape": list(frame.shape)}
            source_score[name] = {phase: measure(frame) for phase, frame in states.items()}
        lamps = {key: difference(source_score[f"{key}-cold"]["off"], source_score[f"{key}-warm"]["off"])
                 for key in ("01", "02", "03")}
        lamp_deltas = [row["delta"] for row in lamps.values()]
        threshold = max(.0005, 1.25 * max(map(abs, lamp_deltas))) if None not in lamp_deltas else None
        films = {key: difference(**source_score[key]) for key in frames}
        edits = {key: difference(**source_score[key]) for key in authored}
        groups[fmt] = {"lamps": lamps, "threshold": threshold, "film_b": films, "authored": edits}
    both = {family: {key: all(qualified(groups[fmt][family][key], groups[fmt]["threshold"]) for fmt in FRAMINGS)
                     for key in groups["png"][family]}
            for family in ("film_b", "authored")}
    enough_edits = (sum(both["authored"].values()) >= 3 and
                    all(any(k.startswith(family) and flag for k, flag in both["authored"].items())
                        for family in ("gold", "repid")))
    result = {"synthetic": controls, "source_sha256": GROS_REPORT, "identities": identities, "formats": groups,
              "eligible_in_both": both, "screened_in": bool(enough_edits and sum(both["film_b"].values()) >= 4)}
    output.mkdir()
    (output / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8", newline="\n")
    print("readout", both, "screened_in", result["screened_in"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
