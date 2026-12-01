"""Test a single-image exposure cue from RGB8 code multiplicity."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_paired_style_response import recode
from probe_reference_highlight_plateau_exposure import known_sets
from probe_reference_relative_cast import encoded, linear


HERE = Path(__file__).resolve().parent
CODES = np.arange(256, dtype=np.uint8)
GAINS = np.r_[np.arange(-36, -5), np.arange(6, 37)] / 100
SHIFTS = {"dark24": -.24, "dark14": -.14, "bright14": .14, "bright24": .24}
CODECS = ("native", "jpeg92")
KERNEL = np.array([1, 2, 3, 2, 1]) / 9.
PHONE = "5ab5183f6174c6a90ef12d4055cc48f1428edbe60636ee6ad4581900b218222b"
INTAKE = "6658de64078a34c70b14e3117608a2c0d7857f3471e509a59721ceac524079a6"
SECONDS = 120


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed frozen archive: {path}")
    return json.loads(data)


def lookup(gain):
    return encoded(linear(CODES) * np.exp(gain))


def highpass(counts):
    logged = np.log(counts + .5)
    return logged - np.convolve(logged, KERNEL, "same")


def templates():
    return np.stack([highpass(np.bincount(lookup(gain), minlength=256)) for gain in GAINS])


def vector_score(row, bank):
    smooth = np.convolve(row, KERNEL, "same")
    ok = (CODES >= 24) & (CODES <= 214) & (smooth >= .00025 * row.sum())
    if ok.sum() < 64:
        return None, int(ok.sum())
    observation = highpass(row)[ok]
    observation -= observation.mean()
    known = bank[:, ok].copy()
    known -= known.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(known, axis=1) * np.linalg.norm(observation)
    scores = np.divide(known @ observation, norms, out=np.zeros(len(bank)), where=norms != 0)
    return scores, int(ok.sum())


def readout(frame, bank):
    counts = [np.bincount(channel.ravel(), minlength=256) for channel in frame.transpose(2, 0, 1)]
    rows = [vector_score(row, bank) for row in counts]
    support = [n for _, n in rows]
    values = dict(rgb_sha256=sha256(frame.tobytes()).hexdigest(), shape=list(frame.shape), support=support,
                  histograms=[row.tolist() for row in counts])
    if min(support) < 64:
        return dict(values, gain=None, best=None, margin=None, scores=None)
    scores = np.median([corr for corr, _ in rows], axis=0)
    chosen = int(scores.argmax())
    best = float(scores[chosen])
    different = np.abs(GAINS - GAINS[chosen]) > .040000001
    margin = float(best - scores[different].max())
    gain = float(GAINS[chosen]) if best >= .45 and margin >= .08 else None
    return dict(values, gain=gain, best=best, margin=margin, scores=scores.tolist(),
                best_gain=float(GAINS[chosen]))


def read_states(pixels, bank):
    return {codec: readout(frame, bank) for codec, frame in zip(CODECS, (pixels, recode(pixels)), strict=True)}


def developed(base, bank):
    groups, sources = known_sets(base)
    results = {}
    for name, sources_in_group in groups.items():
        cases = {}
        for label, roles in sources_in_group.items():
            initial = roles["off"]
            frames = {"off": initial, **{state: lookup(gain)[initial] for state, gain in SHIFTS.items()}}
            cases[label] = {state: read_states(frame, bank) for state, frame in frames.items()}
        results[name] = cases
    authors = {name: {role: read_states(pixels, bank) for role, pixels in roles.items()}
               for name, roles in sources.items()}
    return results, authors


def synthetic(bank):
    ramp = np.broadcast_to(CODES[None, :, None], (256, 256, 3))
    dithered = np.clip(ramp + ((np.arange(256) + .5)/256 - .5)[:, None, None], 0, 255)
    controls = {"off": read_states(ramp, bank)}
    for name, gain in SHIFTS.items():
        controls[name] = read_states(lookup(gain)[ramp], bank)
        controls[f"{name}-dithered"] = read_states(encoded(linear(dithered)*np.exp(gain)), bank)
    return controls


def raw_frame(source, scene, index):
    path = source / scene / f"{index}.jpg"
    actual = digest(path)
    with Image.open(path) as photo:
        if photo.format != "JPEG" or photo.info.get("icc_profile") is not None:
            raise ValueError("Unexpected phone file or color profile")
        return np.asarray(ImageOps.exif_transpose(photo).convert("RGB")), actual


def center_measure(base, darker, digital):
    h, w = base.shape[:2]
    zone = np.s_[h//10:h-h//10, w//10:w-w//10]
    views = [frame[zone] for frame in (base, darker, digital)]
    valid = np.logical_and.reduce([((frame >= 16) & (frame <= 239)).all(axis=-1) for frame in views])
    if valid.mean() < .5:
        return dict(coverage=float(valid.mean()), green=None, matched=False)
    values = [float(np.median(frame[..., 1][valid])) for frame in views]
    return dict(coverage=float(valid.mean()), green=values, matched=values[0]-values[1] > 2 and abs(values[1]-values[2]) <= 2)


def phone_controls(base, bank):
    camera = base / "phone-exposure-bracket-source-checked"
    archive = checked(camera / "intake.json", INTAKE)["scenes"]
    report = checked(base / "phone-exposure-bracket-a" / "results.json", PHONE)
    result = {}
    for scene, record in report.items():
        selected = next(row for row in record["comparisons"] if row["passed"])
        first, second = selected["members"]
        if (first, second) != (15, 16):
            raise ValueError("Unexpected registered camera bracket")
        nominal, hash_a = raw_frame(camera, scene, first)
        shorter, hash_b = raw_frame(camera, scene, second)
        frozen = archive[scene]["frames"]
        if [hash_a, hash_b] != [frozen[str(i)]["sha256"] for i in (first, second)]:
            raise ValueError("Camera files differ from the fixed intake")
        gain = selected["proof"]["gain_log"]
        simulated = lookup(gain)[nominal]
        result[scene] = dict(
            input_sha=[hash_a, hash_b], camera_ev=selected["tagged_ev"], digital_gain=gain,
            preview_match=selected["passed"], original_match=center_measure(nominal, shorter, simulated),
            states={name: read_states(image, bank) for name, image in
                    (("camera_base", nominal), ("camera_shorter", shorter), ("digital_darker", simulated))},
        )
    return result


def correct(observed, wanted):
    return observed is not None and abs(observed-wanted) <= .040000001


def evaluate(controls, groups, authors, phones):
    stats = {}
    for codec in CODECS:
        def gain(row):
            return row[codec]["gain"]

        entry = {}
        for name, cases in groups.items():
            count = len(cases)
            accuracy = {state: sum(correct(gain(case[state]), wanted) for case in cases.values())
                        for state, wanted in SHIFTS.items()}
            false = sum(gain(case["off"]) is not None for case in cases.values())
            entry[name] = dict(total=count, accuracy=accuracy, false=false,
                               passed=all(a >= .75*count for a in accuracy.values()) and false <= 1)
        qualified = [item for item in phones.values() if item["original_match"]["matched"]]
        true = sum(correct(gain(item["states"]["digital_darker"]), item["digital_gain"]) for item in qualified)
        false = sum(gain(item["states"]["camera_shorter"]) is not None for item in phones.values())
        base_false = sum(gain(item["states"]["camera_base"]) is not None for item in phones.values())
        entry["phone"] = dict(total=len(phones), matched=len(qualified), accurate=true, shorter_false=false,
                              base_false=base_false,
                              passed=bool(qualified) and true >= 1 and false == base_false == 0)
        before, after = [gain(authors["exposure"][role]) for role in ("off", "on")]
        warm_ok = all(gain(row) is None for row in authors["warmth"].values())
        dark_ok = after is not None and after <= -.06 and (before is None or after <= before-.04)
        entry["author"] = dict(before=before, after=after, warm_control=warm_ok, dark=dark_ok,
                               passed=warm_ok and dark_ok)
        entry["math"] = dict(off=gain(controls["off"]),
                             exact={key: gain(controls[key]) for key in SHIFTS},
                             dithered={key: gain(controls[f"{key}-dithered"]) for key in SHIFTS})
        stats[codec] = entry
    math = stats["native"]["math"]
    check = (math["off"] is None and all(correct(math["exact"][k], v) for k, v in SHIFTS.items())
             and all(value is None for value in math["dithered"].values()))
    return stats, check


def run(base, out):
    start = monotonic()
    bank = templates()
    controls = synthetic(bank)
    subjects, authors = developed(base, bank)
    phones = phone_controls(base, bank)
    stats, valid_math = evaluate(controls, subjects, authors, phones)
    phone_same = [scene for scene, row in phones.items() if row["original_match"]["matched"]
                  and all(correct(reading["gain"], row["digital_gain"])
                          for reading in row["states"]["digital_darker"].values())]
    passed = valid_math and bool(phone_same) and all(row["passed"] for entry in stats.values() for name, row in entry.items()
                               if name != "math")
    if monotonic() - start > SECONDS:
        raise TimeoutError("Exceeded the exposure readout budget")
    out.mkdir()
    summary = dict(verdict=stats, valid_math=valid_math, passed=passed, phone_same=phone_same, gains=GAINS.tolist(),
                   synthetics=controls, developed=subjects, authors=authors, phones=phones,
                   script=digest(Path(__file__)), protocol=digest(HERE/"reference-exposure-code-multiplicity-protocol.md"))
    with (out/"results.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(dict(stats=stats, valid_math=valid_math, passed=passed)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
