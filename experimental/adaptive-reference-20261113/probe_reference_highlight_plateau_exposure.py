"""Read a possible tone-endpoint imprint using only the current reference pixels."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_dast_exposure_response import load_inputs
from probe_paired_style_response import author_sets, read_photo, recode, transform
from probe_reference_relative_cast import encoded, linear, selected_sources


CODECS = ("native", "jpeg92")
WIDER_RANGE = (-1.5, 0.)
GAINS = {"dark14": -.14, "dark24": -.24}
SECONDS = 120


def thumbnail(frame):
    image = Image.fromarray(frame)
    image.thumbnail((512, 512), Image.Resampling.BILINEAR)
    return np.asarray(image)


def effective_gain(level):
    return float(np.log(linear(np.asarray(level))))


def readout(frame):
    grid_h, grid_w = (size // 4 for size in frame.shape[:2])
    if not min(grid_h, grid_w):
        raise ValueError("Not enough pixels for one plateau block")
    tiles = frame[:grid_h*4, :grid_w*4].reshape(grid_h, 4, grid_w, 4, 3)
    axes = (1, 3, 4)
    spread = tiles.max(axis=axes).astype(np.int16) - tiles.min(axis=axes)
    level = np.rint(tiles.mean(axis=axes)).astype(np.int16)
    top = float(np.quantile(level, .98))
    border = np.pad(level, 1, mode="edge")
    around = np.minimum.reduce((border[:-2, 1:-1], border[2:, 1:-1], border[1:-1, :-2], border[1:-1, 2:]))
    selected = ((spread <= 2) & (level >= 205) & (level <= 253) & (np.abs(level-top) <= 2)
                & (level-around >= 8))
    candidates = int(selected.sum())
    white_edges = int(((spread == 0) & (level == 255) & (255-around >= 8)).sum())
    if not candidates:
        return dict(level=None, count=0, candidates=0, tiles=level.size, top98=top, gain=None,
                    white_edge_tiles=white_edges)
    hist = np.bincount(level[selected], minlength=256)
    chosen = int(np.argmax(hist))
    count = int(hist[chosen-1:chosen+2].sum())
    gain = effective_gain(chosen) if count >= 8 and count > .001 * level.size and count >= .6 * candidates else None
    return dict(level=chosen, count=count, candidates=candidates, tiles=level.size, top98=top, gain=gain,
                white_edge_tiles=white_edges)


def picture_readings(frame):
    result = {}
    for variant, image in zip(CODECS, (frame, recode(frame)), strict=True):
        sample = thumbnail(image)
        result[variant] = dict(rgb_sha256=sha256(sample.tobytes()).hexdigest(),
                               white255=float(np.all(sample == 255, axis=-1).mean()),
                               median_green=float(np.median(sample[..., 1])), **readout(sample))
    return result


def transform_states(original, warm=None):
    cases = {"off": original, **{name: transform(original, (0, gain)) for name,gain in GAINS.items()}}
    if warm is not None:
        cases["warm"] = warm
    return cases


def known_sets(base):
    photos = selected_sources(base)
    cases = {}
    for name in ("clemons09", "clemons10"):
        cases[name] = {key: transform_states(read_photo(*row["off"]), read_photo(*row["on"]))
                       for key, row in photos[name].items()}
    cases["gros"] = {f"{name}-{light}": transform_states(read_photo(*row["off"]))
                     for name in ("gros2", "gros3", "gros4") for light,row in photos[name].items()}
    authored = author_sets(base, photos["mairi"]["author_choice"])
    authors = {name: {key: read_photo(*photo) for key, photo in group.items()} for name, group in authored.items()}
    return cases, authors


def match_exposure(original, captured):
    median = float(np.median(captured[..., 1]))
    before = float(np.median(original[..., 1]))
    green = linear(original[..., 1])

    def search(bounds):
        lo, hi = bounds
        for _ in range(18):
            middle = (hi + lo) / 2.
            if np.median(encoded(np.exp(middle) * green)) < median:
                lo = middle
            else:
                hi = middle
        measured = [(value, float(np.median(encoded(np.exp(value) * green)))) for value in (lo, hi)]
        return min(measured, key=lambda pair: (abs(pair[1]-median), abs(pair[0])))

    band = search((effective_gain(205), effective_gain(253)))
    gain, after = band if abs(band[1]-median) <= 2. else search(WIDER_RANGE)
    clipped_range = encoded(np.exp(gain)).item() in range(205, 254)
    return gain, dict(matched=abs(after-median) <= 2. and before > median + 2., detectable_range=clipped_range,
                      medians=[before, median, after])


def optical_sets(base):
    path = base / "dast-example-v1/example-data.zip"
    cases = {}
    for number, (_, rows) in enumerate(load_inputs(path), 1):
        gain, record = match_exposure(rows["nominal"], rows["ue1"])
        cases[str(number)] = (dict(rows, digital_match=transform(rows["nominal"], (0, gain))), dict(record, gain=gain))
    return cases


def detected(readings, stage, codec):
    return readings[stage][codec]["gain"]


def right_gain(estimated, wanted):
    return estimated is not None and abs(estimated - wanted) <= .04


def grade_cases(cases, dast, authors):
    report = {codec: {} for codec in CODECS}
    for codec, counts in report.items():
        for family, pictures in cases.items():
            result = {state: sum(right_gain(detected(values, state, codec), gain) for values in pictures.values())
                      for state, gain in GAINS.items()}
            false = {state: sum(state in case and detected(case, state, codec) is not None for case in pictures.values())
                     for state in ("off", "warm") if any(state in case for case in pictures.values())}
            counts[family] = dict(total=len(pictures), accurate=result, false=false,
                                  passed=all(n >= .75*len(pictures) for n in result.values()) and all(v <= 1 for v in false.values()))
        matched = [item for item in dast.values() if item["match"]["matched"]]
        admitted = [item for item in matched if item["match"]["detectable_range"]]
        wanted_accuracy = sum(right_gain(detected(case["states"], "digital_match", codec), case["match"]["gain"])
                              and detected(case["states"], "ue1", codec) is None for case in admitted)
        optical_false = sum(score[codec]["gain"] is not None for row in dast.values()
                            for role,score in row["states"].items() if role != "digital_match")
        counts["dast"] = dict(matched=len(matched), admitted=len(admitted), accurate= wanted_accuracy, optical_false=optical_false,
                              passed=len(admitted) >= 4 and wanted_accuracy >= .75*len(admitted) and optical_false <= 1)
        off, on = [detected(authors["exposure"], stage, codec) for stage in ("off", "on")]
        author_dark = on is not None and on <= (off if off is not None else 0.) - .04
        author_warm = all(detected(authors["warmth"], stage, codec) is None for stage in ("off", "on"))
        scope = "paired_direction" if off is not None else "on_detection_only"
        counts["author"] = dict(warm_control=author_warm, dark=author_dark, dark_scope=scope, passed=author_warm and author_dark)
    return report


def synthetic_control():
    ramp = np.tile(np.arange(256, dtype=np.uint8) // 2, (256, 1))
    ramp = np.repeat(ramp[..., None], 3, axis=-1)
    base = ramp.copy()
    base[32:160, 32:160, :] = 255
    synthetic = picture_readings(transform(base, (0., -.14)))
    assert all(right_gain(row["gain"], -.14) for row in synthetic.values()), synthetic
    assert all(row["gain"] is None for row in picture_readings(base).values())
    assert all(row["gain"] is None for row in picture_readings(ramp).values())
    shifted = ramp.copy()
    shifted[35:163, 35:163, :] = 255
    return dict(aligned=synthetic, shifted=picture_readings(transform(shifted, (0., -.14))))


def run(base, output):
    started = monotonic()
    synthetic = synthetic_control()
    cases, authors = known_sets(base)
    cases = {name: {key: {tag: picture_readings(image) for tag,image in stages.items()} for key,stages in rows.items()}
             for name, rows in cases.items()}
    authors = {name: {key: picture_readings(image) for key,image in pair.items()} for name,pair in authors.items()}
    dast = {key: dict(match=match, states={role: picture_readings(image) for role, image in states.items()})
            for key,(states,match) in optical_sets(base).items()}
    verdict = grade_cases(cases, dast, authors)
    if monotonic() - started > SECONDS:
        raise TimeoutError("Reference exposure test exceeded CPU budget")
    result = dict(cases=cases, dast=dast, authors=authors, synthetic=synthetic, verdict=verdict,
                  passed=all(row["passed"] for scope in verdict.values() for row in scope.values()))
    output.mkdir()
    with (output / "results.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(verdict), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    run(arguments.base, arguments.output)
