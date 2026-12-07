"""Compare forehead highlight color with an offline white target in Meyer et al. Figure 2."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


FOREHEADS = (
    (193, 208, 244, 238),
    (183, 192, 233, 222),
    (171, 177, 221, 207),
    (170, 190, 227, 220),
    (171, 180, 220, 210),
    (149, 166, 201, 197),
    (142, 178, 196, 211),
    (153, 172, 202, 202),
    (137, 179, 189, 210),
)
TARGET = (25, 93, 100, 150)
SHAPE = (400, 533)
REQUIRED_COVERAGE = .70
LUMA = (.2126, .7152, .0722)
ARMS = {'single': (2, (4, 6, 8)), 'mixed': (3, (5, 7, 9))}


def cut(image, box):
    left, top, right, bottom = box
    patch = image[top:bottom, left:right].reshape(-1, 3)
    dark = np.any(patch < 8, axis=1)
    near_white = np.any(patch > 247, axis=1)
    valid = ~dark & ~near_white
    coverage = {
        'pixels': int(len(patch)),
        'valid': int(np.count_nonzero(valid)),
        'low_channel': int(np.count_nonzero(dark)),
        'high_channel': int(np.count_nonzero(near_white)),
        'valid_fraction': float(np.mean(valid)),
    }
    return patch[valid], coverage


def angles(first, second):
    denominator = np.linalg.norm(first) * np.linalg.norm(second)
    if denominator <= 1e-12:
        return None
    cosine = np.clip(np.dot(first, second) / denominator, -1, 1)
    return float(np.rad2deg(np.arccos(cosine)))


def chromaticity(color):
    return np.asarray(color) / sum(color)


def inspect(path, forehead):
    image = Image.open(path)
    if image.size != SHAPE or image.mode != 'RGB':
        raise ValueError(f'{path.name} has an unexpected shape or color mode.')
    rgb = np.asarray(image)
    skin, skin_coverage = cut(rgb, forehead)
    target, target_coverage = cut(rgb, TARGET)
    row = {
        'sha256': sha256(path.read_bytes()).hexdigest(),
        'forehead_box': forehead,
        'forehead_coverage': skin_coverage,
        'target_coverage': target_coverage,
    }
    enough_coverage = (
        skin_coverage['valid_fraction'] >= REQUIRED_COVERAGE
        and target_coverage['valid_fraction'] >= REQUIRED_COVERAGE
    )
    row['valid'] = enough_coverage
    if enough_coverage:
        order = np.argsort(-(skin @ LUMA), kind='stable')
        top = skin[order[:len(skin) // 10]]
        featured = np.median(top, axis=0)
        baseline = np.median(skin, axis=0)
        reference = np.median(target, axis=0)
        row['top_count'] = len(top)
        row['median_rgb8'] = {
            'brightest': featured.tolist(), 'all_forehead': baseline.tolist(), 'white_target': reference.tolist(),
        }
        row['brightest_error_deg'] = angles(featured, reference)
        row['baseline_error_deg'] = angles(baseline, reference)
    return row, image


def compare_changes(rows):
    groups = {}
    for arm, (anchor, filters) in ARMS.items():
        results = {}
        before = rows[anchor]
        for current in filters:
            after = rows[current]
            if not (before['valid'] and after['valid']):
                results[f'L{anchor}-L{current}'] = {'valid': False}
                continue
            wave = {}
            for key in ('brightest', 'all_forehead', 'white_target'):
                wave[key] = chromaticity(after['median_rgb8'][key]) - chromaticity(before['median_rgb8'][key])
            angle = angles(wave['brightest'], wave['white_target'])
            magnitude = np.linalg.norm(wave['white_target'])
            ratio = float(np.linalg.norm(wave['brightest']) / magnitude) if magnitude > 1e-12 else None
            cosine = float(np.cos(np.deg2rad(angle))) if angle is not None else None
            results[f'L{anchor}-L{current}'] = {
                'valid': ratio is not None and cosine is not None,
                'candidate_delta': wave['brightest'].tolist(),
                'baseline_delta': wave['all_forehead'].tolist(),
                'target_delta': wave['white_target'].tolist(),
                'cosine': cosine,
                'magnitude_ratio': ratio,
            }
        groups[arm] = results
    return groups


def summarize(rows, changes):
    valid = [row for row in rows.values() if row['valid']]
    if not valid:
        return {'valid_count': 0, 'coverage_pass': False, 'absolute_pass': False, 'delta_pass': False}
    errors = [row['brightest_error_deg'] for row in valid]
    baseline_errors = [row['baseline_error_deg'] for row in valid]
    candidate_median = float(np.median(errors))
    baseline_median = float(np.median(baseline_errors))
    absolute_pass = (
        candidate_median <= 5 and baseline_median - candidate_median >= 1 and max(errors) <= 10
        and max(after - before for after, before in zip(errors, baseline_errors)) <= 2
    )
    coverage_pass = all(sum(rows[frame]['valid'] for frame in filters) >= 2 for _, filters in ARMS.values())
    valid_deltas = {arm: [row for row in results.values() if row['valid']] for arm, results in changes.items()}
    delta_pass = all(
        len(entries) >= 2 and all(
            entry['cosine'] >= .9 and .75 <= entry['magnitude_ratio'] <= 1.25 for entry in entries
        )
        for entries in valid_deltas.values()
    )
    return {
        'valid_count': len(valid), 'median_brightest_error_deg': candidate_median,
        'median_all_forehead_error_deg': baseline_median, 'worst_brightest_error_deg': max(errors),
        'coverage_pass': coverage_pass, 'absolute_pass': absolute_pass, 'delta_pass': delta_pass,
        'continue': coverage_pass and absolute_pass and delta_pass,
    }


def render_board(results):
    width, height = SHAPE
    canvas = Image.new('RGB', (3 * width, 3 * (height + 26)), '#151922')
    for number, (report, image) in results.items():
        tile = image.copy()
        draw = ImageDraw.Draw(tile)
        draw.rectangle(TARGET, outline='#23e6f0', width=2)
        draw.rectangle(report['forehead_box'], outline='#f3c368', width=2)
        left = ((number - 1) % 3) * width
        top = ((number - 1) // 3) * (height + 26)
        caption = f"L{number}   No reliable color reading"
        if report['valid']:
            caption = f"L{number}   bright {report['brightest_error_deg']:.1f}° / all {report['baseline_error_deg']:.1f}°"
        ImageDraw.Draw(canvas).text((left + 10, top + 5), caption, fill='white')
        canvas.paste(tile, (left, top + 26))
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('figures', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reverse', action='store_true')
    args = parser.parse_args()
    numbers = range(1, 10)
    order = reversed(numbers) if args.reverse else numbers
    computed = {n: inspect(args.figures / f'L{n}.jpg', FOREHEADS[n - 1]) for n in order}
    results = {n: computed[n] for n in numbers}
    rows = {n: report for n, (report, _) in results.items()}
    changes = compare_changes(rows)
    report = {'target_box': TARGET, 'rows': rows, 'change': changes, 'summary': summarize(rows, changes)}
    contents = json.dumps(report, indent=2, allow_nan=False) + '\n'
    args.output.mkdir()
    (args.output / 'evidence.json').write_text(contents, encoding='utf-8', newline='\n')
    render_board(results).save(args.output / 'compare.png')
    print(json.dumps(report['summary']))


if __name__ == '__main__':
    main()
