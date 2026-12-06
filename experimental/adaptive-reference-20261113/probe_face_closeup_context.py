"""Test whether a reference close-up can reliably delimit target color transfer."""

from argparse import ArgumentParser
import json
from pathlib import Path
from subprocess import check_output
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

from probe_cic33_mixed_light_portrait import CANDIDATE, RESULT_AREAS, export
from probe_jianying_course_paired import digest, request, serving


PROTOCOL = Path(__file__).with_name("face-closeup-context-protocol.md")
MODEL_SHA = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


def face(detector, image):
    height, width = image.shape[:2]
    scale = min(1, 512 / max(height, width))
    small = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    detector.setInputSize(small.shape[1::-1])
    _, boxes = detector.detect(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
    if boxes is None or len(boxes) != 1 or boxes[0, -1] < .85:
        return None
    return boxes[0, :4].astype(float) / scale


def read(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"))


def closeup_bounds(box, shape):
    x, y, width, height = box
    return (max(0, round(x - .07 * width)), max(0, round(y - .07 * height)),
            min(shape[1], round(x + 1.07 * width)), min(shape[0], round(y + 1.07 * height)))


def coverage(box, shape):
    if box is None:
        return 0.
    x, y, w, h = box
    height, width = shape[:2]
    clipped_width = max(0, min(width, x + w) - max(0, x))
    clipped_height = max(0, min(height, y + h) - max(0, y))
    return float(clipped_width * clipped_height / (height * width))


def face_weight(box, shape):
    x, y, width, height = box
    rows, cols = np.ogrid[:shape[0], :shape[1]]
    radius = np.hypot((cols - x - .5 * width) / (.55 * width),
                      (rows - y - .5 * height) / (.55 * height))
    falloff = np.clip((radius - 1.) / .7, 0., 1.)
    return 1. - falloff**2 * (3. - 2. * falloff)


def mae(delta):
    return float(np.abs(delta).mean())


def relative_change(before, after, box):
    x0, y0, x1, y1 = box
    return mae(after[y0:y1, x0:x1].astype(float) - before[y0:y1, x0:x1])


def render(server, detector, out, target, target_id, ref_path, name, weights):
    reference = read(ref_path)
    portion = coverage(face(detector, reference), reference.shape)
    ref_id = request(server, "/api/media", ref_path.read_bytes(), "reference.png")["id"]
    baseline = export(server, target_id, ref_id, out / f"{name}-baseline.png")
    applied = weights is not None and portion >= .40
    gated = np.rint(target + weights[:, :, None] * (baseline.astype(float) - target)).astype(np.uint8) if applied else baseline
    Image.fromarray(gated).save(out / f"{name}-gated.png")
    return (baseline, gated), {"reference_sha256": digest(ref_path), "coverage": portion, "applied": applied}


def checked_cic(images):
    base_off, gated_off = images["mixed"]
    base_on, gated_on = images["edited"]
    report = {}
    for name, box in RESULT_AREAS.items():
        original = relative_change(base_off, base_on, box)
        changed = relative_change(gated_off, gated_on, box)
        report[name] = {"baseline": original, "gated": changed,
                        "ratio": changed / original if original > 0 else None}
    return report


def author_score(target, desired, protected, off, on):
    truth = desired.astype(float)
    direction = (truth - target)[protected].ravel()
    scores = []
    for before, after in zip(off, on, strict=True):
        delta = (after.astype(float) - before)[protected].ravel()
        scores.append({"frame_mae": mae(after.astype(float) - truth),
                       "background_projection": float(np.dot(delta, direction) / np.dot(direction, direction))})
    return scores


def save_panel(out, name, rows, labels=("Target", "YingSe", "Face-limited")):
    width, height = 340, 248
    canvas = Image.new("RGB", (3 * width, len(rows) * height), "#17191e")
    draw = ImageDraw.Draw(canvas)
    for row, (label, images) in enumerate(rows):
        for col, (role, pixels) in enumerate(zip(labels, images, strict=True)):
            x, y = col * width, row * height
            draw.text((x+8, y+7), f"{label} | {role}", fill="white", font_size=15)
            preview = Image.fromarray(pixels)
            preview.thumbnail((width-16, height-36))
            canvas.paste(preview, (x + (width-preview.width)//2, y+30))
    canvas.save(out / name)


def run(base, candidate, out, reverse):
    sha = check_output(["git", "-C", str(candidate), "rev-parse", "HEAD"], text=True).strip()
    model = base / "yunet-cheek-landmarks-v1/face_detection_yunet_2023mar.onnx"
    if sha != CANDIDATE or digest(model) != MODEL_SHA:
        raise ValueError("Unexpected candidate or landmark model")
    sys.path.insert(0, str(candidate / "experimental/adaptive-reference-20261113"))
    sys.path.insert(1, str(candidate))
    from spatial_workbench import make_spatial_workbench

    cv2.setNumThreads(1)
    detector = cv2.FaceDetectorYN.create(str(model), "", (320, 320), .75, .3, 5000)
    out.mkdir(parents=True, exist_ok=False)
    server = make_spatial_workbench(out / "app-data", enhanced=True, monochrome_reference=True)
    cic = base / "cic33-mixed-skin-shared-crop-20261207-a"
    jianying = base / "jianying-native-cross-scene-20261207"
    repid = base / "repid-replay-c"
    receipt = {"candidate": sha, "protocol_sha256": digest(PROTOCOL), "model_sha256": MODEL_SHA,
               "checkpoint_sha256": server.store.engine.checkpoint_sha}
    rows = {}
    with serving(server):
        for key in (("1831", "0804", "gros") if reverse else ("gros", "0804", "1831")):
            if key == "gros":
                target_path = jianying / "target-original.png"
                refs = {"mixed": cic / "mixed.png", "edited": cic / "edited.png",
                        "full-cyan": jianying / "reference-light-only.png",
                        "full-warm": jianying / "reference-light-and-warm-look.png"}
            else:
                other = "1831" if key == "0804" else "0804"
                target_path = repid / "inputs" / f"{key}-original.png"
                refs = {"full-off": repid / "inputs" / f"{other}-original.png",
                        "full-on": repid / "inputs" / f"{other}-plus25.png"}
                original = read(refs["full-off"])
                reference_face = face(detector, original)
                bounds = closeup_bounds(reference_face, original.shape) if reference_face is not None else None
                if bounds is not None:
                    for role in ("off", "on"):
                        cropped = out / f"{key}-crop-ref-{role}.png"
                        with Image.open(refs[f"full-{role}"]) as source:
                            source.crop(bounds).save(cropped)
                        refs[f"crop-{role}"] = cropped

            target = read(target_path)
            target_face = face(detector, target)
            weights = face_weight(target_face, target.shape) if target_face is not None else None
            target_id = request(server, "/api/media", target_path.read_bytes(), "target.png")["id"]
            photos, facts = {}, {}
            for name in (reversed(refs) if reverse else refs):
                photos[name], facts[name] = render(server, detector, out, target, target_id, refs[name],
                                                   f"{key}-{name}", weights)
            receipt[key] = {"target_sha256": digest(target_path), "references": facts,
                            "target_face_found": target_face is not None}
            if key == "gros":
                receipt[key]["zones"] = checked_cic(photos)
                rows[key] = [(role, (target, *photos[role])) for role in ("mixed", "edited", "full-warm")]
            else:
                desired_path = repid / key / "desired.png"
                desired = read(desired_path)
                receipt[key]["desired_sha256"] = digest(desired_path)
                receipt[key]["crop_bounds"] = bounds
                if weights is not None:
                    receipt[key]["author"] = {
                        arm: author_score(target, desired, weights == 0, photos[f"{arm}-off"], photos[f"{arm}-on"])
                        for arm in ("full", "crop") if f"{arm}-off" in photos}
                rows[key] = [(f"{key} {arm}", (target, *photos[arm])) for arm in ("full-on", "crop-on") if arm in photos]
    for key, panel in rows.items():
        save_panel(out, f"{key}-comparison.png", panel)
    receipt["output_sha256"] = {p.name: digest(p) for p in sorted(out.glob("*.png"))}
    (out / "evidence.json").write_text(json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                                      encoding="utf-8")
    for key in ("gros", "0804", "1831"):
        print(key, json.dumps(receipt[key], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "candidate", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
