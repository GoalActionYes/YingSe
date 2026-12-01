"""Render the frozen portrait predictor with a soft blue headroom curve."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np

from probe_paired_style_axis_control import CONTROL, PARENT, PARENT_DIR, look_at
from probe_paired_style_response import EXPORTS, REGIONS, grade, put, read_photo
from probe_reference_relative_cast import digest, encoded, json_from, linear
from verify_clemons_frontal_warmth import BOUNDS, project_color


HERE = Path(__file__).resolve().parent
AXIS = "8f82b2a9adb75e22441535fd6dca2fc7cc917a183e6e8a9f3aec584f0968589b"
AXIS_DIR = "paired-style-axis-control-full-a"
INPUTS = ("frozen", "exposure_known")
ARMS = ("legacy", "shoulder", "uniform")
CODES = np.arange(256, dtype=np.uint8)
BASE = linear(CODES)
CHANNELS = np.arange(3)
BUDGET = 240


def styled_lut(warmth, exposure, shoulder=False):
    exposed = BASE * np.exp(exposure)
    requested = BASE * np.exp(exposure - warmth)
    blue = requested.copy()
    if shoulder and warmth < 0.:
        room = 1. - exposed
        delta = exposed * np.expm1(-warmth)
        active = (room > 0.) & (delta > .5 * room)
        h = room[active] * .5
        blue[active] = 1. - h * np.exp(-(delta[active]-h)/h)
    return np.stack((encoded(exposed), encoded(exposed), encoded(blue)), axis=-1)


def mix_lut(styled):
    return np.rint((CODES[:, None].astype(np.float32) / 255 * .2
                    + styled.astype(np.float32) / 255 * .8) * 255).astype(np.uint8)


def mean_delta(counts, curve, neutral):
    delta = curve[:, 2].astype(np.int16) - neutral[:, 2]
    return float(np.average(np.abs(delta), weights=counts))


def uniform_lut(counts, settings, wanted, neutral):
    warmth, exposure = settings
    if warmth >= 0.:
        table = mix_lut(styled_lut(*settings))
        return table, 1., mean_delta(counts, table, neutral)
    low, high = 0., 1.
    for _ in range(28):
        midpoint = (low+high)*.5
        table = mix_lut(styled_lut(warmth*midpoint, exposure))
        if mean_delta(counts, table, neutral) < wanted:
            low = midpoint
        else:
            high = midpoint

    options = []
    for scale in (low, high, 1.):
        table = mix_lut(styled_lut(warmth*scale, exposure))
        actual = mean_delta(counts, table, neutral)
        options.append((abs(actual-wanted), -scale, table, actual))
    _, negative_scale, table, actual = min(options, key=lambda row: row[:2])
    return table, -negative_scale, actual


def blue_clipped(hist, blue, neutral):
    return float(hist[(blue[:, 2] == 255) & (neutral[:, 2] < 255)].sum() / hist.sum())


def render_choices(target, histogram, settings):
    legacy_input = styled_lut(*settings)
    shoulder_input = styled_lut(*settings, shoulder=True)
    neutral_input = styled_lut(0., settings[1])
    legacy, shoulder, neutral = map(mix_lut, (legacy_input, shoulder_input, neutral_input))
    wanted = mean_delta(histogram, shoulder, neutral)
    uniform, scale, actual = uniform_lut(histogram, settings, wanted, neutral)
    results = {}
    for name, curve in zip(ARMS, (legacy, shoulder, uniform), strict=True):
        np.testing.assert_array_equal(curve[:, :2], legacy[:, :2])
        results[name] = curve[target, CHANNELS]
    if settings[0] >= 0.:
        np.testing.assert_array_equal(results["shoulder"], results["legacy"])
    return results, dict(
        scale=scale, shoulder_mean_blue=wanted, uniform_mean_blue=actual, matched=abs(actual-wanted) <= .05,
        new_mixed_clip={name: blue_clipped(histogram, table, neutral)
                        for name, table in zip(ARMS, (legacy, shoulder, uniform), strict=True)},
        preblend_new_255={"legacy": blue_clipped(histogram, legacy_input, neutral_input),
                          "shoulder": blue_clipped(histogram, shoulder_input, neutral_input)},
        legacy_preblend_over=float(histogram[BASE*np.exp(settings[1]-settings[0]) > 1.].sum() / histogram.sum()),
        exposure_only_preblend_over=float(histogram[BASE*np.exp(settings[1]) > 1.].sum() / histogram.sum()),
    )


def saved_legacy(base, folder, mode, slug, record):
    if "archive" in record:
        return base/PARENT_DIR/folder/f"{slug}.png", record["archive"]
    return base/AXIS_DIR/folder/mode/f"{slug}.png", record["output"]


def render_group(target, base, out, case_folder, cases):
    histogram = np.bincount(target[..., 2].ravel(), minlength=256)
    registry = {}
    for input_mode in INPUTS:
        state_registry = {}
        for slug, prior in cases["exports"][input_mode].items():
            old_path, old_sha = saved_legacy(base, case_folder, input_mode, slug, prior)
            baseline = read_photo(old_path, old_sha)
            frames, effects = render_choices(target, histogram, prior["weights"])
            np.testing.assert_array_equal(baseline, frames["legacy"])
            files = {"legacy": {"path": old_path.relative_to(base).as_posix(), "sha": old_sha, "archived": True}}
            for variant in ARMS[1:]:
                image = frames[variant]
                if np.array_equal(image, baseline):
                    files[variant] = files["legacy"]
                else:
                    relative = case_folder / input_mode / variant / f"{slug}.png"
                    files[variant] = {"path": relative.as_posix(), "sha": put(out/relative, image), "archived": False}
            state_registry[slug] = dict(weights=prior["weights"], effects=effects, files=files)
        registry[input_mode] = state_registry
    return registry


def score_group(target, base, out, registry, name, group, previous, bounds):
    wanted = CONTROL["gros" if group == "gros" else "clemons"]
    truth = {role: grade(target, pair) for role, pair in wanted.items()}
    zones = tuple(previous["scores"]["frozen"]["zones"])
    results = {}
    for source, rows in registry.items():
        results[source] = {}
        for variant in ARMS:
            frames = {}
            for slug, item in rows.items():
                case, role = slug.rsplit("-", 1)
                record = item["files"][variant]
                path = (base if record["archived"] else out)/record["path"]
                frames.setdefault(case, {})[role] = read_photo(path, record["sha"])
            score = {zone: look_at(frames, truth, target, name, zone, bounds) for zone in zones}
            results[source][variant] = dict(zones=score, passed=all(row["passed"] for row in score.values()))
        assert results[source]["legacy"] == previous["scores"][source]
    return results


def checks(zones):
    result = {}
    for zone, row in zones.items():
        result[(zone, "common")] = row["common"] >= .5
        result[(zone, "off_span")] = row["off_span"] <= 3.
        for case, result_row in row["cases"].items():
            for key in ("warm", "dark"):
                if result_row[key] is not None:
                    result[(zone, case, key)] = result_row[key]["passed"]
            for role, endpoint in result_row["ends"].items():
                result[(zone, case, role, "endpoint")] = endpoint["rgb"] <= 3.
    return result


def frozen_clip_regions(original, before, base, output):
    wanted = grade(original, CONTROL["gros"]["on"]).astype(np.int32) - original
    desired = project_color(wanted)
    blue = BASE[original[..., 2]]
    result = {}
    for key in ("gros2-cold", "gros4-cold"):
        rows = [before[f"{key}-{role}"] for role in ("off", "on")]
        clipped = np.logical_or.reduce([blue*np.exp(e-w) > 1. for w, e in (row["weights"] for row in rows)])
        regions = {"legacy_clipped": clipped, "remaining": ~clipped}
        item = dict(clipped=float(clipped.mean()), shares={})
        for variant in ARMS:
            pics = []
            for row in rows:
                info = row["files"][variant]
                path = (base if info["archived"] else output) / info["path"]
                pics.append(read_photo(path, info["sha"]).astype(np.int32))
            measured = project_color(pics[1] - pics[0])
            estimates = {}
            for name, region in regions.items():
                a, b = measured[region].astype(float), desired[region].astype(float)
                estimates[name] = float(np.vdot(a,b) / np.vdot(b,b))
            item["shares"][variant] = estimates
        result[key] = item
    return result


def decision(data):
    auto_new, auto_losses, unmatched = [], [], []
    whole = data["linus/gros"]["scores"]["exposure_known"]
    difficult = ("gros2-cold", "gros4-cold")
    passed = {variant: [key for key in difficult if whole[variant]["zones"]["whole"]["cases"][key]["warm"]["passed"]]
              for variant in ARMS}
    for name, group in data.items():
        rows = group["scores"]["frozen"]
        if rows["shoulder"]["passed"] and not rows["legacy"]["passed"]:
            auto_new.append(name)
        old, new = (checks(rows[variant]["zones"]) for variant in ("legacy", "shoulder"))
        auto_losses.extend([name, *key] for key, success in old.items() if success and not new[key])
        unmatched.extend([name, mode, slug] for mode, items in group["exports"].items()
                         for slug, item in items.items() if not item["effects"]["matched"])
    relevant = data["linus/gros"]["exports"]["exposure_known"]
    compared = [key for key in difficult if all(relevant[f"{key}-{role}"]["effects"]["matched"]
                                               for role in ("off", "on"))]
    conditional = (len(passed["shoulder"]) == len(compared) == len(difficult)
                   and len(passed["shoulder"]) > len(passed["uniform"]))
    return dict(auto_new=auto_new, auto_losses=auto_losses, unmatched=unmatched,
                known_exposure_checks=passed, known_exposure_matched=compared, known_exposure_benefit=conditional,
                continue_route=bool(auto_new and not auto_losses and conditional))


def run(base, output):
    started = monotonic()
    previous = json_from(base/AXIS_DIR/"results.json", AXIS)["data"]
    targets = json_from(base/"clemons-frontal-warmth-a/exports.json", EXPORTS)["13"]["targets"]
    originals = {name: read_photo(base/"portrait-white-balance-choice-a/inputs"/f"{name}.png", targets[name])
                 for name in previous}
    output.mkdir()
    frozen = {}
    for name, groups in previous.items():
        for group, states in groups.items():
            case_folder = Path(name)/group
            registry = render_group(originals[name], base, output, case_folder, states)
            frozen[case_folder.as_posix()] = registry
    with (output/"exports.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(frozen, stream, indent=2, allow_nan=False)
        stream.write("\n")
    bounds = json_from(BOUNDS, REGIONS)
    trials = {}
    for name, groups in previous.items():
        for group, states in groups.items():
            key = f"{name}/{group}"
            registry = frozen[key]
            scores = score_group(originals[name], base, output, registry, name, group, states, bounds)
            trials[key] = dict(scores=scores, exports=registry)

    final = decision(trials)
    clip = frozen_clip_regions(originals["linus"], frozen["linus/gros"]["exposure_known"], base, output)
    if monotonic() - started > BUDGET:
        raise TimeoutError("Blue headroom replay exceeded the CPU budget")
    with (output/"results.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(dict(source=AXIS, parent=PARENT, exports_sha=digest(output/"exports.json"),
                       script=digest(Path(__file__)), protocol=digest(HERE/"portrait-blue-headroom-protocol.md"),
                       result=final, clip=clip, data=trials), stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(final), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.base, args.output)
