"""Compare encoded display crops in the five published RawGen comparison boards."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter


REVISION = "e0c861327d63dde7bc4ef43fb94aa1e145019d7d"
SOURCE = f"https://raw.githubusercontent.com/DY112/rawgen-page/{REVISION}/assets/images/comparison/allinone"
FIGURES = {
    "1": (231026, "1668e7c4437619826aa3636b8c8b7c8c112debff"),
    "2": (287264, "fd8b3451bb365cdde56e1cb6f056e44cb080d001"),
    "3": (315208, "d63176878dd7c1fdee4fbb0e0a81480343a50dba"),
    "4": (225022, "c418a8c2e5240fb4db05bd91f9cb6a55fb1f367d"),
    "5": (302674, "5bac6c797c13afd52ab7fd602dd171a19cb5173a"),
}
ROLES = ("edited_display", "xyz_net_display", "rawgen_display", "captured_base_display")
PROTOCOL = Path(__file__).with_name("rawgen-published-neutrality-protocol.md")


def opaque_runs(coverage, threshold):
    transitions = np.flatnonzero(np.diff((coverage > threshold).astype(np.int8), prepend=0, append=0))
    return [[int(start), int(end)] for start, end in zip(transitions[::2], transitions[1::2], strict=True)
            if end - start >= 320]


def register_columns(crops, height, width):
    gray = [cv2.cvtColor(image[25:height-25, 15:width-20], cv2.COLOR_RGB2GRAY).astype(np.float32)
            for image in crops["captured_base_display"]]
    anchor = gray[0]
    window = cv2.createHanningWindow(anchor.shape[1::-1], cv2.CV_32F)
    shifts = [(0., 0.)]
    responses = [1.]
    for candidate in gray[1:]:
        (dx, dy), response = cv2.phaseCorrelate(anchor, candidate, window)
        if response < .80 or max(abs(dx), abs(dy)) > 8:
            raise ValueError("The repeated capture tile did not admit a small column translation")
        shifts.append((dx, dy))
        responses.append(response)
    matrices = [np.array([[1, 0, -dx], [0, 1, -dy]], dtype=np.float32) for dx, dy in shifts]
    aligned = {label: np.stack([cv2.warpAffine(tile, matrix, (width, height), flags=cv2.INTER_LINEAR)
                                for tile, matrix in zip(tiles, matrices, strict=True)])
               for label, tiles in crops.items()}
    return aligned, {"column_shift_xy": shifts, "column_correlation_response": responses}


def crop_board(image):
    visible = image[..., 3] > 0
    columns = opaque_runs(visible.mean(axis=0), .90)
    rows = opaque_runs(visible.mean(axis=1), .85)
    if len(columns) != 5 or len(rows) != 4:
        raise ValueError("The board must have five edit columns and four method rows")
    width = min(end - start for start, end in columns)
    height = min(end - start for start, end in rows)
    if min(width, height) < 320:
        raise ValueError("Comparison tiles are too small")
    crops = {
        label: np.stack([image[y0:y0+height, x0:x0+width, :3] for x0, _ in columns])
        for label, (y0, _) in zip(ROLES, rows, strict=True)
    }
    mask = np.ones((height, width), dtype=bool)
    mask[:int(np.ceil(.18*height))] = False
    mask[int(.54*height)-10:, int(.52*width)-10:] = False
    mask[-10:] = mask[:, :10] = mask[:, -10:] = False
    for y0, _ in rows:
        for x0, _ in columns:
            mask &= visible[y0:y0+height, x0:x0+width]
    center = np.zeros_like(mask)
    center[int(.25*height):int(.75*height), int(.18*width):int(.82*width)] = True
    areas = {"main": mask, "center": mask & center}
    return crops, areas, {"columns": columns, "rows": rows, "width": width, "height": height}


def display_gradients(image, region):
    luminance = np.asarray(Image.fromarray(image).convert("L").filter(ImageFilter.GaussianBlur(2)), dtype=np.float64)
    y, x = np.gradient(luminance)
    return np.concatenate((y[region], x[region]))


def gradient_agreement(crops, target, area):
    reference = [display_gradients(frame, area) for frame in target]
    values = []
    for index, frame in enumerate(crops):
        changed = display_gradients(frame, area)
        base = reference[index]
        scale = np.linalg.norm(changed) * np.linalg.norm(base)
        values.append(float(np.dot(changed, base) / scale) if scale else 0.)
    return values


def mean_error(first, second):
    return float(np.abs(np.subtract(first, second, dtype=np.int16)).mean())


def measure(crops, base, area):
    foreground, expected = crops[:, area], base[:, area]
    errors = [mean_error(edited, source) for edited, source in zip(foreground, expected, strict=True)]
    distances = [mean_error(foreground[first], foreground[second]) for first, second in combinations(range(5), 2)]
    return {"pixels": int(area.sum()), "base_mae_by_expert": errors, "dispersion_mae_by_pair": distances,
            "base_mae": float(np.mean(errors)), "dispersion_mae": float(np.mean(distances))}


def inspect(path, identity):
    payload = path.read_bytes()
    blob = sha1(f"blob {len(payload)}\0".encode("ascii") + payload).hexdigest()
    if (len(payload), blob) != identity:
        raise ValueError("Changed published figure")
    evidence = {"bytes": len(payload), "blob": blob, "sha256": sha256(payload).hexdigest(),
                "source": f"{SOURCE}/{path.name}"}
    with Image.open(BytesIO(payload)) as board:
        if board.mode != "RGBA" or board.format != "WEBP":
            raise ValueError("Expected published RGBA WebP")
        evidence["size"] = list(board.size)
        try:
            crops, areas, layout = crop_board(np.asarray(board))
        except ValueError as error:
            return {**evidence, "admitted": False, "reason": str(error)}

    raw_truth = crops["captured_base_display"]
    unregistered_truth = measure(raw_truth, raw_truth, areas["main"])
    try:
        crops, alignment = register_columns(crops, layout["height"], layout["width"])
    except ValueError as error:
        return {**evidence, "layout": layout, "admitted": False, "reason": str(error),
                "unregistered_base_dispersion": unregistered_truth["dispersion_mae_by_pair"]}
    truth = crops["captured_base_display"]
    measures = {region: {name: measure(tiles, truth, area) for name, tiles in crops.items()}
                for region, area in areas.items()}
    structure = {name: gradient_agreement(tiles, truth, areas["main"]) for name, tiles in crops.items()}
    all_truth = measures["main"]["captured_base_display"]
    admitted = (max(all_truth["dispersion_mae_by_pair"]) <= 3 and
                all(min(result) >= .80 for result in structure.values()))
    return {**evidence, "layout": layout, "alignment": alignment, "measures": measures, "admitted": admitted,
            "unregistered_base_dispersion": unregistered_truth["dispersion_mae_by_pair"], "gradient_cosine": structure,
            "crop_sha256": {name: sha256(tiles.tobytes()).hexdigest() for name, tiles in crops.items()},
            "mask_sha256": {region: sha256(area.tobytes()).hexdigest() for region, area in areas.items()}}


def compare(cases, region):
    improvements, regressions = [], []
    for name, case in sorted(cases.items()):
        if not case["admitted"]:
            continue
        measures = case["measures"][region]
        method, comparison = (measures[role] for role in ("rawgen_display", "xyz_net_display"))
        differences = [method[key] - comparison[key] for key in ("base_mae", "dispersion_mae")]
        if max(differences) < 0:
            improvements.append(name)
        if max(differences) > 3:
            regressions.append(name)
    return {"improved_both": improvements, "regressions": regressions,
            "passed": len(improvements) >= 4 and not regressions}


def run(source, output, reverse):
    cv2.setNumThreads(1)
    cases = {case: inspect(source / f"{case}.webp", FIGURES[case]) for case in sorted(FIGURES, reverse=reverse)}
    results = {area: compare(cases, area) for area in ("main", "center")}
    evidence = {"revision": REVISION, "protocol_sha256": sha256(PROTOCOL.read_bytes()).hexdigest(),
                "cases": cases, "summary": results, "both_regions_passed": all(row["passed"] for row in results.values())}
    output.write_bytes((json.dumps(evidence, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8"))
    print({"summary": results, "admitted": sorted(case for case, row in cases.items() if row["admitted"])})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
