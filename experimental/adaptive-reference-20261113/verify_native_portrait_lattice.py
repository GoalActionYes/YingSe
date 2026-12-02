"""Verify repeated native outputs, region metrics, and source identities."""

from argparse import ArgumentParser
from pathlib import Path
import json

import cv2
import numpy as np
from PIL import Image

from probe_commons_authored_portrait_replay import measure, regions
from probe_highlight_resize_order import as_rgb8, shrink
from probe_native_portrait_lattice import ZONES
from probe_reference_relative_cast import digest
from segment import Segmenter
from verify_cross_source_output_direction import files


def read(path, expected_hash):
    if digest(path) != expected_hash:
        raise ValueError(f'Changed render identity: {path}')
    with Image.open(path) as image:
        if image.format != 'PNG' or image.mode != 'RGB':
            raise ValueError(f'Unexpected render type: {path}')
        return np.array(image)


def successful(score):
    return score['available'] and score['mae'] <= 3 and (
        score['projection'] is None or .75 <= score['projection'] <= 1.25)


def verify(first, second, receipt):
    checksums = files(first)
    if checksums != files(second):
        raise ValueError('Native portrait outputs differed between runs')
    value = json.loads((first / 'results.json').read_bytes())
    count = 0
    warm_gain = []
    lost = 0
    checked = {}
    segmenter = Segmenter()
    try:
        for look, group in value['groups'].items():
            checked[look] = {}
            for portrait, record in group.items():
                folder = first / look / portrait
                original = read(folder / 'original.png', record['original'])
                expected = read(folder / 'expected.png', record['expected'])
                assert list(original.shape) == value['sources'][portrait]['shape']
                assert original.shape == expected.shape
                assert portrait not in record['donors'] and len(record['donors']) == 2
                assert record['training_pixels'] == 8192
                thumb = as_rgb8(shrink(original.astype(np.uint16) * 257, 768, cv2.INTER_LANCZOS4))
                area = regions(segmenter, thumb)
                masks = {zone: cv2.resize(area[zone].astype(np.uint8), original.shape[1::-1],
                                          interpolation=cv2.INTER_NEAREST).astype(bool) for zone in ZONES}
                scores = {}
                for arm, proof in record['inference'].items():
                    prediction = read(folder / f'{arm}.png', proof['png'])
                    assert prediction.shape == expected.shape
                    scores[arm] = {}
                    for zone, mask in masks.items():
                        check = measure(prediction, original, expected, mask)
                        claimed = record['scores'][arm][zone]
                        assert check['available'] == claimed['available'] and check['pixels'] == claimed['pixels']
                        if check['available']:
                            np.testing.assert_allclose(check['mae'], claimed['mae'], rtol=0, atol=1e-10)
                            if check['projection'] is None:
                                assert claimed['projection'] is None
                            else:
                                np.testing.assert_allclose(check['projection'], claimed['projection'], rtol=0, atol=1e-10)
                        scores[arm][zone] = check
                        count += 1
                base, candidate = scores['cubic'], scores['lattice']
                complete = all(successful(candidate[zone]) for zone in ZONES) and (
                    max(record['inference']['lattice']['holdout'].values()) <= 3.)
                gain = candidate['pale']['available'] and base['pale']['available'] and (
                    base['pale']['mae'] - candidate['pale']['mae'] >= .5)
                regressions = [zone for zone in ZONES if successful(base[zone]) and not successful(candidate[zone])]
                assert (complete, gain, regressions) == (
                    record['candidate_complete'], record['gained_pale'], record['regressions'])
                checked[look][portrait] = {'scores': scores, 'complete': complete, 'gained_pale': gain,
                                           'regressions': regressions}
                if look == 'golden-hour' and gain and complete:
                    warm_gain.append(portrait)
                lost += len(regressions)
    finally:
        segmenter.close()
    assert value['passes'] == (len(warm_gain) >= 2 and lost == 0)
    assert value['warm_gain'] == warm_gain
    target = {'result': checksums[Path('results.json')], 'matching_files': len(checksums), 'verified_metrics': count,
              'warm_gain': warm_gain, 'lost_regions': lost, 'passes': value['passes'], 'groups': checked}
    receipt.write_text(json.dumps(target, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(f'Verified {len(checksums)} matching files and {count} independently scored regions.')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('first', 'second', 'receipt'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify(args.first, args.second, args.receipt)
