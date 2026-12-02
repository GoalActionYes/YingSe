"""Check if local color fitting helps known-look replay on native portrait images."""

from argparse import ArgumentParser
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import lsmr

from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_commons_authored_portrait_replay import EXPECTED, regions
from probe_highlight_resize_order import as_rgb8, open_portrait, shrink
from probe_openstill_look_intake import interpolate, read_tables
from probe_target_mirror_chroma import panel, save
from reference_color_app.lut import Mapping, apply_mapping
from segment import Segmenter
from spatial_render import finish_spatial


SIZE = 9
SAMPLES = 4096
BUDGET = 180
STRENGTH = .8
LOOKS = ('golden-hour', 'lift-shadows')
ZONES = ('whole', 'face', 'pale')


def grid_weights(rgb):
    position = rgb * (SIZE - 1)
    lo = np.minimum(position.astype(np.int32), SIZE - 2)
    frac = position - lo
    vertices, weights = [], []
    for corner in product((0, 1), repeat=3):
        vertices.append(np.ravel_multi_index((lo + corner).T, (SIZE,) * 3))
        weights.append(np.prod(np.where(corner, frac, 1 - frac), axis=1))
    columns = np.stack(vertices, axis=1).ravel()
    rows = np.repeat(np.arange(len(rgb)), 8)
    return sparse.csr_matrix((np.stack(weights, axis=1).ravel(), (rows, columns)),
                             shape=(len(rgb), SIZE**3))


def grid_regularizer():
    indices = np.arange(SIZE**3).reshape((SIZE,) * 3)
    pairs = []
    for axis in range(3):
        slab = np.moveaxis(indices, axis, 0)
        pairs.append(np.column_stack((slab[:-1].ravel(), slab[1:].ravel())))
    pairs = np.concatenate(pairs)
    rows = np.repeat(np.arange(len(pairs)), 2)
    differences = sparse.csr_matrix((np.tile((1., -1.), len(pairs)), (rows, pairs.ravel())),
                                    shape=(len(pairs), SIZE**3))
    return sparse.vstack((np.sqrt(.25) * differences, np.sqrt(.001) * sparse.eye(SIZE**3)), format='csr')


def local_mapping(before, after):
    first, second = before / 255., after / 255.
    matrix = grid_weights(first)
    penalty = grid_regularizer()
    solved = []
    for channel in range(3):
        usable = (after[:, channel] > 2) & (after[:, channel] < 253)
        system = sparse.vstack((matrix[usable], penalty), format='csr')
        values = np.r_[(second - first)[usable, channel], np.zeros(penalty.shape[0])]
        result = lsmr(system, values, atol=1e-8, btol=1e-8, maxiter=500)
        if result[1] not in (0, 1, 2):
            raise RuntimeError(f'Unconverged local fit: {result[1]}')
        solved.append(result[0])
    side = np.linspace(0, 1, 64)
    rgb = np.stack(np.meshgrid(side, side, side, indexing='ij'), axis=-1)
    delta = (grid_weights(rgb.reshape(-1, 3)) @ np.stack(solved, axis=1)).reshape(rgb.shape)
    graded = np.clip(rgb + delta, 0, 1)
    return Mapping(np.stack([.2 * rgb + .8 * graded, graded]).astype(np.float32), {})


