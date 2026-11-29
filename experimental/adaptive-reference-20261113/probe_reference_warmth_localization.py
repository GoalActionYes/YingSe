"""Audit reference-only localization by warm chroma bandpass at fixed scales."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from probe_fau_single_reference_warmth import FAU_EVIDENCE
from probe_paired_wall_warmth_coordinate import lab
from probe_playraw_flash_room import read
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, json_to, panel, save
from run_positional_warmth_trial import MANIFEST_SHA, read_manifest, read_photo


AXIS = np.array([1600., 2800.])
AXIS /= np.linalg.norm(AXIS)
SIGMA = (1.5, 3., 6.)
MIN_SIGNAL = 2.
ARMS = ("single", "multiscale")
ROOT = "gros-local-editor-channel-v2"
GROS = "0198b52a85999a5f04a7939742712dec26c1e29d31cdca96db32d08425beb0c7"
FILM_ROOT = "gros-film-b-cross-v2"
FILM = "4413ee3468586d3ab5e715013c5e86d9c24412781e8385e75d5664b6e50df260"
FAU_PRESSURE = "2bc39840519a2bba0ed9d8541ff957038a8b38a6510b1a8b62018be5f77899d5"


def blur(array, sigma):
    size = 2 * int(np.ceil(4 * sigma)) + 1
    return cv2.GaussianBlur(array, (size, size), sigma, borderType=cv2.BORDER_REFLECT_101)


def chroma_maps(colors):
    shifts = np.stack([blur(colors, sigma) - blur(colors, sigma * 4) for sigma in SIGMA])
    scores = shifts @ AXIS
    median_index = np.argsort(scores, axis=0, kind="stable")[1]
    y, x = np.indices(colors.shape[:2])
    return {"single": (scores[1], shifts[1]), "multiscale": (scores[median_index, y, x], shifts[median_index, y, x])}


def proposal(score, vector):
    y, x = np.unravel_index(np.argmax(score), score.shape)
    peak = float(score[y, x])
    info = dict(peak=peak, point=[int(y), int(x)], accepted=False, fraction=0., direction=None)
    if peak < MIN_SIGNAL:
        return np.zeros(score.shape, dtype=bool), {**info, "reason": "weak peak"}
    _, labels = cv2.connectedComponents((score >= max(MIN_SIGNAL, .5 * peak)).astype(np.uint8), connectivity=8)
    included = labels == labels[y, x]
    fraction = float(included.mean())
    if fraction > .25:
        return np.zeros(score.shape, dtype=bool), {**info, "fraction": fraction, "reason": "broad response"}
    direction = np.median(vector[included], axis=0)
    return included, {**info, "accepted": True, "fraction": fraction, "direction": direction.tolist()}


def thumbnail(photo):
    h, w = photo.shape[:2]
    if photo.ndim != 3 or photo.shape[2] != 3 or photo.dtype != np.uint8 or min(h, w) < 8:
        raise ValueError("Expected RGB8 photograph")
    size = max(8, round(256*w/max(h, w))), max(8, round(256*h/max(h, w)))
    return np.asarray(Image.fromarray(photo).resize(size, Image.Resampling.BILINEAR))


def digest_pixels(pixels):
    header = f"{pixels.shape[0]}x{pixels.shape[1]}:rgb8".encode()
    return sha256(header + pixels.tobytes()).hexdigest()


def load_conditions(base):
    cases = {}
    for family, entry in read_manifest()["families"].items():
        names = dict(cold=("base", "edited"), warm=("captured", "captured_edited"))
        cases[f"wall/{family}"] = {tag: [read_photo(base, entry["reference"][role], family) for role in value]
                                   for tag, value in names.items()}
    root = base/ROOT
    skin = checked_json(root/"results.json", GROS)
    for subject in skin["qualified"]:
        cases[f"skin/{subject}"] = {
            l: [checked_rgb(root/subject/l/f"{state}.png", skin["intake"][subject][l]["hashes"][state])
                for state in ("off", "on")] for l in ("cold", "warm")
        }

    root = base/FILM_ROOT
    film = checked_json(root/"results.json", FILM)["inputs"]
    for subject in ("01", "02", "03"):
        cases[f"film/{subject}"] = {
            l: [checked_rgb(root/f"{subject}-{l}-{state}.png", film[f"{subject}-{l}"]["hashes"][state])
                for state in ("off", "on")] for l in ("cold", "warm")
        }

    frozen = checked_json(base/"single-reference-luma-coupling-a/qualification.json", FAU_PRESSURE)["pressure"]
    fau = base/"fau-shared-warmth-v1"
    ledger = checked_json(fau/"results.json", FAU_EVIDENCE)["groups"]
    qualified = [name for name, row in frozen.items() if row["qualifies"]]
    if qualified != ["lion_b_w-r_w", "lion_w_b-w_r", "bmug_w_b-w_r"]:
        raise ValueError("Changed strong FAU cohort")
    for name in qualified:
        scene, lamps = name.split("_", 1)
        pairs = {}
        for light in lamps.split("-"):
            photos = []
            for state in ("off", "on"):
                array, _, identity = read(fau/"fau"/scene/f"{light}-{state}.png", False)
                if identity != ledger[scene]["frames"][light]["files"][state]:
                    raise ValueError("Changed FAU photo")
                photos.append(array)
            pairs[light] = photos
        cases[f"fau/{name}"] = pairs
    return cases


def predict_images(cases, out):
    by_hash, groups = {}, {}
    for case, entries in cases.items():
        groups[case] = {}
        for light, pair in entries.items():
            groups[case][light] = []
            for photo in pair:
                key = digest_pixels(photo)
                groups[case][light].append(key)
                by_hash.setdefault(key, photo)
    predictions, thumbs = {}, {}
    folder = out/"predictions"
    folder.mkdir()
    for key, photo in sorted(by_hash.items()):
        small = thumbnail(photo)
        thumbs[key] = small
        rows = predictions[key] = {}
        for arm, (scores, vectors) in chroma_maps(lab(small)[:, :, 1:]).items():
            mask, report = proposal(scores, vectors)
            report["sha256"] = save(folder/f"{key}-{arm}.png", mask.astype(np.uint8)*255)
            rows[arm] = report
    return predictions, groups, thumbs


def oracle(first, second):
    if first.shape != second.shape:
        raise ValueError("Corresponding edit controls lost geometry")
    change = lab(second)[:, :, 1:] - lab(first)[:, :, 1:]
    scores = change @ AXIS
    positives = scores[scores > 0]
    if not positives.size:
        return np.zeros(scores.shape, dtype=bool), None, None
    threshold = max(MIN_SIGNAL, .5*float(np.quantile(positives, .95)))
    selected = scores >= threshold
    direction = np.median(change[selected], axis=0) if selected.sum() >= 24 else None
    return selected, direction, threshold


def overlap(candidate, truth):
    union = (candidate | truth).sum()
    return float((candidate & truth).sum()/union) if union else None


def evaluate(record, candidate, truth, direction):
    if direction is None:
        return dict(qualified=False, iou=None, passes=False)
    score = overlap(candidate, truth)
    hit = bool(truth[tuple(record["point"])])
    sign = record["direction"]
    norm = np.linalg.norm(direction)*np.linalg.norm(sign) if sign is not None else 0.
    agreement = float(direction @ sign / norm) if norm else None
    passes = (record["accepted"] and hit and score is not None and score >= .30
              and agreement is not None and agreement >= .90)
    return dict(qualified=True, iou=score, peak_hit=hit, cosine=agreement,
                axis_cosine=float(direction @ AXIS / np.linalg.norm(direction)), passes=passes)


def overlay(photo, proposed, truth=False):
    output = photo.copy()
    tint = np.array([0, 210, 106] if truth else [241, 115, 23])
    output[proposed] = np.rint(.45*tint + .55*photo[proposed]).astype(np.uint8)
    return output


def score_conditions(out, groups, predictions, thumbs):
    folder = out/"predictions"
    result = {}
    aggregate = {arm: {} for arm in ARMS}
    for case, lighting in groups.items():
        suite = case.split("/")[0]
        result[case] = {}
        swap = None
        if suite == "fau":
            all_off = [thumbs[states[0]] for states in lighting.values()]
            swap = lab(all_off[1])[:, :, 1:] - lab(all_off[0])[:, :, 1:]
        for light, (fixed, edited) in lighting.items():
            off, on = thumbs[fixed], thumbs[edited]
            truth, direction, threshold = oracle(off, on) if suite != "film" else (None, None, None)
            comparison = {}
            case_record = dict(threshold=threshold, oracle_pixels=int(truth.sum()) if truth is not None else None,
                               oracle_direction=direction.tolist() if direction is not None else None,
                               paired_physical_projection=None, arms={})
            if direction is not None:
                physical = {}
                if swap is not None:
                    strength = float(np.median(swap[truth], axis=0) @ direction / (direction @ direction))
                    case_record["paired_physical_projection"] = strength
                    physical = chroma_maps(swap)
                paired_vectors = lab(on)[:, :, 1:] - lab(off)[:, :, 1:]
                diagnostics = case_record["paired_only"] = {}
                for arm, terms in chroma_maps(paired_vectors).items():
                    mask, proposal_row = proposal(*terms)
                    paired_fit = evaluate(proposal_row, mask, truth, direction)
                    diagnostics[arm] = dict(peak=proposal_row["peak"], **paired_fit)
                    if physical:
                        control, control_row = proposal(*physical[arm])
                        physical_overlap = overlap(control, truth)
                        diagnostics[arm]["physical_peak"] = control_row["peak"]
                        diagnostics[arm]["physical_iou"] = physical_overlap
                        diagnostics[arm]["same_sign_and_location"] = (strength >= .5 and
                            physical_overlap is not None and physical_overlap >= .30 and control_row["accepted"])
            for arm in ARMS:
                scores = aggregate[arm].setdefault(suite, {"off":{}, "on":{}, "localized":{}})
                off_row, on_row = (predictions[key][arm] for key in (fixed, edited))
                scores["off"][fixed] = off_row["accepted"]
                scores["on"][edited] = on_row["accepted"]
                paths = [folder/f"{key}-{arm}.png" for key in (fixed, edited)]
                masks = [checked_rgb(path, predictions[key][arm]["sha256"]) for path, key in zip(paths,(fixed, edited))]
                masks = [mask[:, :, 0] > 0 if mask.ndim == 3 else mask > 0 for mask in masks]
                comparison[arm] = {name:overlay(image, mask) for name, image, mask in zip(("off","on"),(off,on),masks)}
                if truth is not None:
                    detail = evaluate(on_row, masks[1], truth, direction)
                    scores["localized"][edited] = detail["passes"]
                else:
                    detail = None
                case_record["arms"][arm] = dict(off=off_row["accepted"], on=on_row["accepted"],
                                                 detail=detail, overlap_across_edit=overlap(*masks))
            board = {"input": {"off": off, "on": on}, **comparison}
            if truth is not None:
                board["known edit (offline)"] = {"on": overlay(on, truth, True)}
            name = case.replace("/","-") + f"-{light}"
            case_record["panel_sha256"] = panel(out/f"{name}.png", board)
            result[case][light] = case_record
    counts = {arm: {suite: {kind: dict(total=len(rows), yes=sum(rows.values())) for kind, rows in group.items()}
                    for suite, group in cases.items()} for arm, cases in aggregate.items()}
    return result, counts, aggregate


def run(base, out):
    cv2.setNumThreads(1)
    cases = load_conditions(base)
    out.mkdir()
    predictions, groups, thumbs = predict_images(cases, out)
    receipt = out/"prediction-receipt.json"
    json_to(receipt, dict(groups=groups, predictions=predictions))
    if len(cases) != 11 or sum(len(lamps) for lamps in cases.values()) != 22:
        raise ValueError(f"Changed archive size: {len(cases)} conditions, {len(predictions)} files")
    scores, counts, rows = score_conditions(out, groups, predictions, thumbs)
    def ratio(row):
        return row["yes"] / row["total"] if row["total"] else 0.
    candidate = counts["multiscale"]
    gates = {suite: ratio(row["off"]) <= .25 and (ratio(row["localized"]) >= .75 if suite != "film" else ratio(row["on"]) <= .25)
             for suite,row in candidate.items()}
    gains, losses = [], []
    for suite, local in rows["multiscale"].items():
        previous = rows["single"][suite]
        for file, passed in local["localized"].items():
            before = previous["localized"][file]
            if passed and not before:
                gains.append(file)
            elif before and not passed:
                losses.append(file)
        for field in ("off", "on") if suite == "film" else ("off",):
            losses.extend(file for file, accepted in local[field].items() if accepted and not previous[field][file])
    # The replay gate requires every suite and a strict same-reference improvement.
    increments = dict(gained=gains, lost=losses, passed=bool(gains and not losses))
    json_to(out/"results.json", dict(manifest=MANIFEST_SHA, source_hashes=[GROS,FILM,FAU_PRESSURE,FAU_EVIDENCE],
                                      receipt=digest(receipt), unique=len(predictions), scores=scores,
                                      counts=counts, gates=gates, increments=increments,
                                      advance=all(gates.values()) and increments["passed"]))
    print(len(predictions), counts, gates, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
