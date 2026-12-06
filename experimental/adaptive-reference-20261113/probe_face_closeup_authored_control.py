from argparse import ArgumentParser
from pathlib import Path
from subprocess import check_output
import json
import sys

import cv2
import numpy as np

parser = ArgumentParser(description="Verify a face-only restriction against a known whole-frame grade.")
parser.add_argument("crops", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--reverse", action="store_true")
args = parser.parse_args()

root = Path.cwd()
driver = root / "experimental/adaptive-reference-20261113"
sys.path.insert(0, str(driver))
import probe_face_closeup_context as probe

base = Path("outputs/adaptive-reference-20261113")
candidate = Path("C:/Users/HP/.codex/worktrees/course-irregular-alpha") / root.name
assert check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip() == probe.CANDIDATE
sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
sys.path.insert(1, str(candidate))
from spatial_workbench import make_spatial_workbench

model = base / "yunet-cheek-landmarks-v1/face_detection_yunet_2023mar.onnx"
assert probe.digest(model) == probe.MODEL_SHA
cv2.setNumThreads(1)
detector = cv2.FaceDetectorYN.create(str(model), "", (320, 320), .75, .3, 5000)
repid = base / "repid-replay-c"
full = repid / "inputs/0804-original.png"
crops = args.crops
refs = {
    "full-off": full,
    "full-on": repid / "inputs/0804-plus25.png",
    "crop-off": crops / "1831-crop-ref-off.png",
    "crop-on": crops / "1831-crop-ref-on.png",
}
target = probe.read(full)
box = probe.face(detector, target)
assert box is not None
weights = probe.face_weight(box, target.shape)
out = args.output
out.mkdir()
server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
images, facts = {}, {}
with probe.serving(server):
    original = probe.request(server, "/api/media", full.read_bytes(), "target.png")["id"]
    for name in (reversed(refs) if args.reverse else refs):
        images[name], facts[name] = probe.render(server, detector, out, target, original, refs[name], name, weights)

assert not facts["full-off"]["applied"] and not facts["full-on"]["applied"]
assert facts["crop-off"]["applied"] and facts["crop-on"]["applied"]
desired_path = repid / "0804/desired.png"
desired = probe.read(desired_path)
outside = weights == 0
assert np.array_equal(images["crop-on"][1][outside], target[outside])
delta = desired.astype(float) - target
floor = float(abs(delta[outside]).sum() / target.size)
results = {"candidate": probe.CANDIDATE, "model_sha256": probe.MODEL_SHA, "references": facts,
           "target_sha256": probe.digest(full), "desired_sha256": probe.digest(desired_path),
           "protocol_sha256": probe.digest(driver / "face-closeup-authored-control-protocol.md"),
           "background_fraction": float(outside.mean()), "gated_frame_error_lower_bound": floor,
           "full": probe.author_score(target, desired, outside, images["full-off"], images["full-on"]),
           "crop": probe.author_score(target, desired, outside, images["crop-off"], images["crop-on"])}
probe.save_panel(out, "held-outside.png", [("Full reference", (desired, *images["full-on"])),
                                          ("Face crop reference", (desired, *images["crop-on"]))],
                 labels=("Author result", "YingSe", "Face-limited"))
results["output_sha256"] = {p.name: probe.digest(p) for p in sorted(out.glob("*.png"))}
(out / "evidence.json").write_text(json.dumps(results, sort_keys=True, indent=2)+"\n", encoding="utf-8")
print(json.dumps(results, ensure_ascii=False))