def sample(image):
    yy, xx = np.ogrid[:image.shape[0], :image.shape[1]]
    training = (yy // 16 + xx // 16) % 2 == 0
    flat = image.reshape(-1, 3)
    result = {}
    for role, mask in (('fit', training), ('holdout', ~training)):
        indices = np.flatnonzero(mask)
        if len(indices) < SAMPLES:
            raise ValueError('Not enough disjoint reference pixels')
        result[role] = flat[indices[np.linspace(0, len(indices) - 1, SAMPLES, dtype=np.int64)]]
    return result


def known(image, table):
    flat = image.reshape(-1, 3)
    output = np.empty_like(flat)
    for start in range(0, len(flat), 65536):
        selection = slice(start, start + 65536)
        output[selection] = np.rint(255 * interpolate(table, flat[selection] / 255.)).astype(np.uint8)
    return output.reshape(image.shape)


def palette(image):
    rgb = image.reshape(-1, 3).astype(np.uint32)
    codes = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
    colors, indices = np.unique(codes, return_inverse=True)
    values = np.column_stack((colors >> 16, colors >> 8, colors)).astype(np.uint8)
    return values, indices


def apply_palette(original, values, indices):
    return finish_spatial(original, values[indices].reshape(original.shape), STRENGTH)

def evaluate(original, expected, actual, mask):
    totals = np.zeros(5, dtype=np.int64)
    for start in range(0, original.shape[0], 64):
        sl = slice(start, start + 64)
        scope = mask[sl] if mask is not None else slice(None)
        a, b, c = [image[sl][scope].astype(np.int32) for image in (original, expected, actual)]
        want, got = b - a, c - a
        totals += (a.size, np.abs(want).sum(), np.sum(want * want), np.sum(want * got), np.abs(b - c).sum())
    count, magnitude, norm, dot, abs_error = map(int, totals)
    if count < 3 * 256:
        return {'pixels': count // 3, 'available': False}
    return {'pixels': count // 3, 'available': True, 'mae': float(abs_error / count),
            'projection': dot / norm if magnitude >= count else None}


def pass_region(row):
    return row['available'] and row['mae'] <= 3. and (row['projection'] is None or .75 <= row['projection'] <= 1.25)


def controls():
    levels = np.rint(np.linspace(0, 255, 17)).astype(np.uint8)
    colors = np.stack(np.meshgrid(levels, levels, levels, indexing='ij'), axis=-1).reshape(-1, 3)
    sample_grid = colors[(colors.min(1) >= 32) & (colors.max(1) <= 224)]
    np.testing.assert_array_equal(apply_mapping(sample_grid, local_mapping(colors, colors), 1), sample_grid)
    target = np.rint(.75 * colors + 12).astype(np.uint8)
    expected = np.rint(.75 * sample_grid + 12).astype(np.uint8)
    observed = apply_mapping(sample_grid, local_mapping(colors, target), 1)
    error = int(np.max(np.abs(observed.astype(np.int16) - expected)))
    if error > 1:
        raise AssertionError(f'Known affine control exceeded code-level tolerance: {error}')
    return {'identity': True, 'uniform_max_error': error}


def run(archive, table_path, out):
    started = monotonic()
    cv2.setNumThreads(1)
    control = controls()
    tables, records, _ = read_tables(table_path)
    metadata = json.loads((archive / 'manifest.json').read_bytes())
    inputs, samples, masks, palettes, provenance = {}, {}, {}, {}, {}
    scorer = Segmenter()
    try:
        for item in metadata:
            if item['state'] != 'before':
                continue
            name = item['case']
            rgb16, provenance[name] = open_portrait(archive, name, item)
            thumb = as_rgb8(shrink(rgb16, 768, cv2.INTER_LANCZOS4))
            inputs[name] = as_rgb8(rgb16)
            samples[name] = sample(inputs[name])
            palettes[name] = palette(inputs[name])
            areas = regions(scorer, thumb)
            masks[name] = {zone: cv2.resize(areas[zone].astype(np.uint8),
                                           inputs[name].shape[1::-1], interpolation=cv2.INTER_NEAREST).astype(bool)
                           for zone in ('face', 'pale')}
            masks[name]['whole'] = None
    finally:
        scorer.close()
    if set(inputs) != set(EXPECTED):
        raise ValueError('Unexpected portrait cases')
    out.mkdir()
    reports, tiles = {}, {}
    for look in LOOKS:
        table = tables[look]
        reports[look] = {}
        for name, original in inputs.items():
            donors = [donor for donor in inputs if donor != name]
            before = np.concatenate([samples[donor]['fit'] for donor in donors])
            after = known(before, table)
            cubic = learn(before, after, np.ones(len(before), bool))
            if cubic is None:
                raise ValueError('Global fit is singular')
            maps = {'cubic': cubic_mapping(cubic), 'lattice': local_mapping(before, after)}
            folder = out / look / name
            folder.mkdir(parents=True)
            row = {'donors': donors, 'training_pixels': len(before), 'inference': {}, 'scores': {}}
            colors, indices = palettes[name]
            frames = {arm: apply_palette(original, apply_mapping(colors, transform, 1), indices)
                      for arm, transform in maps.items()}
            for arm, transform in maps.items():
                row['inference'][arm] = {
                    'png': save(folder / f'{arm}.png', frames[arm]),
                    'holdout': {donor: float(np.abs(apply_mapping(samples[donor]['holdout'], transform, 1).astype(np.int16)
                                                       - known(samples[donor]['holdout'], table)).mean())
                                for donor in donors},
                }
            row['original'] = save(folder / 'original.png', original)
            row['fit_pair_hashes'] = [sha256(x.tobytes()).hexdigest() for x in (before, after)]
            (folder / 'inference.json').write_text(json.dumps(row, indent=2) + '\n', encoding='utf-8')
            expected = apply_palette(original, known(colors, table), indices)
            row['expected'] = save(folder / 'expected.png', expected)
            for arm, frame in frames.items():
                row['scores'][arm] = {zone: evaluate(original, expected, frame, masks[name][zone]) for zone in ZONES}
            candidate, baseline = (row['scores'][arm] for arm in ('lattice', 'cubic'))
            row['gained_pale'] = candidate['pale']['available'] and baseline['pale']['available'] and (
                baseline['pale']['mae'] - candidate['pale']['mae'] >= .5)
            row['candidate_complete'] = all(pass_region(candidate[zone]) for zone in ZONES) and (
                max(row['inference']['lattice']['holdout'].values()) <= 3.)
            row['regressions'] = [zone for zone in ZONES if pass_region(baseline[zone]) and not pass_region(candidate[zone])]
            reports[look][name] = row
            tiles[f'{name}/{look}'] = {arm: as_rgb8(shrink(frame.astype(np.uint16) * 257, 240, cv2.INTER_AREA))
                                      for arm, frame in {'original': original, **frames, 'expected': expected}.items()}
            print(f'{look}/{name} in {monotonic()-started:.1f}s', flush=True)
            if monotonic() - started > BUDGET:
                raise TimeoutError('Native portrait lattice exceeded its fixed budget')
    gains = [name for name, row in reports['golden-hour'].items() if row['candidate_complete'] and row['gained_pale']]
    passed = len(gains) >= 2 and not any(row['regressions'] for group in reports.values() for row in group.values())
    result = {'sources': provenance, 'tables': {look: records[look] for look in LOOKS}, 'controls': control,
              'passes': passed, 'warm_gain': gains, 'groups': reports, 'board_sha256': panel(out / 'compare.png', tiles)}
    (out / 'results.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('archive', 'table_path', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.archive, args.table_path, args.output)
