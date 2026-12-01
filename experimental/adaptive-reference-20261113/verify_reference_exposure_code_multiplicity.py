"""Recompute the exposure template readings from frozen histogram receipts."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


def multiplicity(gain):
    counts = np.zeros(256, dtype=np.int64)
    for value in range(256):
        sample = value / 255
        decoded = sample / 12.92 if sample <= .04045 else ((sample + .055) / 1.055)**2.4
        toned = min(1., decoded * np.exp(gain))
        display = 12.92 * toned if toned <= .0031308 else 1.055 * toned**(1/2.4) - .055
        counts[round(display * 255)] += 1
    return counts


def smooth(values):
    extended = np.pad(values, 2)
    return sum(count * extended[i:i+len(values)] for i, count in enumerate((1, 2, 3, 2, 1))) / 9


def residual(counts):
    logged = np.log(.5 + counts)
    return logged - smooth(logged)


def verify_reading(row, bank, gains):
    pixels = np.prod(row["shape"][:2])
    masks, residuals = [], []
    for values in row["histograms"]:
        histogram = np.array(values)
        assert histogram.shape == (256,) and histogram.sum() == pixels and histogram.min() >= 0
        mask = smooth(histogram) >= pixels / 4000
        mask[:24] = mask[215:] = False
        masks.append(mask)
        residuals.append(residual(histogram))
    support = [int(mask.sum()) for mask in masks]
    assert support == row["support"]
    if min(support) < 64:
        assert row["scores"] is row["gain"] is None
        return
    by_channel = []
    for mask, signal in zip(masks, residuals, strict=True):
        block = np.vstack((bank[:, mask], signal[mask]))
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = np.nan_to_num(np.corrcoef(block)[-1, :-1])
        by_channel.append(corr)
    scores = np.median(by_channel, axis=0)
    np.testing.assert_allclose(scores, row["scores"], rtol=1e-9, atol=1e-11)
    recorded = int(np.argmax(row["scores"]))
    assert scores[recorded] >= scores.max() - 1e-11
    np.testing.assert_allclose(row["best"], scores[recorded], atol=1e-11)
    far = np.abs(gains-gains[recorded]) > .040000001
    margin = float(scores[recorded] - max(scores[far]))
    np.testing.assert_allclose(margin, row["margin"], atol=1e-11)
    valid = scores[recorded] >= .45 and margin >= .08
    assert row["gain"] == (gains[recorded] if valid else None)


def rows(value):
    if "histograms" in value:
        yield value
        return
    for entry in value.values():
        if isinstance(entry, dict):
            yield from rows(entry)


def native_camera(base, report):
    source = base / "phone-exposure-bracket-source-checked"
    for scene, data in report["phones"].items():
        for index, kind, expected in zip((15, 16), ("camera_base", "camera_shorter"), data["input_sha"], strict=True):
            path = source / scene / f"{index}.jpg"
            assert sha256(path.read_bytes()).hexdigest() == expected
            with Image.open(path) as im:
                frame = np.asarray(im.convert("RGB"))
            receipt = data["states"][kind]["native"]
            assert sha256(frame.tobytes()).hexdigest() == receipt["rgb_sha256"]
            for c, hist in enumerate(receipt["histograms"]):
                np.testing.assert_array_equal(np.bincount(frame[..., c].ravel(), minlength=256), hist)


def verify_gates(report):
    amounts = dict(dark24=-.24, dark14=-.14, bright14=.14, bright24=.24)
    checks = []
    phones = report["phones"]
    phone_ok = set(phones)
    for codec, counts in report["verdict"].items():
        def read(states):
            return states[codec]["gain"]

        for name, cases in report["developed"].items():
            expected = {}
            for role, amount in amounts.items():
                observed = [read(item[role]) for item in cases.values()]
                expected[role] = sum(x is not None and abs(x-amount) <= .040000001 for x in observed)
            false = sum(read(item["off"]) is not None for item in cases.values())
            pass_ = min(expected.values()) * 4 >= 3 * len(cases) and false <= 1
            assert counts[name] == dict(total=len(cases), accuracy=expected, false=false, passed=pass_)
            checks.append(pass_)
        matched = [scene for scene, row in phones.items() if row["original_match"]["matched"]]
        digital = {scene for scene in matched if (x := read(phones[scene]["states"]["digital_darker"]))
                   is not None and abs(x-phones[scene]["digital_gain"]) <= .040000001}
        phone_ok &= digital
        base = sum(read(row["states"]["camera_base"]) is not None for row in phones.values())
        short = sum(read(row["states"]["camera_shorter"]) is not None for row in phones.values())
        pass_ = bool(digital) and base + short == 0
        assert counts["phone"] == dict(total=len(phones), matched=len(matched), accurate=len(digital),
                                       shorter_false=short, base_false=base, passed=pass_)
        checks.append(pass_)
        before, after = (read(report["authors"]["exposure"][key]) for key in ("off", "on"))
        correct = after is not None and after <= -.06 and (before is None or before - after >= .04)
        no_false = not any(read(frame) is not None for frame in report["authors"]["warmth"].values())
        assert counts["author"] == dict(before=before, after=after, warm_control=no_false,
                                        dark=correct, passed=correct and no_false)
        checks.append(correct and no_false)

    synth = {key: row["native"]["gain"] for key, row in report["synthetics"].items()}
    math = synth["off"] is None and all(synth[k] is not None and abs(synth[k]-v) <= .040000001
                                       and synth[k+"-dithered"] is None for k, v in amounts.items())
    assert report["valid_math"] == math and set(report["phone_same"]) == phone_ok
    assert report["passed"] == (math and bool(phone_ok) and all(checks))


def main(base, left, right):
    raw = (left / "results.json").read_bytes()
    assert raw == (right / "results.json").read_bytes()
    report = json.loads(raw)
    gains = np.array(report["gains"])
    bank = np.array([residual(multiplicity(gain)) for gain in gains])
    observations = list(rows(report))
    assert len(observations) == 198
    for row in observations:
        verify_reading(row, bank, gains)
    native_camera(base, report)
    verify_gates(report)
    print(f"Recomputed {len(observations)} histograms and verified four raw camera frames.")
    print(sha256(raw).hexdigest())


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "left", "right"):
        parser.add_argument(name, type=Path)
    main(**vars(parser.parse_args()))
