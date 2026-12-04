"""Audit where two production baselines apply color on the four public paper examples."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import actual_png, request, serving
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import CHECKPOINT, STABLE_SHA, STRENGTH, research13, stable


PAPER_SHA = '5fb7eacc7007ccf6b35c366f280492a34fa27fd42c4f3cc099697270d0bc7946'
CROP_X = (8, 92)
VECTORS = {
    'less_orange': (-1., 0., 1.),
    'greener': (-.5, 1., -.5),
    'greener_than_red': (-1., 1., 0.),
    'bluer_than_red': (-1., 0., 1.),
    'brighter': (.2126, .7152, .0722),
}
CASES = {
    'water': ((23, 114), (67, 84, 86, 101), ('less_orange',),
              {'skin': (43, 47, 48, 54), 'white_dress': (29, 78, 45, 89)}),
    'trees': ((141, 232), (13, 149, 48, 168), ('greener',),
              {'skin': (52, 193, 58, 199), 'neutral_path': (69, 216, 87, 226)}),
    'sky': ((257, 348), (10, 267, 32, 287), ('greener_than_red', 'bluer_than_red'),
            {'skin': (38, 335, 53, 341), 'black_shirt': (54, 312, 62, 325)}),
    'buildings': ((370, 462), (70, 381, 86, 388), ('brighter', 'bluer_than_red'),
                  {'skin': (24, 424, 36, 430), 'white_shoe': (48, 450, 57, 454)}),
}


def rgb(path):
    with Image.open(path) as image:
        if image.mode != 'RGB':
            raise ValueError(f'Expected RGB: {path}')
        return np.array(image)


def tiles(figure, band):
    top, bottom = band
    left, right = CROP_X
    # All three cells use the same inset. The published model is for viewing only.
    return {key: figure[top:bottom, left + offset:right + offset]
            for key, offset in (('target', 0), ('reference', 96), ('published', 191))}


def view_region(image, band, box):
    x0, y0, x1, y1 = box
    assert CROP_X[0] <= x0 < x1 <= CROP_X[1] and band[0] <= y0 < y1 <= band[1]
    return image[y0-band[0]:y1-band[0], x0-CROP_X[0]:x1-CROP_X[0]]


def score(tag, original, output):
    band, edit, directions, protect = CASES[tag]
    if output.shape != original.shape:
        raise ValueError('Export changed dimensions')
    delta = output.astype(np.int16) - original.astype(np.int16)
    shift = view_region(delta, band, edit).mean(axis=(0, 1))
    gains = {name: float(shift @ VECTORS[name]) for name in directions}
    drift = {name: float(np.abs(view_region(delta, band, box)).mean())
             for name, box in protect.items()}
    return dict(edit_directions=gains, protected_mae=drift,
                effect=all(value >= 1 for value in gains.values()),
                preservation=all(value <= 3 for value in drift.values()))


def export(server, folder, ledger, order, name, start):
    for tag in order:
        if monotonic() - start > 120:
            raise TimeoutError('Public-figure export exceeded the machine budget')
        case = folder / tag
        identities = {}
        for role in ('target', 'reference'):
            identities[role] = request(server, '/api/media', (case / f'{role}.png').read_bytes(),
                                       f'{role}.png')['id']
        original = rgb(case / 'target.png')
        for role in ('target', 'reference'):
            label = 'same' if role == 'target' else 'export'
            output, sha = actual_png(server, identities['target'], identities[role],
                                     case / f'{name}-{label}.png')
            ledger[tag][f'{name}-{label}'] = sha
            if role == 'target':
                np.testing.assert_array_equal(output, original)


def run(figure, output, reverse):
    start = monotonic()
    if digest(figure) != PAPER_SHA or STRENGTH != .8:
        raise ValueError('Unexpected source image or reference strength')
    source = rgb(figure)
    if source.shape != (495, 765, 3):
        raise ValueError('Unexpected published image dimensions')
    order = sorted(CASES, reverse=reverse)
    output.mkdir()
    ledger = {}
    for tag in order:
        case = output / tag
        case.mkdir()
        ledger[tag] = {key: save(case / f'{key}.png', image)
                       for key, image in tiles(source, CASES[tag][0]).items()}
    torch.set_num_threads(4)
    for name, factory in (('stable', stable), ('13', research13)):
        with serving(factory(output / f'{name}-data')) as server:
            export(server, output, ledger, order, name, start)
    json_to(output / 'export-receipt.json', dict(sorted(ledger.items())))

    results, boards = {}, {}
    for tag in sorted(CASES):
        row, hashes = {}, ledger[tag]
        case = output / tag
        frames = {name: rgb(case / f'{name}.png')
                  for name in ('target', 'reference', 'stable-export', '13-export', 'published')}
        target = frames['target']
        half = np.rint((target.astype(np.float64) + frames['13-export']) / 2).astype(np.uint8)
        hashes['13-half'] = save(case / '13-half.png', half)
        for name, output_frame in (('original', target), ('stable', frames['stable-export']),
                                   ('13', frames['13-export']), ('13-half', half)):
            row[name] = score(tag, target, output_frame)
        results[tag] = dict(filename_sha256=hashes, rows=row)
        boards[tag] = frames
    control = (row['rows']['original'] for row in results.values())
    assert all(row['preservation'] and not row['effect'] for row in control)
    board = panel(output / 'compare.png', boards)
    counts = {key: sum(row['rows'][key]['effect'] and row['rows'][key]['preservation']
                       for row in results.values()) for key in ('original', 'stable', '13', '13-half')}
    json_to(output / 'results.json',
            {'figure_sha256': PAPER_SHA, 'strength': STRENGTH, 'board_sha256': board,
             'algorithms': {'stable': STABLE_SHA, '13': CHECKPOINT}, 'cases': results,
             'counts': counts})
    print(json.dumps({'counts': counts, 'wall_seconds': monotonic() - start}), flush=True)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('figure', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reverse', action='store_true')
    run(**vars(parser.parse_args()))
