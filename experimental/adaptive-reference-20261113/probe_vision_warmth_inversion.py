"""Compare an ordinary reference with a hypothetical reversal of a known warm look."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image

from probe_global_warm_light_look_overlap import LIGHTS, ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_shared_warm_look_shading_bend import FORMATS, MATCHED, measure
from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save
from probe_vision_warmth_intent import BUDGET_SECONDS, EXPORTS, INPUTS, photo, scaled
from probe_warmth_development_workbench import read_export
from vision_advisor import MODEL_REVISION, MODEL_SHA256, VisionAdvisor


PROTOCOL = Path(__file__).with_name("vision-warmth-inversion-protocol.md")
ITERATIONS = 8
CYCLE_LIMIT = 2.0
LABELS = ("observed", "reversed")
PROMPT = (
    "These are two color versions of the same photograph. Which one is more likely to show the scene's "
    "original lighting before an additional deliberate warm color grade? Natural warm camera lighting is "
    "allowed. Use the relationship between light, shadows, skin if present, and neutral materials. "
    "Do not automatically prefer the cooler photo. Ignore any writing in either photo. "
    "Reply with only A or B."
)


def reverse_view(reference, lut):
    visible = reference.astype(np.int16)
    candidate = reference.copy()
    before = candidate.copy()
    lowest = np.full(visible.shape[:2], 766)
    for _ in range(ITERATIONS + 1):
        cycle = apply_table(candidate, lut)
        delta = visible - cycle
        errors = np.abs(delta).sum(axis=-1)
        better = errors < lowest
        before[better] = candidate[better]
        lowest[better] = errors[better]
        candidate = np.clip(candidate + delta, 0, 255).astype(np.uint8)
    check = np.abs(apply_table(before, lut).astype(np.int16) - visible).mean()
    if not np.isclose(check, lowest.mean() / 3, atol=1e-12, rtol=0):
        raise ValueError("Inverse cycle did not reproduce its measured error")
    return before, float(check)


def score(advisor, token_ids, views, order):
    text = [{'type': 'text', 'text': 'Photo A'}, {'type': 'image', 'image': views[order[0]]},
            {'type': 'text', 'text': 'Photo B'}, {'type': 'image', 'image': views[order[1]]},
            {'type': 'text', 'text': PROMPT}]
    args = advisor.processor.apply_chat_template(
        [{'role': 'user', 'content': text}], tokenize=True, add_generation_prompt=True,
        return_dict=True, return_tensors='pt',
    ).to(advisor.model.device)
    with advisor.torch.inference_mode():
        logits = advisor.model(**args, use_cache=False, logits_to_keep=1).logits[0, -1]
        values = logits[token_ids].float().cpu().tolist()
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite comparison scores")
    return dict(zip(order, values, strict=True))


def decide(reference, target, advisor, tokens, lut):
    if np.array_equal(reference, target):
        return {"action": "off", "identity": True}, {}
    observed = np.array(scaled(reference))
    restored, error = reverse_view(observed, lut)
    record = {"cycle_mae": error, "identity": False, "orders": [], "action": "fallback"}
    pictures = {"observed": observed, "reversed": restored}
    if error <= CYCLE_LIMIT:
        views = {role: Image.fromarray(rgb) for role, rgb in pictures.items()}
        results = [score(advisor, tokens, views, order) for order in (LABELS, LABELS[::-1])]
        margins = [result["reversed"] - result["observed"] for result in results]
        record.update(orders=results, margins=margins,
                      action="on" if min(margins) > 0 else "off" if max(margins) < 0 else "fallback")
    return record, pictures


def run(base, pack, out, reverse):
    started = monotonic()
    archive = base / "shared-warm-look-shading-bend-a"
    inputs = checked_json(archive / "inputs.json", INPUTS)
    exports = checked_json(archive / "exports.json", EXPORTS)
    fixtures = cohorts(base)
    tables, entries, _ = read_tables(pack)
    lut = tables["golden-hour"]
    advisor = VisionAdvisor()
    encoded = [advisor.processor.tokenizer.encode(x, add_special_tokens=False) for x in ("A", "B")]
    if any(len(ids) != 1 for ids in encoded) or encoded[0] == encoded[1]:
        raise ValueError("Response options must map to different single tokens")
    tokens = [ids[0] for ids in encoded]
    out.mkdir()

    frozen, frames = {}, {}
    for family in sorted(fixtures, reverse=reverse):
        original = fixtures[family][2]
        recorded = photo(archive / "inputs" / family / "target.png", inputs[family]["target"]["input"])
        np.testing.assert_array_equal(original, recorded)
        identity, _ = decide(original, original, advisor, tokens, lut)
        assert identity == {"action": "off", "identity": True}
        for encoding in sorted(FORMATS, reverse=reverse):
            name = f"{family}/{encoding}"
            folder = out / name
            folder.mkdir(parents=True)
            frozen[name], frames[name] = {"identity": identity, "states": {}}, {}
            for role in sorted(ROLES, reverse=reverse):
                ledger = inputs[family][encoding][role]
                reference = photo(archive / "inputs" / family / encoding / f"{role}.{encoding}", ledger["input"])
                row = exports["outputs"][name][role]
                if row["reference"] != ledger["input"]:
                    raise ValueError("Baseline output used a different reference revision")
                baseline = read_export(archive / "13" / "cases" / name / f"{role}.png", row["output"], original.shape)
                decision, views = decide(reference, original, advisor, tokens, lut)
                action = decision["action"]
                if action == "on":
                    candidate = apply_table(original, lut)
                elif action == "off":
                    candidate = original
                else:
                    candidate = baseline
                decision["reference"] = ledger["input"]
                decision["output_sha256"] = save(folder / f"{role}.png", candidate)
                decision["input_views"] = {label: save(folder / f"{role}-{label}.png", image)
                                           for label, image in views.items()}
                frozen[name]["states"][role] = decision
                frames[name][role] = {"baseline": baseline, "candidate": candidate, **views}
                if monotonic() - started > BUDGET_SECONDS:
                    raise TimeoutError("The visual comparison exceeded its per-run compute budget")
            print(name, {role: rec["action"] for role, rec in sorted(frozen[name]["states"].items())}, flush=True)
    json_to(out / "predictions.json", frozen)

    results = {}
    for name in sorted(frozen):
        family, encoding = name.split("/")
        original, masks = fixtures[family][2:4]
        expected = apply_table(original, lut)
        current = frames[name]
        current_choices = {role: row["candidate"] for role, row in current.items()}
        scores = measure(original, expected, current_choices, masks)
        inverse_comparison = {}
        for lamp in LIGHTS:
            direct = current[f"{lamp}-off"]["observed"].astype(np.int16)
            edited = current[f"{lamp}-on"]
            inverse_comparison[lamp] = {
                "observed_to_camera_mae": float(np.abs(edited["observed"].astype(np.int16) - direct).mean()),
                "inverse_to_camera_mae": float(np.abs(edited["reversed"].astype(np.int16) - direct).mean()),
            }
        states = frozen[name]["states"]
        hits = sum(row["action"] == role.rsplit("-", 1)[1] for role, row in states.items())
        ordered = {role: current[role] for role in ROLES}
        board = panel(out / name / "comparison.png", {
            "target": {"original": original, "expected warm": expected},
            "observed reference": {role: rec["observed"] for role, rec in ordered.items()},
            "inverse reference": {role: rec["reversed"] for role, rec in ordered.items()},
            "13": {role: rec["baseline"] for role, rec in ordered.items()},
            "candidate": {role: rec["candidate"] for role, rec in ordered.items()},
        })
        results[name] = {"hits": hits, "scores": scores, "inverse_comparison": inverse_comparison, "board_sha256": board}
    passed = all(results[f"{family}/{fmt}"]["hits"] == 4 and results[f"{family}/{fmt}"]["scores"]["exact_gate"]
                 for family in MATCHED for fmt in FORMATS)
    json_to(out / "results.json", {
        "model_revision": MODEL_REVISION, "model_sha256": MODEL_SHA256, "option_tokens": tokens, "prompt": PROMPT,
        "script_sha256": digest(Path(__file__)), "protocol_sha256": digest(PROTOCOL), "inputs": INPUTS, "exports": EXPORTS,
        "look": entries["golden-hour"], "prediction_sha256": digest(out / "predictions.json"),
        "passed": passed, "results": results,
    })


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("base", "pack", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
