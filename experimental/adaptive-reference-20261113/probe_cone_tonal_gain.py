"""Test whether luminance-dependent gains retain more of a paired reference grade."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_cone_gain_look import (
    ARMS, BASES, EXPORT_SHA, FAMILIES, INPUTS_SHA, LIGHTS, LIMIT, REPID_RECEIPT, REPLAYS_SHA, RESULTS_SHA,
    STRENGTH, assess_family, checked_json, checked_rgb, crossed, digest, encode, linear, load_case, panel,
    repid_score, sample_indices, save, write,
)
from spatial_render import finish_spatial


CONTROL_SHA = "e9dfd6c162f1f0a4a1a6f5fdf40d37b00fd3119dcf93189681d74e0a2fec3e2e"
REGULARIZATION = .01
LUMA = np.array([.2126, .7152, .0722])
PROTOCOL = Path(__file__).with_name("cone-tonal-gain-protocol.md")


def weights(rgb):
    y = rgb @ LUMA / 255
    low = np.maximum(1 - 2*y, 0)
    high = np.maximum(2*y - 1, 0)
    return np.column_stack((low, 1-low-high, high))


def fit_gains(before, after, basis):
    _, chosen, holdout = sample_indices(before.shape)
    obs, answer = (image.reshape(-1, 3) for image in (before, after))
    x, y = obs[chosen], answer[chosen]
    good = ((x > 2) & (x < 253) & (y > 2) & (y < 253)).all(axis=1)
    count = int(good.sum())
    if count < 512:
        return None, {"usable": count, "admitted": False}
    x, y = x[good], y[good]
    coordinates = linear(x) @ basis.T
    inverse = np.linalg.inv(basis)
    channels = coordinates[:, None, :] * inverse[None, :, :]
    design = (channels[:, :, None, :] * weights(x)[:, None, :, None]).reshape(-1, 9)
    delta = np.diff(np.eye(3), axis=0)
    adjacency = np.kron(delta, np.eye(3))
    penalty = np.sqrt(REGULARIZATION * np.square(design).sum() / design.shape[1])
    system = np.vstack((design, penalty * adjacency))
    expected = np.r_[linear(y).ravel(), np.zeros(len(adjacency))]
    solved, _, rank, _ = np.linalg.lstsq(system, expected, rcond=None)
    gain = solved.reshape(3, 3)
    valid = bool(rank == 9 and ((.5 <= gain) & (gain <= 2)).all())
    error = float(np.abs(np.subtract(render(obs[holdout], basis, gain), answer[holdout], dtype=np.int16)).mean())
    return gain, {"usable": count, "rank": int(rank), "gain": gain.tolist(), "node_support": weights(x).sum(axis=0).tolist(),
                  "holdout_mae": error, "admitted": valid and error <= 3}


def render(original, basis, gain):
    rows = original.reshape(-1, 3)
    pixels = np.empty_like(rows)
    inverse = np.linalg.inv(basis)
    for start in range(0, len(rows), 256 * 1024):
        part = slice(start, start + 256 * 1024)
        src = rows[part]
        adapted = (linear(src) @ basis.T) * (weights(src) @ gain)
        pixels[part] = encode(adapted @ inverse.T)
    return pixels.reshape(original.shape)


def controls():
    axis = np.linspace(0, 255, 513)
    ramps = weights(np.repeat(axis[:, None], 3, axis=1))
    np.testing.assert_allclose(ramps.sum(axis=1), 1, atol=1e-12)
    np.testing.assert_allclose(ramps[[0, 256, 512]], np.eye(3), atol=1e-12)
    assert np.all(np.abs(np.diff(ramps, axis=0)) <= 1/256+1e-12)
    rng = np.random.default_rng(20261204)
    rgb = rng.integers(40, 205, size=(128, 128, 3), dtype=np.uint8)
    edited = np.array([[1.05, .94, .92], [1.15, 1.06, .88], [1.06, 1.03, 1.08]])
    checks = {}
    for arm, basis in BASES.items():
        gain, _ = fit_gains(rgb, rgb, basis)
        np.testing.assert_array_equal(render(rgb, basis, gain), rgb)
        fitted, stats = fit_gains(rgb, render(rgb, basis, edited), basis)
        assert stats["admitted"] and np.ptp(fitted[:, 0]) > .04
        checks[arm] = {"same_pixel_exact": True, "nonuniform_holdout_mae": stats["holdout_mae"]}
    return checks


def generate(out, references, targets, reverse):
    out.mkdir()
    receipts = {}
    for lamp in sorted(references, reverse=reverse):
        before, after = references[lamp]
        receipts[lamp] = {}
        for arm in sorted(BASES, reverse=reverse):
            basis = BASES[arm]
            gain, fit = fit_gains(before, after, basis)
            row = {"fit": fit, "renders": {}}
            receipts[lamp][arm] = row
            if gain is None:
                continue
            same, _ = fit_gains(before, before, basis)
            for target, original in sorted(targets.items(), reverse=reverse):
                np.testing.assert_array_equal(render(original, basis, same), original)
                output = finish_spatial(original, render(original, basis, gain), STRENGTH)
                row["renders"][target] = save(out / f"{target}-{lamp}-{arm}.png", output)
    return receipts


def run(base, prior, out, reverse):
    started = monotonic()
    previous = checked_json(prior / "results.json", CONTROL_SHA)
    controls_report = controls()
    out.mkdir()
    parent, repid = base / "target-lamp-crossed-look-a", base / "repid-replay-d"
    inputs = checked_json(parent / "inputs.json", INPUTS_SHA)
    repid_inputs = checked_json(repid / "render-receipt.json", REPID_RECEIPT)["input"]
    targets, repid_targets = {}, {}
    receipts = {"crossed": {}, "repid": {}}
    for family in sorted(FAMILIES, reverse=reverse):
        references, targets[family] = load_case(parent, family, inputs[family])
        pairs = {lamp: (references[f"{lamp}-off"], references[f"{lamp}-on"]) for lamp in LIGHTS}
        receipts["crossed"][family] = generate(out / family, pairs, targets[family], reverse)
    (out / "repid").mkdir()

    def picture(key, version):
        return checked_rgb(repid / "inputs" / f"{key}-{version}.png", repid_inputs[key][version]["png"])

    for target in sorted(repid_inputs, reverse=reverse):
        donor = next(key for key in repid_inputs if key != target)
        repid_targets[target] = picture(target, "original")
        pairs = {"positive": (picture(donor, "original"), picture(donor, "plus25"))}
        receipts["repid"][target] = generate(out / "repid" / target, pairs, {target: repid_targets[target]}, reverse)["positive"]
    write(out / "renders.json", receipts)
    baseline = (checked_json(parent / "results.json", RESULTS_SHA),
                checked_json(parent / "exports.json", EXPORT_SHA)["outputs"],
                checked_json(parent / "replays.json", REPLAYS_SHA))
    groups, verdicts, tiles = {}, {}, {}
    for family, samples in sorted(targets.items()):
        scores = crossed(parent, out / family, family, inputs[family], samples, receipts["crossed"][family], baseline)
        groups[family] = {}
        for target, rows, pictures in scores:
            groups[family][target] = rows
            target_label = f"{family}/{target}"
            tiles[target_label] = {"CAT16 tonal" if label == "cat16" else label: im for label, im in pictures.items()}
        verdicts[family] = {arm: assess_family(groups[family], arm) for arm in ARMS}
    external, panels = repid_score(repid, out / "repid", receipts["repid"], repid_targets)
    tiles.update({f"repid/{key}": {"CAT16 tonal" if label == "cat16_gain" else label: im
                                    for label, im in row.items()} for key, row in panels.items()})
    cheek = {name: value["regions"]["cheek_right"]["lights"]["base"]["on_matches_authored_mae"]
             for name, value in groups["gros"]["target-relit"].items() if value["regions"]}
    pass_gate = ("cat16_gain" in cheek and cheek["cat16_gain"] <= cheek["cubic"] - .5 and
                 all(row["cat16_gain"]["passed"] for row in verdicts.values()) and
                 all(row["passed"] for row in external.values()))
    write(out / "results.json", {
        "advance": pass_gate, "controls": controls_report, "groups": groups, "repid": external,
        "verdicts": verdicts, "right_cheek": cheek, "previous_constant_right_cheek": previous["right_cheek"],
        "models": "luminance-dependent gains in both named coordinates", "prior": CONTROL_SHA,
        "driver": digest(Path(__file__)), "protocol": digest(PROTOCOL), "receipts": digest(out / "renders.json"),
        "panel": panel(out / "compare.png", dict(sorted(tiles.items()))),
    })
    elapsed = monotonic() - started
    if elapsed > LIMIT:
        raise TimeoutError(f"Exceeded {LIMIT} seconds: {elapsed:.2f}")
    print(f"Gros right cheek {cheek}; advance={pass_gate}; elapsed={elapsed:.2f}s", flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("prior", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    args = cli.parse_args()
    run(args.base, args.prior, args.out, args.reverse)
