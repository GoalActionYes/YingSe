"""Offline fidelity audit for the spatial path. No fixed CUBE or aesthetic claims."""
from contextlib import ExitStack
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from spatial_render import SpatialEngine
from temporal_grid import TemporalGrid
from spatial_jobs import grade_video_frame
import verify_exports as checks


class Timeline(TemporalGrid):
    def smooth(self, prepared, frame):
        result = super().smooth(prepared, frame)
        self.reason = result.diagnostics["temporal_reset_reason"]
        return result


def measure(source, image, result, engine, info):
    config = info["settings"]
    w,h = config["width"],config["height"]
    mov = result.suffix == ".mov"
    marks = set(config.get("video_cut_frames_native", []))
    source_filter = f"scale={w}:{h}" if mov else f"fps=30,scale={w}:{h}"
    # Offline FFmpeg scene scores identified native indices 66 and 110 on this film sample.
    candidates = {66,110} if mov else {82,83,137,138}
    errors = []
    grade_steps, resets, channel_bias = [], [], []
    temporal = Timeline(relative_cut=True)
    with ExitStack() as stack:
        read_source = stack.enter_context(checks.frames(source, source_filter, w, h))
        read_output = stack.enter_context(checks.frames(result, checks.PRORES if mov else checks.BT709_MP4,w,h))
        previous = None
        for i in range(config["frames"]):
            rgb = read_source(1)[0]
            frame = read_output(1)[0]
            if i in marks:
                temporal.reset()
            temporal.reason = None
            goal = grade_video_frame(engine, rgb, image, 1., None, temporal)
            if temporal.reason:
                resets.append([i, "manual" if i in marks else temporal.reason])
            err = frame.astype(np.int16)-goal
            errors.append(float(np.abs(err).mean()))
            channel_bias.append(err.mean(axis=(0,1)))
            grade = (goal.astype(np.int16)-rgb).mean(axis=(0,1))
            if previous is not None:
                grade_steps.append([i,float(abs(grade-previous).max())])
            previous = grade
    noncuts = [v for i,v in grade_steps if i not in candidates]
    return dict(frames=len(errors), native_rate=mov, resets=resets, supplied_marks=sorted(marks),
                mae=float(np.mean(errors)), max_frame_mae=max(errors), worst_frame=int(np.argmax(errors)),
                max_decoded_bias_step=float(np.max(abs(np.diff(channel_bias,axis=0)))),
                noncut_global_shift_step_p95=float(np.quantile(noncuts,.95)),
                noncut_global_shift_step_max=max(noncuts),
                cut_steps=[p for p in grade_steps if p[0] in candidates], frame_mae=errors,
                note="Re-rendered spatial model and EMA on same cadence, compared with decoded export. "
                     "Non-cut global RGB changes include object motion and composition. Not a perceptual flicker score.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("ffmpeg",type=Path)
    args = parser.parse_args()
    checks.BINARY = args.ffmpeg.resolve()
    out = args.root/"05-实验与核验"
    records = json.loads((out/"实际导出.json").read_text(encoding="utf-8"))
    folder = args.root/"02-演示输入"/"06-原比例切镜"
    video = next((folder/"原片").glob("*.mp4"))
    reference = np.array(Image.open(next((folder/"参考").glob("*.png"))).convert("RGB"))
    model = SpatialEngine("multiref-v1")
    summary = {}
    for key, report in records.items():
        if report["route"] != "spatial" or report["kind"] not in ("mp4","mov"):
            continue
        measured = measure(video,reference,args.root/key,model,report)
        summary[key] = measured
        print(key, {k:v for k,v in measured.items() if k not in ("frame_mae", "note")})
        (out/"空间视频复核.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    assert len(summary)>=2


if __name__ == "__main__":
    main()
