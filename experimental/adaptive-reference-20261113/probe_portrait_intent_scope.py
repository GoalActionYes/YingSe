"""Compare known color and tone intents on frozen native two-image exports."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_cross_source_output_direction import inputs, subchecks
from probe_global_warm_light_look_overlap import LIGHTS
from probe_openstill_look_intake import apply_table, read_tables
from probe_partial_palette_transport import grade
from probe_portrait_manual_reach import ORIGINAL_EXPORTS, ORIGINAL_RESULTS
from probe_sparks_shared_chroma import LUMA, chroma
from probe_target_hue_retention import ChromaProbe
from probe_target_mirror_chroma import STRENGTH, checked_json, digest, json_to, panel, save
from probe_warmth_development_workbench import read_export


LOOKS = ("golden-hour", "lift-shadows")
ROLES = tuple(f"{lamp}-{style}" for lamp in LIGHTS for style in ("off", *LOOKS))
MANUAL_RECEIPT = "48f02e30ace7ad90e0c33f99bd46017ab0fe4ad5fe7a6cb65ccdb606015c4d2a"
BUDGET = 180


def selected_pair(images, style):
    return {f"{lamp}-{state}": images[f"{lamp}-{style if state == 'on' else state}"]
            for lamp in LIGHTS for state in ("off", "on")}


def score_tone(original, expected, frames, areas):
    rows = {}
    for zone, mask in areas.items():
        rgb = original[mask]
        light = rgb @ LUMA
        color = chroma(rgb, light)
        expected_light = expected[mask] @ LUMA
        desired = expected_light - light
        signal = float(np.abs(desired).mean())
        lights = {}
        for lamp in LIGHTS:
            before, after = (frames[f"{lamp}-{state}"][mask] for state in ("off", "on"))
            before_light, after_light = before @ LUMA, after @ LUMA
            response = after_light - before_light
            projection = float((response @ desired) / (desired @ desired)) if signal > 1 else None
            lights[lamp] = dict(
                before_luma_mae=float(np.abs(before_light - light).mean()),
                after_luma_mae=float(np.abs(after_light - expected_light).mean()),
                response_luma_mae=float(np.abs(response - desired).mean()),
                before_chroma_mae=float(np.abs(chroma(before, before_light) - color).mean()),
                after_chroma_mae=float(np.abs(chroma(after, after_light) - color).mean()),
                luma_projection=projection,
            )
        rows[zone] = dict(signal=signal, lights=lights)
    return rows


def score_warmth(original, expected, frames, areas):
    rows = {}
    for zone, mask in areas.items():
        unedited, edited = original[mask], expected[mask]
        desired = chroma(edited, edited @ LUMA) - chroma(unedited, unedited @ LUMA)
        signal = float(np.abs(desired).mean())
        lights = {}
        for lamp in LIGHTS:
            before, after = (frames[f"{lamp}-{state}"][mask] for state in ("off", "on"))
            response = chroma(after, after @ LUMA) - chroma(before, before @ LUMA)
            projection = float((response * desired).sum() / (desired * desired).sum()) if signal > 1 else None
            lights[lamp] = dict(response_chroma_mae=float(np.abs(response - desired).mean()),
                                chroma_projection=projection)
        rows[zone] = dict(signal=signal, lights=lights)
    return rows


def tone_passes(joint, components):
    projections = [read["luma_projection"] for row in components.values()
                   for read in row["lights"].values() if row["signal"] > 1]
    return bool(joint["passed"] and projections and all(.75 <= value <= 1.25 for value in projections))


def gains(rows):
    full, tone = (rows[mode] for mode in ("full", "tone"))
    before, after = (subchecks(row["tone"]) for row in (full, tone))
    projections = [lights["luma_projection"] for row in full["components"].values() if row["signal"] > 1
                   for lights in row["lights"].values()]
    luma_retained = bool(projections and all(.75 <= value <= 1.25 for value in projections))
    cast_reduced = {zone: all(full["components"][zone]["lights"][lamp]["before_chroma_mae"] >
                             readings["before_chroma_mae"] for lamp, readings in region["lights"].items())
                    for zone, region in tone["components"].items()}
    lost = [key for key in before if before[key] and not after[key]]
    return dict(luma_retained=luma_retained, cast_reduced=cast_reduced, lost_checks=lost,
                gained_checks=[key for key in after if after[key] and not before[key]])


def render_tone(photos, out, probe):
    delivered = {}
    for name, data in photos.items():
        target, reference, archived = (data[key] for key in ("target", "reference", "output"))
        folder = out / name
        folder.mkdir()
        same, _ = probe.measure(target, target, data["same"])
        np.testing.assert_array_equal(same, target)
        exports = {}
        for role in ROLES:
            variant, stats = probe.measure(target, reference[role], archived[role])
            if stats["max_luma_error"] > .5:
                raise ValueError(f"Tone-only output changed 13 luma in {name}/{role}")
            exports[role] = dict(stats, sha=save(folder / f"{role}.png", variant))
        delivered[name] = dict(outputs=exports, identity=save(folder / "same.png", same))
    return delivered


def score_family(name, archive, data, areas, tables, delivered, out, probe):
    target, references, full = (data[key] for key in ("target", "reference", "output"))
    folder = out / name
    tone = {role: read_export(folder / f"{role}.png", row["sha"], target.shape)
            for role, row in delivered["outputs"].items()}
    half = {role: np.rint((target.astype(np.float32) + full[role]) / 2).astype(np.uint8) for role in ROLES}
    arms = {"full": full, "tone": tone, "half": half}
    if name == "gros":
        receipt = checked_json(archive / "results.json", MANUAL_RECEIPT)
        arms["manual"] = {role: read_export(archive / role / "basic_orange.png",
                                           receipt["cases"][role]["basic_orange"]["png"], target.shape)
                          for role in ROLES}
    results = {}
    for look in LOOKS:
        authored = apply_table(target, tables[look])
        expected, _ = probe.measure(target, authored, authored)
        pairs = {mode: selected_pair(images, look) for mode, images in arms.items()}
        rows = {}
        for mode, frames in pairs.items():
            joint = grade(target, expected, frames, areas)
            components = score_tone(target, authored, frames, areas)
            rows[mode] = dict(tone=joint, components=components,
                              tone_passed=tone_passes(joint, components))
            if look == LOOKS[0]:
                rows[mode]["warmth"] = grade(target, authored, frames, areas)
                rows[mode]["warm_components"] = score_warmth(target, authored, frames, areas)
        results[look] = dict(arms=rows, gains=gains(rows),
                             expected_tone=save(folder / f"expected-tone-{look}.png", expected),
                             board=panel(folder / f"compare-{look}.png", {
                                 "target": {"original": target, "full expected": authored, "tone expected": expected},
                                 "reference": selected_pair(references, look), **pairs,
                             }))
    return results


def run(base, pack, out):
    start = monotonic()
    if STRENGTH != .8:
        raise ValueError("Use previously recorded normal 80 percent outputs")
    archive = base / "partial-palette-transport-a"
    history = checked_json(archive / "exports.json", ORIGINAL_EXPORTS)
    previous = checked_json(archive / "results.json", ORIGINAL_RESULTS)
    fixtures, photos, identities = inputs(base, history)
    out.mkdir()
    probe = ChromaProbe(retain_saturation=False)
    delivered = render_tone(photos, out, probe)
    json_to(out / "renders.json", dict(inputs=identities, exported=delivered))
    tables, records, _ = read_tables(pack)
    if any(records[look] != previous["looks"][look] for look in LOOKS):
        raise ValueError("Known stylistic edits changed")
    scoring = {family: score_family(family, base / "portrait-manual-reach-a", data,
                                   fixtures[family][3], tables, delivered[family], out, probe)
               for family, data in photos.items()}
    if monotonic() - start > BUDGET:
        raise TimeoutError("Intent scope comparison exceeded its per-run budget")
    script = Path(__file__)
    json_to(out / "results.json", dict(scoring=scoring, script=digest(script),
                                      protocol=digest(script.with_name("portrait-intent-scope-protocol.md")),
                                      renders=digest(out / "renders.json"),
                                      receipts=[ORIGINAL_EXPORTS, ORIGINAL_RESULTS, MANUAL_RECEIPT]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("base", "pack", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    start = monotonic()
    run(args.base.absolute(), args.pack.absolute(), args.out.absolute())
    print(f"Elapsed: {monotonic() - start:.2f} seconds")
