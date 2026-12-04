"""Check temporal carry on pre-registered hard cuts of the same indoor setup."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import threading
from time import monotonic

import numpy as np
from PIL import Image

from probe_spatial_video_history import decode, export, ffmpeg, region_diff
from probe_spatial_video_stage_timing import CHECKPOINT, REFERENCE, checked, digest
from spatial_render import finish_spatial
from spatial_workbench import make_spatial_workbench
from temporal_grid import TemporalGrid


SOURCE_SHA = "ba645173dd5031af8283de9437eb88f21feeac068966a82561d0ddf62ee77da2"
CUTS = (46, 264, 622, 730)
CONTINUOUS = {"scarf_motion": (80, 115), "defocus": (700, 727)}


def replay_temporal_class(reset_at):
    class ReplayTemporalGrid(TemporalGrid):
        def __init__(self):
            super().__init__(relative_cut=True)
            self.frame_index = 0

        def smooth(self, prepared, frame):
            at_boundary = self.frame_index == reset_at
            if at_boundary:
                self.reset()
            result = super().smooth(prepared, frame)
            if at_boundary:
                result.diagnostics["temporal_reset_reason"] = "diagnostic_reset"
            self.frame_index += 1
            return result

    return ReplayTemporalGrid


def run(base, source, out, reset_at=None):
    if reset_at is not None and not 1 <= reset_at < 900:
        raise ValueError("Diagnostic reset requires a noninitial frame in the clip")
    if digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Changed DOUKA Paris source")
    out.mkdir()
    clip = out / "douka-window-input.mp4"
    ffmpeg("-y", "-ss", "20", "-t", "30", "-i", source, "-an",
           "-vf", "fps=30,scale=640:360", "-pix_fmt", "rgb24",
           "-c:v", "libx264rgb", "-crf", "0", "-preset", "fast", clip)
    ref = checked(base, *REFERENCE)
    server = make_spatial_workbench(out / "workbench", enhanced=True)
    if server.store.engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Changed old 13 checkpoint")
    temporal_class = TemporalGrid
    if reset_at is not None:
        temporal_class = replay_temporal_class(reset_at)
        server.manager.temporal_state = temporal_class
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    url = f"http://127.0.0.1:{server.server_port}"
    indices = tuple(index for cut in CUTS for index in range(cut, cut + 5))
    try:
        start = monotonic()
        rendered, evidence = export(url, clip, ref, out / "existing", indices, temporal_class)
        analysis_and_complete_export_elapsed = monotonic() - start
        before = decode(clip, cfr=False)
        actual = decode(out / "existing/result.mp4", cfr=False)
        if len(before) != 900 or len(actual) != 900:
            raise ValueError("Input and delivered frame counts changed")
        with Image.open(BytesIO(ref)) as image:
            reference = np.array(image.convert("RGB"))
        rows, cut_records = {}, {}
        reset_positions = {frame: reason for frame, reason in evidence["resets"]}
        for index in indices:
            fresh = server.store.engine.prepare(before[index], reference).apply(before[index], 1)
            expected = finish_spatial(before[index], fresh, .8)
            rows[index] = {
                "history_effect_before_encoding": region_diff(rendered[index], expected),
                "delivered_vs_fresh": region_diff(actual[index], expected),
                "encoding_vs_workbench": region_diff(actual[index], rendered[index]),
                "reset": reset_positions.get(index),
            }
            if index in CUTS:
                cut_records[index] = rows[index]
                panel = np.concatenate((before[index], expected, rendered[index]), axis=1)
                Image.fromarray(panel).save(out / f"cut-{index}.png")
                print(index, json.dumps(rows[index]), flush=True)
        controls = {label: [i for i in reset_positions if first <= i <= last]
                    for label, (first, last) in CONTINUOUS.items()}
        result = dict(source_sha256=SOURCE_SHA, reference_sha256=digest(ref), model_sha256=CHECKPOINT,
                      input_sha256=digest(clip.read_bytes()), analysis_and_complete_export_with_fixture_io_seconds=analysis_and_complete_export_elapsed,
                      registered_cuts=CUTS, first_frame_scores=cut_records,
                      continuous_intervals=CONTINUOUS, continuous_resets=controls, rows=rows,
                      last_frame=899, export_record=evidence)
        if reset_at is not None:
            result["diagnostic_reset_at"] = reset_at
        (out / "report.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="Project outputs directory")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--diagnostic-reset-at", type=int, help="Replay a known cut for offline diagnosis")
    args = parser.parse_args()
    run(args.base.resolve(), args.source.resolve(), args.output.resolve(), args.diagnostic_reset_at)
