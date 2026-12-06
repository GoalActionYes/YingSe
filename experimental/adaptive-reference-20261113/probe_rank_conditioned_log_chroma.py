"""Screen lightness-ranked color transport using archived ordinary-input tone."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageOps

from probe_authored_portrait_axis_limits import cohort
from probe_chromaticity_tone_consensus import BASELINE, BASELINE_SHA, build_inputs, truth
from probe_darktable_info_balance import output_metrics
from probe_luma_chroma_decouple import LUMA, encoded, linear
from probe_signature_portrait_opposed_grades import passed_image
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH


TONES = "chromaticity-tone-consensus-20261206-a1"
TONE_SHA = "62cdac28bf40b078e696049ba22c1d99becd1c712a54a08807867f6039d67322"
EPSILON = .004
WINDOWS = ((0., .45), (.25, .75), (.55, 1.))
METHODS = ("global-chroma", "rank-chroma")


def coordinates(rgb):
    color = rgb + EPSILON
    return np.log(color[..., (0, 2)] / color[..., 1, None])


def observations(image):
    thumb = np.array(ImageOps.contain(Image.fromarray(image), (384, 384), Image.Resampling.LANCZOS))
    rgb = linear(thumb)
    luma = rgb @ LUMA
    valid = (luma >= .02) & (luma <= .85)
    values = luma[valid]
    order = np.argsort(values, kind="stable")
    return values[order], coordinates(rgb[valid])[order]


def statistics(colors):
    low, high = np.quantile(colors, [.05, .95], axis=0)
    bounded = np.clip(colors, low, high)
    return bounded.mean(axis=0), np.cov(bounded, rowvar=False) + np.eye(2) * .02 ** 2


def symmetric_root(matrix, inverse=False):
    values, vectors = np.linalg.eigh(matrix)
    scales = (1 / np.sqrt(values)) if inverse else np.sqrt(values)
    return (vectors * scales) @ vectors.T


def mapping(content, reference):
    src, src_cov = statistics(content)
    ref, ref_cov = statistics(reference)
    root, inverse = symmetric_root(src_cov), symmetric_root(src_cov, inverse=True)
    operator = inverse @ symmetric_root(root @ ref_cov @ root) @ inverse
    values, vectors = np.linalg.eigh((operator + operator.T) / 2)
    return src, ref, (vectors * values.clip(.75, 1.33)) @ vectors.T


def change(color, operator):
    start, end, matrix = operator
    return np.clip((color - start) @ matrix + end - color, -.25, .25)


def slice_ranks(values, low, high):
    return values[int(len(values) * low):int(len(values) * high)]


def image_for(light, log_ratio):
    red, blue = np.moveaxis(np.exp(log_ratio), -1, 0)
    mixture = np.stack((red, np.ones_like(red), blue), axis=-1)
    rgb = mixture * ((light + EPSILON) / (mixture @ LUMA))[..., None] - EPSILON
    chroma = rgb - light[..., None]
    room = np.where(chroma >= 0, 1 - light[..., None], light[..., None])
    safe = np.divide(room, np.abs(chroma), out=np.full_like(chroma, np.inf), where=chroma != 0)
    limit = np.minimum(1., safe.min(axis=-1))
    image = np.rint(encoded(light[..., None] + limit[..., None] * chroma)).astype(np.uint8)
    return image, float(np.mean(limit < 1. - 1e-8))


def color_pair(original, reference, tone):
    if np.array_equal(original, reference):
        return dict.fromkeys(METHODS, original.copy()), {"route": "identity"}
    distribution, content = observations(original)
    _, destination = observations(reference)
    if min(len(content), len(destination)) < 128:
        return dict.fromkeys(METHODS, tone.copy()), {"route": "insufficient-global-support"}
    source = linear(original)
    query = coordinates(source)
    proposed_light = linear(tone) @ LUMA
    whole = change(query, mapping(content, destination))
    maps = []
    for low, high in WINDOWS:
        first, second = (slice_ranks(x, low, high) for x in (content, destination))
        maps.append(mapping(first, second) if min(len(first), len(second)) >= 128 else None)
    bands = np.stack([change(query, arm) if arm is not None else whole for arm in maps])
    rank = np.searchsorted(distribution, source @ LUMA, side="right") / len(distribution)
    early = np.clip((rank - .225) / .275, 0, 1)[..., None]
    late = np.clip((rank - .5) / .275, 0, 1)[..., None]
    conditioned = (1 - early) * bands[0] + early * ((1 - late) * bands[1] + late * bands[2])
    result = {key: image_for(proposed_light, query + STRENGTH * delta)
              for key, delta in zip(METHODS, (whole, conditioned), strict=True)}
    receipts = {"route": "color", "bands_supported": sum(m is not None for m in maps),
                "samples": [len(content), len(destination)],
                "gamut_limited_fraction": {key: item[1] for key, item in result.items()}}
    return {key: item[0] for key, item in result.items()}, receipts


def controlled():
    y = np.repeat(np.linspace(.08, .6, 192)[:, None], 160, axis=1)
    nominal = np.repeat(np.rint(encoded(y))[..., None], 3, axis=-1).astype(np.uint8)
    cool, warm = np.array([-.24, .18]), np.array([.24, -.18])
    first = np.where(y[..., None] >= np.median(y), warm, cool)
    second = np.where(y[..., None] >= np.median(y), cool, warm)
    a, b = (image_for(y, shifts)[0] for shifts in (first, second))
    values = {}
    for method in METHODS:
        left = color_pair(nominal, a, nominal)[0][method].astype(np.int16)
        right = color_pair(nominal, b, nominal)[0][method].astype(np.int16)
        values[method] = float(np.abs(left - right).mean())
    assert values["rank-chroma"] > values["global-chroma"] + 1.
    return values


def render(base, out, inputs, reverse):
    tone_dir = base / TONES
    frozen = checked_json(tone_dir / "predictions.json", TONE_SHA)
    result = {}
    for name in sorted(inputs, reverse=reverse):
        record = inputs[name]
        original = record["target"]
        identity, route = color_pair(original, original, 255 - original)
        assert route["route"] == "identity"
        for pixels in identity.values():
            np.testing.assert_array_equal(pixels, original)
        result[name] = {}
        for phase, reference in record["states"].items():
            checksum = frozen[name][phase]["outputs"]["global-curve"]
            tone = checked_rgb(tone_dir / f"{name}-{phase}-global-curve.png", checksum)
            candidates, note = color_pair(original, reference, tone)
            result[name][phase] = {"tone_image": checksum, "notes": note,
                                   "outputs": {key: save(out / f"{name}-{phase}-{key}.png", pixels)
                                               for key, pixels in candidates.items()}}
    return result


def score(base, out, results, inputs, states):
    authors = {name: (source, after, masks) for name, source, after, _, masks, _ in cohort(base)}
    cases, boards = {}, {}
    for name, item in sorted(results.items()):
        data = inputs[name]
        original = data["target"]
        expected, masks = truth(base, states, data, authors)
        old = {p: checked_rgb(base / TONES / f"{name}-{p}-global-curve.png", row["tone_image"])
               for p, row in item.items()}
        versions = {"13": data["baseline"], "old-chroma": old}
        for method in METHODS:
            versions[method] = {p: checked_rgb(out / f"{name}-{p}-{method}.png", row["outputs"][method])
                                for p, row in item.items()}
        readings = {method: output_metrics(original, expected, frames, masks) for method, frames in versions.items()}
        start, proposed = (readings[key]["results"] for key in ("13", "rank-chroma"))
        lost = [(phase, area) for phase, areas in start.items() for area, row in areas.items()
                if passed_image({area: row}) and not passed_image({area: proposed[phase][area]})]
        cases[name] = {"kind": data["kind"], "scores": readings, "lost": lost}
        boards[name] = {"13": versions["13"]["on"], "old chroma": old["on"], "global": versions["global-chroma"]["on"],
                        "rank": versions["rank-chroma"]["on"], "desired": expected}
    return cases, panel(out / "compare.png", boards)


def run(base, out, reverse):
    start = monotonic()
    control = controlled()
    out.mkdir()
    baseline = checked_json(base / BASELINE / "results.json", BASELINE_SHA)
    inputs, states = build_inputs(base, baseline)
    inputs = {name: item for name, item in inputs.items() if item["kind"] in ("author", "capture")}
    results = render(base, out, inputs, reverse)
    json_to(out / "predictions.json", results)
    cases, board = score(base, out, results, inputs, states)
    json_to(out / "evidence.json", {"cases": cases, "control": control, "board": board, "tones_sha256": TONE_SHA})
    print(f"Completed in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
