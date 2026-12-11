"""Trace the established native-size photo route without changing render code."""
import json
from pathlib import Path
import sys
from time import monotonic

import numpy as np
import torch

from probe_gros_local_editor_channel import actual_png, request, serving
from probe_local_tint_postprocess import LUMA, ROIS, STATES, digest, differences, protect, rgb, roi
from probe_warmth_development_workbench import research13
from reference_color_app.adjustments import is_neutral, normalize
from spatial_render import finish_spatial



def check_strength(frames, source, expected, out):
    """Check each exposed integer slider value with exact export math on the fixed areas."""
    old = {}
    for name, box in ROIS.items():
        old[name] = {
            state: differences(roi(frames[state]["13_export"], box),
                               roi(source if state == "base" else expected, box))["mae"]
            for state in STATES
        }
    by_setting = {}
    for level in range(101):
        by_region = {}
        for name, (x0, y0, x1, y1) in ROIS.items():
            idx = np.s_[y0:y1, x0:x1]
            plain = source[idx]
            target = expected[idx]
            grade = {state: finish_spatial(plain, frames[state]["byte_100"][idx], level / 100)
                     for state in STATES}
            warm = differences(grade["warm"].astype(np.float32), grade["base"].astype(np.float32))["warmth"]
            compared = {state: differences(grade[state].astype(np.float32),
                                          (plain if state == "base" else target).astype(np.float32))["mae"]
                        for state in STATES}
            by_region[name] = {"response": warm, "expected": differences(target.astype(np.float32), plain.astype(np.float32))["warmth"],
                               "mae_delta": {state: compared[state] - old[name][state] for state in STATES}}
        by_setting[level] = by_region
    response_only = []
    no_regression = []
    passing = []
    for level, measured in by_setting.items():
        warm_enough = all(row["response"] >= .75 * row["expected"] for row in measured.values())
        retained = all(max(row["mae_delta"].values()) <= .3 for row in measured.values())
        meaningful = any(row["mae_delta"]["warm"] < -.5 for row in measured.values())
        if warm_enough:
            response_only.append(level)
        if retained:
            no_regression.append(level)
        if warm_enough and retained and meaningful:
            passing.append(level)
    result = {"tested": len(by_setting), "response_enough": response_only,
              "no_regression": no_regression, "passes": passing,
              "at_80": by_setting[80],
              "first_passing_response_only": by_setting[response_only[0]] if response_only else None}
    if response_only:
        from PIL import Image
        for state in STATES:
            im = finish_spatial(source, frames[state]["byte_100"], response_only[0] / 100)
            Image.fromarray(im).save(out / f"strength-{response_only[0]}-{state}.png")
    return result


def trace(root, out):
    started = monotonic()
    out.mkdir()
    registered = json.loads((root / "inputs.json").read_text(encoding="utf-8"))["prepared"]
    for name, expected in registered.items():
        if digest(root / name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    prior = json.loads((root / "run-b/renders-before-scoring.json").read_text(encoding="utf-8"))
    source = rgb(root / "target.png")
    from person_segmenter import PersonSegmenter
    frames, hashes, model, clip_stats = {}, {}, {}, {}
    assert is_neutral(normalize())
    with serving(research13(out / "session")) as server:
        def upload(path):
            return request(server, "/api/media", path.read_bytes(), "image.png")["id"]

        target_id = upload(root / "target.png")
        identity, identity_hash = actual_png(server, target_id, target_id, out / "identity.png")
        assert np.array_equal(identity, source) and identity_hash == prior["13"]["identities"][registered["target.png"]]
        target, _ = server.store.decode(server.store.get_media(target_id))
        assert np.array_equal(target, source)
        person, _ = PersonSegmenter("cuda" if torch.cuda.is_available() else "cpu").predict(source)
        for state in STATES:
            ref_id = upload(root / f"reference-{state}.png")
            final, checksum = actual_png(server, target_id, ref_id, out / f"13-{state}.png")
            frozen = prior["13"]["outputs"]["portrait"][state]
            assert checksum == frozen["output"]
            records = (json.loads(path.read_bytes()) for path in (out / "session/mappings").glob("*.json"))
            record = next(row for row in records if row["reference_id"] == ref_id)
            assert not record["diagnostics"]["certified_aligned"]["accepted"]
            assert record["diagnostics"]["model_identity"] == frozen["analysis"]["model"]
            assert record["identity"]["codefingerprint"] == frozen["analysis"]["code"]
            render = server.store.get_prepared(record["id"])
            model[state] = {"checkpoint": server.store.engine.checkpoint_sha,
                            "model": record["diagnostics"]["model_identity"],
                            "grid": record["diagnostics"]["grid_sha256"]}
            raw = render.float_output(source, chunk_rows=256)
            byte = render.byte_output(source)
            base = source.astype(np.float32)
            raw255 = raw * 255
            clipped = np.clip(raw255, 0, 255)
            assert np.abs(np.rint(clipped) - byte).max() <= 1
            mixed = ((base / 255) * .2 + (byte.astype(np.float32) / 255) * .8) * 255
            float_mixed = .2 * base + .8 * raw255
            finish = finish_spatial(source, byte, .8, None)
            assert np.array_equal(finish, np.rint(mixed).astype(np.uint8))
            assert np.array_equal(finish, final)
            protected, _ = protect(source, final, person)
            assert np.array_equal(protected, rgb(root / f"run-b/candidate-{state}.png"))
            frames[state] = {"raw_100": raw255, "raw_80": float_mixed,
                             "clip_80": .2 * base + .8 * clipped, "byte_100": byte,
                             "byte_80_unrounded": mixed, "13_export": final,
                             "later_protect": protected}
            hashes[state] = checksum
            clip_stats[state] = {name: int(np.any((roi(raw255, box)<0)|(roi(raw255, box)>255),axis=2).sum())
                                 for name, box in ROIS.items()}
    results = {}
    expected = rgb(root / "run-b/expected.png")
    for name, box in ROIS.items():
        shifts = {}
        for stage in frames["base"]:
            base_roi, warm_roi = (roi(frames[state][stage], box) for state in STATES)
            delta = warm_roi - base_roi
            shifts[stage] = {"warmth": differences(warm_roi, base_roi)["warmth"],
                             "rgb_delta": delta.mean(axis=(0,1)).tolist(),
                             "brightness": float((delta @ LUMA).mean())}
        results[name] = {"expected": differences(roi(expected,box),roi(source,box))["warmth"],
                         "stages": shifts}
    result = {"inputs": registered, "model": model, "baseline_png": hashes,
              "identity": identity_hash, "clipped_pixels": clip_stats,
              "regions": results, "strength_check": check_strength(frames, source, expected, out)}
    (out/"stage-trace.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n",encoding="utf8")
    print(json.dumps(result["strength_check"], ensure_ascii=False, indent=2))
    print(f"Elapsed seconds: {monotonic()-started:.2f}")


if __name__ == "__main__":
    torch.set_num_threads(4)
    trace(Path(sys.argv[1]), Path(sys.argv[2]))
