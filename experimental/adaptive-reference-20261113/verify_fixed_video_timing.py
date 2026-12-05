"""Time and decode the fixed-mapping nonzero-frame video export regression."""
from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
import json
import subprocess
from threading import Event
from time import perf_counter
from unittest.mock import patch
import sys
import numpy as np
from PIL import Image
from reference_color_app import media
from test_spatial_store import FakeEngine
from spatial_store import SpatialStore
import aligned_spatial
import spatial_jobs
import spatial_render

output = Path(sys.argv[1])
output.mkdir()
source = Path("outputs/skin-protection-validation-20261019/video-agent/official-person-motion-3s.mp4")
assert sha256(source.read_bytes()).hexdigest() == "3687fd072b64bce70f3855c750efb0b219aaa9be5f59745a4927ad3f9a0847d9"
engine = FakeEngine()
engine.profile = "multiref-v1"
store = SpatialStore(output / "store", engine)
started = perf_counter()
video = store.add_media(source)
import_time = perf_counter() - started
started = perf_counter()
frame, _ = store.decode(video, 1.)
ref = np.clip(frame.astype(int) + [12, 0, -12], 0, 255).astype(np.uint8)
path = output / "reference.png"
Image.fromarray(ref).save(path)
guide = store.add_media(path)
record = store.analyze(video["id"], guide["id"], 1.)
setup_time = perf_counter() - started
assert record["diagnostics"]["certified_aligned"]["accepted"]
manager = spatial_jobs.SpatialJobs(store, temporal=True)
durations = defaultdict(list)
finished = Event()

def timer(label, function):
    def wrapped(*args, **kwargs):
        started = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            durations[label].append(perf_counter() - started)
    return wrapped

def spawn(args, **kwargs):
    decode = kwargs.get("stdout") == subprocess.PIPE
    role = "decoder" if decode else "encoder"
    proc = timer(role + "_spawn", subprocess.Popen)(args, **kwargs)
    dest = proc.stdout if decode else proc.stdin
    attr = "read" if decode else "write"
    setattr(dest, attr, timer(role + "_" + attr, getattr(dest, attr)))
    if not decode:
        dest.close = timer("encoder_close", dest.close)
    proc.wait = timer(role + "_wait", proc.wait)
    return proc

class ProcessLog:
    def __getattr__(self, name):
        return spawn if name == "Popen" else getattr(subprocess, name)

worker = timer("worker", manager._run)
def run_worker(*args, **kwargs):
    try:
        return worker(*args, **kwargs)
    finally:
        finished.set()

with ExitStack() as stack:
    stack.enter_context(patch.object(manager, "_run", run_worker))
    stack.enter_context(patch.object(spatial_jobs, "subprocess", ProcessLog()))
    for host, attr, label in (
        (store, "decode", "initial_decode"),
        (media, "probe_media", "media_probe"),
        (spatial_jobs, "grade_video_frame", "grade"),
        (aligned_spatial.PreparedAligned, "apply", "aligned_image"),
        (aligned_spatial, "apply_mapping", "lut"),
        (spatial_render, "transform", "adjustments_inclusive"),
    ):
        stack.enter_context(patch.object(host, attr, timer(label, getattr(host, attr))))
    started = perf_counter()
    job = manager.start_export(record["id"], video["id"], .5, "mp4", {"basic": {"brightness": 10}})
    if not finished.wait(120):
        manager.cancel_job(job)
        if not finished.wait(15):
            raise TimeoutError("Export worker still running")
        raise TimeoutError("Export worker exceeded diagnostic budget")
    elapsed = perf_counter() - started
    state = manager.get_job(job)
    assert state["status"] == "done", state
    assert state["settings"]["frames"] == 90 and state["settings"]["temporal"] is None
    result = manager.result_file(job)
hashes = subprocess.run(
    [str(media.ffmpeg_path()), "-v", "error", "-i", str(result), "-map", "0:v:0", "-map", "0:a:0?",
     "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "framemd5", "pipe:1"],
    check=True, capture_output=True, timeout=60,
).stdout
assert sum(line.startswith(b"0,") for line in hashes.splitlines()) == 90
report = {"import_seconds": import_time, "prepare_and_analyze_seconds": setup_time,
          "submit_to_cleanup_seconds": elapsed, "settings": state["settings"],
          "decoded_sha256": sha256(hashes).hexdigest(),
          "timing": {label: {"calls": len(values), "seconds": sum(values)}
                     for label, values in durations.items()}}
(output / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
print(json.dumps(report["timing"]), round(elapsed, 2), report["decoded_sha256"], flush=True)
