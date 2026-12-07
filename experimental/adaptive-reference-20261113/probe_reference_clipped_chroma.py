"""Test whether clipped reference pixels carry misleading chroma to the frozen matcher."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_gros_video_light_compare import STYLES as GROS_STYLES, load, score
from probe_target_mirror_chroma import digest, panel, save
from region_histogram import weighted_histogram
from spatial_render import PreparedSpatial, SpatialEngine, finish_spatial
from training_checks import finite_output


PROTOCOL = Path(__file__).with_name("reference-clipped-chroma-protocol.md")
GROS_ROOT = "gros-video-light-compare-20261207"
GROS_RECEIPT = "5a42c9c990ed4e9ec25da27399b88dcad41dc299110adba0d6b842f171bbbe91"
STRENGTH = .8


def chroma_weights(reference):
    """Bilinear coverage in the same 256-pixel-wide analysis lattice."""
    raw = (reference < 254).all(axis=-1).astype(np.uint8) * 255
    return np.array(Image.fromarray(raw).resize((256, 256), Image.Resampling.BILINEAR))


def condition(engine, reference):
    pixels = engine.analysis(reference)
    chroma = engine.api["srgb_to_ycbcr"](pixels)
    baseline = engine.api["batch_histogram_1D"](chroma)
    coverage = chroma_weights(reference)
    support = float(coverage.mean() / 255)
    if support == 1 or support < .5:
        return baseline, baseline, support
    # A shared factor cancels on normalization. Division by 256 keeps sums
    # of all weights on a binary grid exactly representable in float32.
    weights = torch.from_numpy(coverage).to(engine.device, dtype=torch.float32)[None, None] / 256
    reduced = weighted_histogram(chroma, weights)
    return baseline, torch.cat((baseline[:, :1], reduced[:, 1:]), dim=1), support


class Renderer:
    def __init__(self, engine, target, strength):
        self.engine, self.target, self.strength = engine, target, strength
        thumbnail = engine.analysis(target)
        self.histogram = engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](thumbnail))
        self.low = engine.api["TF"].resize(thumbnail, (64, 64), antialias=True)

    @torch.inference_mode()
    def compare(self, reference, historical=None):
        target = self.target
        if np.array_equal(target, reference):
            return {"original": target.copy(), "censored": target.copy()}, {"reason": "identical image"}
        engine = self.engine
        first, second, support = condition(engine, reference)
        np.testing.assert_array_equal(first[:, :1].cpu(), second[:, :1].cpu())
        pictures = {}
        for label, h in (("original", first), ("censored", second)):
            if label == "censored" and torch.equal(first, second):
                pictures[label] = pictures["original"].copy()
                continue
            grid = engine.api["lowpass"](engine.model.apply_grid(self.low, torch.cat((self.histogram, h), 1)))
            finite_output(grid, (1, 13, 8, 16, 16))
            pictures[label] = finish_spatial(target, PreparedSpatial(engine, grid, {}).apply(target), self.strength)
        if historical is not None:
            np.testing.assert_array_equal(pictures["original"], historical)
        return pictures, {"chroma_support": support, "histogram_changed": not torch.equal(first, second)}


def negative_controls(engine):
    pattern = np.tile(np.array([[95, 124, 167], [71, 73, 68], [184, 138, 107]], np.uint8), (56, 25, 1))
    runner = Renderer(engine, pattern, STRENGTH)
    for label, reference in (("identity", pattern), ("no clipping", pattern[:, ::-1].copy()),
                             ("all white", np.full_like(pattern, 255))):
        results, details = runner.compare(reference)
        np.testing.assert_array_equal(results["original"], results["censored"])
        if label == "identity":
            np.testing.assert_array_equal(results["censored"], pattern)
        elif label == "all white":
            assert details["chroma_support"] == 0
        else:
            assert details["chroma_support"] == 1
    clipped = pattern.copy()
    clipped[:14, :, 2] = 255
    assert .73 <= chroma_weights(clipped).mean() / 255 <= .77
    exact, _ = Renderer(engine, clipped, STRENGTH).compare(clipped)
    np.testing.assert_array_equal(exact["censored"], clipped)
    frames, info = runner.compare(clipped)
    assert info["histogram_changed"] and not np.array_equal(frames["censored"], frames["original"])


def clipping(before, after):
    return float((((after == 0) & (before != 0)) | ((after == 255) & (before != 255))).any(axis=-1).mean())


def compare_gros(base, out, engine, reverse):
    from probe_openstill_look_intake import apply_table, read_tables

    origin = base / GROS_ROOT
    packet = origin / "results.json"
    if digest(packet) != GROS_RECEIPT:
        raise ValueError("Gros workbench receipt changed")
    earlier = json.loads(packet.read_bytes())
    target = load(origin / "input-target.png")
    tables, _, _ = read_tables(base / "openstill-look-intake-source")
    expected = {s: finish_spatial(target, apply_table(target, tables[s]), STRENGTH) for s in GROS_STYLES}
    runner = Renderer(engine, target, STRENGTH)
    original, censored, observations, views = {}, {}, {}, {}
    labels = sorted(earlier["scores"], reverse=reverse)
    for label in labels:
        original[label], censored[label], observations[label] = {}, {}, {}
        for phase in ("off", *GROS_STYLES):
            filename = f"{label}-{phase}"
            guide = load(origin / f"input-{filename}.png")
            archive = load(origin / f"output-{filename}.png", earlier["rendered_sha256"][label][phase])
            frames, info = runner.compare(guide, archive)
            original[label][phase], censored[label][phase] = frames.values()
            observations[label][phase] = dict(info, sha256=save(out / f"gros-{filename}.png", frames["censored"]),
                                               new_clipped=clipping(*frames.values()))
            if phase in ("off", "golden-hour"):
                views[filename] = {"target": target, "reference": guide, **frames,
                                   "expected": target if phase == "off" else expected[phase]}
    scores = {"original": score(target, expected, original), "censored": score(target, expected, censored)}
    if scores["original"] != earlier["scores"]:
        raise AssertionError("Gros baseline did not reproduce")
    joint, regressions = {}, []
    for scene, areas in scores["censored"].items():
        joint[scene] = True
        for area, row in areas.items():
            old = scores["original"][scene][area]
            if row["off_mae"] > old["off_mae"]+1:
                regressions.append(f"{scene}/off/{area}")
            joint[scene] &= row["off_mae"] <= 3
            for style, value in row["styles"].items():
                if value["absolute_mae"] > old["styles"][style]["absolute_mae"]+1:
                    regressions.append(f"{scene}/{style}/{area}")
                joint[scene] &= value["absolute_mae"] <= 3
                if value["response_percent"] is not None:
                    joint[scene] &= 75 <= value["response_percent"] <= 125 and value["edit_delta_mae"] <= 3
    panel(out / "gros-comparison.png", dict(sorted(views.items())))
    return {"scores": scores, "observations": observations, "passed": joint, "regressions": regressions}


def compare_authors(base, out, engine, reverse):
    from probe_authored_portrait_axis_limits import cohort
    from probe_canon_authored_cross_scene import reference_pairs
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image

    donors = dict(reference_pairs(base))
    report, views = {}, {}
    for name, target, native, baseline, masks, _ in sorted(cohort(base), key=lambda r: r[0], reverse=reverse):
        runner = Renderer(engine, target, STRENGTH)
        desired = finish_spatial(target, native, STRENGTH)
        edited, reports = {}, {}
        for phase, guide in donors[name].items():
            rendered, info = runner.compare(guide, baseline[phase])
            edited[phase] = rendered["censored"]
            reports[phase] = dict(info, png_sha256=save(out / f"author-{name}-{phase}.png", edited[phase]),
                                  new_clipped=clipping(*rendered.values()))
            views[f"{name}-{phase}"] = {"target": target, "reference": guide, **rendered,
                                         "expected": target if phase == "unchanged" else desired}
        old = evaluate(name, target, desired, baseline, masks)["regions"]
        new = evaluate(name, target, desired, edited, masks)["regions"]
        regression = [f"{phase}/{area}" for phase in ("off", "on", "difference") for area, value in new[phase].items()
                      if value["available"] and old[phase][area]["available"] and value["mae"] > old[phase][area]["mae"]+1]
        report[name] = {"original": old, "censored": new, "reports": reports, "regressions": regression,
                        "joint": all(passed_image(rows) for rows in new.values())}
    panel(out / "authors-comparison.png", dict(sorted(views.items())))
    return report


def compare_jianying(base, out, engine):
    from probe_gmm_l2_cross_scene import PORTRAIT_INPUTS
    from probe_jianying_portrait_strength import SIZE, cheek_warmth, measure_responses, sample

    source = base / "jianying-native-cross-scene-20261207"
    files = {key: source / row[0] for key, row in PORTRAIT_INPUTS.items()}
    inputs = {key: load(files[key], item[1]) for key, item in PORTRAIT_INPUTS.items()}
    raw = sample(files["target"].read_bytes(), SIZE)
    target = inputs["target"]
    runner = Renderer(engine, target, 1.)
    reports, views, scores = {}, {}, {}
    for key in ("cyan", "warm"):
        images, support = runner.compare(inputs[key])
        reports[key] = dict(support, new_clipped=clipping(*images.values()))
        views[key] = {"target": target, "reference": inputs[key], **images}
        for arm, frame in images.items():
            path = out / f"jianying-{key}-{arm}.png"
            save(path, frame)
            scores.setdefault(arm, {})[key] = sample(path.read_bytes(), SIZE)
    result = {}
    for arm, rows in scores.items():
        response = measure_responses(raw, rows["cyan"], rows["warm"])
        cool = -sum(response["cyan_vs_bypass"][side]["red_minus_blue"] for side in ("left_cheek", "right_cheek"))/2
        warm = cheek_warmth(response)
        pale = [abs(response["cyan_vs_bypass"][area]["red_minus_blue"]) for area in ("left_screen", "right_screen")]
        clip = max(rows[phase][area]["clipping"]-raw[area]["clipping"] for phase in rows for area in raw)
        result[arm] = {"cyan": cool, "warming": warm, "pale": pale,
                       "new_region_clipping": clip, "response": response,
                       "passes": (0 <= cool <= 35.21*.75 and abs(warm-10.47) <= 2 and
                                  all(a <= b for a, b in zip(pale, (9.93, 5.07))) and clip <= .01)}
    panel(out / "jianying-comparison.png", views)
    return {"shows": result, "reports": reports}


def run(base, out, reverse):
    timer = monotonic()
    torch.set_num_threads(2)
    engine = SpatialEngine("multiref-v1")
    negative_controls(engine)
    out.mkdir()
    gros = compare_gros(base, out, engine, reverse)
    authors = compare_authors(base, out, engine, reverse)
    jianying = compare_jianying(base, out, engine)
    counts = {"gros": sum(gros["passed"].values()), "authors": sum(x["joint"] for x in authors.values())}
    clips = [x["new_clipped"] for states in gros["observations"].values() for x in states.values()]
    clips += [x["new_clipped"] for case in authors.values() for x in case["reports"].values()]
    clips += [x["new_clipped"] for x in jianying["reports"].values()]
    result = {"protocol": digest(PROTOCOL), "checkpoint": engine.checkpoint_sha, "gros": gros, "authors": authors,
              "jianying": jianying, "joint_passed": counts, "max_new_endpoint_fraction": max(clips),
              "eligible": (counts["gros"] >= 3 and counts["authors"] >= 3 and max(clips) <= .01 and
                           not gros["regressions"] and not any(x["regressions"] for x in authors.values()) and
                           jianying["shows"]["censored"]["passes"]),
              "output_sha256": {file.name: digest(file) for file in sorted(out.glob("*.png"))}}
    (out / "evidence.json").write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n",
                                      encoding="utf-8")
    elapsed = monotonic()-timer
    print(counts, "eligible", result["eligible"], f"{elapsed:.2f} seconds", flush=True)
    if elapsed > 120:
        raise TimeoutError("The fixed comparison exceeded its preregistered budget")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--reverse", action="store_true")
    run(**vars(cli.parse_args()))
