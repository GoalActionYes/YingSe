"""Score single-image highlight localization against a published polarization plate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


SIZE = 256
PLATE_HASH = '610f099f9218a634ba0ebf612c3034533217be7d9be855b58757e78741cc9dad'
# Input (a), diffuse (b, top), specular (b, bottom). Right and bottom are exclusive.
PANELS = (
    ((66, 144, 443, 553), (518, 144, 895, 553), (518, 605, 895, 1011)),
    ((66, 1063, 446, 1481), (520, 1063, 900, 1481), (520, 1537, 900, 1956)),
    ((66, 2008, 441, 2425), (520, 2008, 895, 2425), (520, 2477, 895, 2895)),
    ((66, 2948, 450, 3430), (520, 2948, 904, 3430), (520, 3484, 904, 3972)),
)
Y_WEIGHTS = (.2126, .7152, .0722)
GRID_Y, GRID_X = np.mgrid[:SIZE, :SIZE] / SIZE
OVAL = ((GRID_X - .49) / .37)**2 + ((GRID_Y - .56) / .30)**2 <= 1
OFFSETS = np.arange(-18, 19, dtype=float)
GAUSSIAN = np.exp(-.5 * (OFFSETS / 6)**2)
GAUSSIAN /= GAUSSIAN.sum()


def candidates(rgb):
    luma = rgb @ Y_WEIGHTS
    maximum = rgb.max(axis=2)
    saturation = (maximum - rgb.min(axis=2)) / np.maximum(maximum, 1)
    valid = OVAL & (rgb.min(axis=2) >= 8) & (maximum <= 247)
    luma_delta = luma - blur(luma)
    saturation_delta = blur(saturation) - saturation
    highlight = np.maximum(luma_delta, 0) * np.maximum(saturation_delta, 0)
    return luma, valid, highlight


def blur(channel):
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (18, 18)
        padded = np.pad(channel, pad, mode='reflect')
        channel = np.apply_along_axis(lambda line: np.convolve(line, GAUSSIAN, mode='valid'), axis, padded)
    return channel


def geometry_check(luma, diffuse):
    left = luma >= 24
    right = diffuse >= 24
    iou = np.count_nonzero(left & right) / np.count_nonzero(left | right)
    first = np.stack(np.gradient(luma), axis=2)[OVAL].ravel()
    second = np.stack(np.gradient(diffuse), axis=2)
    y, x = np.nonzero(OVAL)
    first -= first.mean()
    shifts = []
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            sample = second[y + dy, x + dx].ravel()
            sample -= sample.mean()
            rho = np.dot(first, sample) / (np.linalg.norm(first) * np.linalg.norm(sample))
            shifts.append((float(rho), dx, dy))
    rho, dx, dy = max(shifts)
    passed = iou >= .90 and rho >= .25 and max(abs(dx), abs(dy)) <= 2
    return {'silhouette_iou': iou, 'gradient_peak': rho, 'gradient_shift_xy': (dx, dy), 'pass': passed}


def top_pixels(values, valid, count, positive=False):
    flat = values.ravel()
    eligible = np.flatnonzero(valid.ravel() & ((flat > 0) if positive else True))
    order = np.argsort(-flat[eligible], kind='stable')
    selected = np.zeros(values.size, dtype=bool)
    selected[eligible[order[:count]]] = True
    return selected.reshape(values.shape)


def compare(plate, boxes):
    crops = tuple(
        np.asarray(plate.crop(box).resize((SIZE, SIZE), Image.Resampling.BILINEAR))
        for box in boxes
    )
    source, diffuse, specular = crops
    luma, valid, score = candidates(source)
    diffuse_luma, diffuse_valid, diffuse_score = candidates(diffuse)
    geometry = geometry_check(luma, diffuse_luma)
    count = int(np.count_nonzero(valid)) // 10
    truth = top_pixels(specular @ Y_WEIGHTS, valid, count)
    baseline = top_pixels(luma, valid, count)
    probe = top_pixels(score, valid, count, positive=True)
    source_q90 = float(np.percentile(score[valid], 90))
    diffuse_q90 = float(np.percentile(diffuse_score[diffuse_valid], 90))
    metrics = {
        'crop_rectangles': boxes,
        'geometry': geometry,
        'input_valid_pixels': int(np.count_nonzero(valid)),
        'diffuse_valid_pixels': int(np.count_nonzero(diffuse_valid)),
        'top_budget': int(count),
        'baseline_hit_rate': int(np.count_nonzero(baseline & truth)) / count,
        'candidate_hit_rate': int(np.count_nonzero(probe & truth)) / count,
        'candidate_pixels': int(np.count_nonzero(probe)),
        'input_candidate_p90': source_q90,
        'diffuse_candidate_p90': diffuse_q90,
        'diffuse_over_input': diffuse_q90 / source_q90 if source_q90 else None,
    }
    return metrics, crops, (truth, baseline, probe)


def board(results):
    labels = ('Input', 'Polarized highlight', 'Brightest 10%', 'Local score', 'Diffuse-only')
    canvas = Image.new('RGB', (SIZE * len(labels), (SIZE + 24) * len(results) + 24), '#151922')
    draw = ImageDraw.Draw(canvas)
    for index, label in enumerate(labels):
        draw.text((index * SIZE + 8, 5), label, fill='white')
    for row, (metrics, (source, diffuse, specular), (truth, baseline, probe)) in enumerate(results):
        images = [source, specular, source, source, diffuse]
        for index, rgb in enumerate(images):
            left = index * SIZE
            upper = 24 + row * (SIZE + 24)
            annotated = rgb.copy()
            if 1 <= index <= 3:
                selection = (truth, baseline, probe)[index - 1]
                annotated[selection] = annotated[selection] // 2 + np.array((0, 116, 95), dtype=np.uint8)
            canvas.paste(Image.fromarray(annotated), (left, upper))
            if index in (2, 3):
                metric = 'baseline_hit_rate' if index == 2 else 'candidate_hit_rate'
                draw.text((left + 8, upper + SIZE + 5), f"{metrics[metric]:.1%} overlap", fill='white')
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('figure', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reverse', action='store_true')
    args = parser.parse_args()
    identity = sha256(args.figure.read_bytes()).hexdigest()
    if identity != PLATE_HASH:
        raise ValueError('Unexpected published figure')
    with Image.open(args.figure) as plate:
        indices = list(range(len(PANELS)))
        traversal = reversed(indices) if args.reverse else indices
        cached = {idx: compare(plate, PANELS[idx]) for idx in traversal}
    results = [cached[idx] for idx in indices]
    rows = [entry[0] for entry in results]
    lifts = [row['candidate_hit_rate'] - row['baseline_hit_rate'] for row in rows]
    mean_lift = sum(lifts) / len(lifts)
    gates = {
        'geometry': all(row['geometry']['pass'] for row in rows),
        'candidate_hit_rate': all(row['candidate_hit_rate'] >= .65 for row in rows),
        'mean_lift': mean_lift >= .10,
        'worst_lift': min(lifts) >= -.03,
        'diffuse_negative': all(
            row['diffuse_over_input'] is not None and row['diffuse_over_input'] <= .65 for row in rows
        ),
    }
    evidence = {
        'input_sha256': identity,
        'rows': rows,
        'mean_lift': mean_lift,
        'gates': gates,
        'continue': all(gates.values()),
    }
    contents = json.dumps(evidence, indent=2) + '\n'
    args.output.mkdir()
    board(results).save(args.output / 'compare.png')
    (args.output / 'evidence.json').write_text(contents, encoding='utf-8', newline='\n')
    print(contents)


if __name__ == '__main__':
    main()
