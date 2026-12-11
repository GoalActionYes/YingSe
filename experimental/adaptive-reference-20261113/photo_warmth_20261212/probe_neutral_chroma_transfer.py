"""Photo-only trial for a shared chroma anchor on automatic protected regions."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from neutral_anchor import _anchors
from person_segmenter import PersonSegmenter
from probe_local_tint_postprocess import LUMA, ROIS, STATES, differences, digest, protect, rgb, roi
from probe_shared_warm_bias import pass_gate


def neutral_color(image):
    """Use the existing neutral-highlight admission rules, without image tiles."""
    _, _, mask = _anchors(image.astype(np.float64) / 255)
    count = int(mask.sum())
    if count < max(64, .005 * mask.size):
        return None, None, count
    samples = image[mask].astype(np.float32)
    values = np.median(samples - (samples @ LUMA)[:, None], axis=0)
    luma = np.quantile(samples @ LUMA, (.25, .50, .75)).astype(np.float32)
    return values - values @ LUMA, luma, count


def anchored_chroma(source, ref, baseline, person, strength, *, supported_luma=False):
    if strength == 0 or np.array_equal(source, ref):
        return source.copy(), {"route": "identity"}
    tone_source, source_quantiles, source_count = neutral_color(source)
    tone_reference, ref_quantiles, reference_count = neutral_color(ref)
    info = {"target_anchor_pixels": source_count, "reference_anchor_pixels": reference_count}
    if tone_source is None or tone_reference is None:
        return baseline.copy(), dict(info, route="insufficient_neutral_support")

    _, weight = protect(source, baseline, person)
    original = source.astype(np.float32)
    graded = baseline.astype(np.float32)
    source_luma = original @ LUMA
    graded_luma = graded @ LUMA
    delta = (tone_reference - tone_source) * strength
    source_chroma = original - source_luma[..., None]
    graded_chroma = graded - graded_luma[..., None]
    requested = source_chroma + delta
    luma_change = np.zeros(source_luma.shape, dtype=np.float32)
    supported_shift = None
    if supported_luma:
        differences = ref_quantiles - source_quantiles
        shared = max(0., differences.min()) + min(0., differences.max())
        supported_shift = float(strength * shared)
        luma_change = source_luma + supported_shift - graded_luma
    step = weight[..., None] * (requested - graded_chroma + luma_change[..., None])
    ceiling = np.where(step > 0, (255 - graded) / np.maximum(step, 1e-8),
                       np.where(step < 0, graded / np.maximum(-step, 1e-8), 1))
    limit = ceiling.min(axis=-1, keepdims=True).clip(0, 1)
    result = graded + limit * step
    expected_luma_step = weight * luma_change * limit[..., 0]
    assert np.max(np.abs((result - graded) @ LUMA - expected_luma_step)) < .001
    output = np.rint(result).astype(np.uint8)
    assert np.array_equal(output[weight == 0], baseline[weight == 0])
    return output, dict(info, route="anchor", chroma_delta=delta.tolist(),
                        supported_luma_shift=supported_shift,
                        anchor_luma_quantiles={"target": source_quantiles.tolist(), "ref": ref_quantiles.tolist()},
                        maximum_luma_shift=float(np.abs((output.astype(np.float32)-graded) @ LUMA).max()))


def fixed_controls():
    source = np.full((40, 40, 3), 172, dtype=np.uint8)
    baseline = np.full_like(source, 160)
    off = np.full_like(source, 40)
    reference = source.copy()
    reference[..., 0] += 10
    person = np.zeros(source.shape[:2], dtype=np.float32)
    np.testing.assert_array_equal(anchored_chroma(source, reference, baseline, person, 0)[0], source)
    np.testing.assert_array_equal(anchored_chroma(source, source, baseline, person, .8)[0], source)
    np.testing.assert_array_equal(anchored_chroma(source, off, baseline, person, .8)[0], baseline)
    assert anchored_chroma(source, reference, baseline, person, .8)[1]["route"] == "anchor"


def run(previous, trace, out, *, supported_luma=False):
    started = monotonic()
    out.mkdir()
    fixed_controls()
    trace_data = json.loads((trace / "stage-trace.json").read_text(encoding="utf8"))
    for name, expected in trace_data["inputs"].items():
        if digest(previous/name) != expected:
            raise ValueError(f"Changed input: {name}")
    source = rgb(previous/"target.png")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    segmenter = PersonSegmenter("cuda" if torch.cuda.is_available() else "cpu")
    person, _ = segmenter.predict(source)
    frames = {}
    predictions = {}
    for state in STATES:
        old = trace/f"13-{state}.png"
        if digest(old) != trace_data["baseline_png"][state]:
            raise ValueError(f"Changed baseline PNG: {state}")
        reference = rgb(previous/f"reference-{state}.png")
        baseline = rgb(old)
        candidate, info = anchored_chroma(source, reference, baseline, person, .8, supported_luma=supported_luma)
        path = out/f"candidate-{state}.png"
        Image.fromarray(candidate).save(path)
        frames[state] = {"before": baseline, "after": candidate}
        predictions[state] = {"sha256": digest(path), "info": info}
    (out/"before-scoring.json").write_text(json.dumps(predictions,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

    expected = rgb(previous/"run-b/expected.png")
    scores = {}
    for name, box in ROIS.items():
        a, b = roi(source, box), roi(expected, box)
        row = {"expected_delta": differences(b, a)["warmth"]}
        for arm in ("before","after"):
            plain, warm = (roi(frames[state][arm], box) for state in STATES)
            row[arm] = {"base": differences(plain, a), "warm": differences(warm, b),
                        "warmth_delta": differences(warm, plain)["warmth"]}
        scores[name] = row
    result = {"scores": scores, "gate": pass_gate(scores)}
    (out/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    print(f"Elapsed: {monotonic()-started:.2f}s")


if __name__ == "__main__":
    torch.set_num_threads(4)
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("trace", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--supported-luma", action="store_true")
    args = parser.parse_args()
    run(args.previous, args.trace, args.out, supported_luma=args.supported_luma)
