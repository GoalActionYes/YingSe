"""Compare resizing independently and sharing one native JPEG rendering path."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np

from probe_author_contrast_resolution import CASES, PHASES
from probe_contrast_band_profile import RAW, RENDER_HASHES, REPLAY, replay_sources, sources
from probe_darktable_info_balance import output_metrics, passed_image
from probe_equalizer_hue_replay import regions_for
from probe_target_mirror_chroma import checked_json, checked_rgb, json_to, panel, save
from probe_warmth_development_workbench import STRENGTH
from spatial_render import finish_spatial


def run(base, out, reverse):
    start = monotonic()
    out.mkdir()
    prior = replay_sources(base)
    records = {}
    for name in sorted(CASES, reverse=reverse):
        folder = base / REPLAY[0] / name / "default"
        off, on = (checked_rgb(folder / "matched" / phase / "native.png", identity)
                   for phase, identity in zip(PHASES, RENDER_HASHES[name], strict=True))
        fixed = {"off": off, "on": finish_spatial(off, on, STRENGTH)}
        versions = {"independent-resize": prior[name][2], "native-anchor": fixed}
        records[name] = {arm: {phase: save(out / f"{name}-{arm}-{phase}.png", frame)
                               for phase, frame in frames.items()} for arm, frames in versions.items()}
    json_to(out / "predictions.json", {"outputs": records, "jpeg_replays": REPLAY, "input_is_jpeg": True})

    source = sources(base)
    archived = checked_json(base / REPLAY[0] / "results.json", REPLAY[1])["cases"]
    diagnostics, boards = {}, {}
    for name, receipt in sorted(records.items()):
        original = source[name]["off"]
        reference = finish_spatial(original, source[name]["on"], STRENGTH)
        regions = regions_for(name, original, reference)
        frames = {arm: {phase: checked_rgb(out / f"{name}-{arm}-{phase}.png", identity)
                        for phase, identity in phases.items()} for arm, phases in receipt.items()}
        readings = {arm: output_metrics(original, reference, result, regions) for arm, result in frames.items()}
        diagnostics[name] = {arm: {"full": bool(row["joint"] and row["results"]["off"]["whole"]["mae"] <= .5),
                                   "scores": row} for arm, row in readings.items()}
        first, second = (readings[arm]["results"] for arm in ("independent-resize", "native-anchor"))
        diagnostics[name]["new_region_failures"] = [(phase, region) for phase in first for region in first[phase]
                                                     if passed_image({region: first[phase][region]})
                                                     and not passed_image({region: second[phase][region]})]
        path = base / REPLAY[0] / name / "default/matched-off.png"
        legacy = checked_rgb(path, archived[name]["default"]["arms"]["matched"]["hashes"]["off"])
        np.testing.assert_array_equal(legacy, finish_spatial(original, frames["native-anchor"]["off"], STRENGTH))
        diagnostics[name]["legacy_raw_anchor_off_mae"] = float(np.abs(legacy.astype(np.int16) - original).mean())
        boards[name] = {"known target": reference, **{arm: row["on"] for arm, row in frames.items()}}
    json_to(out / "evidence.json", {"cases": diagnostics, "raw_for_measurement_only": RAW,
                                   "board_sha256": panel(out / "compare.png", boards)})
    print(f"Completed the anchor comparison in {monotonic() - start:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base, args.output, args.reverse)
