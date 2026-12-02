"""Recompute option decisions and workbench scores from saved full-size outputs."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_global_warm_light_look_overlap import ROLES, cohorts
from probe_openstill_look_intake import apply_table, read_tables
from probe_shared_warm_look_shading_bend import FORMATS, MATCHED, measure
from probe_target_mirror_chroma import checked_json, digest, json_to
from probe_vision_warmth_intent import EXPORTS, INPUTS, photo
from probe_warmth_development_workbench import read_export
from spatial_render import finish_spatial
from verify_cross_source_output_direction import files


def decision(logit_rows):
    choices = []
    for row in logit_rows:
        assert set(row) == {'off', 'on'} and np.isfinite(list(row.values())).all()
        if row['off'] == row['on']:
            return 'fallback'
        choices.append(max(row, key=row.get))
    return choices[0] if choices[0] == choices[1] else 'fallback'


def verify(base, pack, first, second, receipt):
    hashes = files(first)
    if hashes != files(second):
        raise ValueError('Vision runs produced different results')
    one = checked_json(first / 'results.json', hashes[Path('results.json')])
    archive = base / 'shared-warm-look-shading-bend-a'
    original_exports = checked_json(archive / 'exports.json', EXPORTS)
    inputs = checked_json(archive / 'inputs.json', INPUTS)
    fixtures = cohorts(base)
    tables, entries, _ = read_tables(pack)
    assert one['recipe'] == entries['golden-hour']
    by_source = {}
    compared = 0
    for family, (_, _, target, zones, _) in fixtures.items():
        target_hash = inputs[family]['target']['input']
        np.testing.assert_array_equal(target, photo(archive / 'inputs' / family / 'target.png', target_hash))
        expected = apply_table(target, tables['golden-hour'])
        by_source[family] = {}
        for encoding in FORMATS:
            key = f'{family}/{encoding}'
            row = one['results'][family][encoding]
            folder = first / key
            saved = checked_json(folder / 'decisions.json', hashes[Path(key) / 'decisions.json'])
            assert saved == row['decisions']
            assert row['identity'] == {'action': 'off', 'identity': True, 'orders': []}
            assert digest(folder / 'comparison.png') == row['board']
            matrices = {'candidate': {}, '13': {}, 'half': {}}
            labels = {}
            for role in ROLES:
                option = saved[role]
                assert len(option['orders']) == 2 and not option['identity']
                reference_id = inputs[family][encoding][role]['input']
                assert reference_id == option['reference']
                ref_path = archive / 'inputs' / family / encoding / f'{role}.{encoding}'
                assert reference_id == digest(ref_path)
                baseline = original_exports['outputs'][key][role]
                assert baseline['reference'] == reference_id
                frame = read_export(archive / '13' / 'cases' / key / f'{role}.png', baseline['output'], target.shape)
                actual = read_export(folder / f'{role}.png', option['png'], target.shape)
                label = decision(option['orders'])
                assert label == option['action']
                np.testing.assert_allclose(option['margins'], [x['on'] - x['off'] for x in option['orders']], atol=0)
                correct_output = {'on': expected, 'off': target, 'fallback': frame}[label]
                np.testing.assert_array_equal(actual, correct_output)
                matrices['candidate'][role], matrices['13'][role] = actual, frame
                matrices['half'][role] = finish_spatial(target, frame, .5)
                labels[role] = label
                compared += 1
            expected_count = sum(value == role.rsplit('-', 1)[-1] for role, value in labels.items())
            assert row['correct'] == expected_count
            scores = {arm: measure(target, expected, frames, zones) for arm, frames in matrices.items()}
            assert row['scores'] == scores
            by_source[family][encoding] = {'labels': labels, 'correct': expected_count,
                                            'passed': {arm: value['exact_gate'] for arm, value in scores.items()}}
    matched = [by_source[family][encoding] for family in MATCHED for encoding in FORMATS]
    passed = all(row['correct'] == 4 and row['passed']['candidate'] for row in matched)
    assert passed == one['passed']
    json_to(receipt, {'identical_files': len(hashes), 'checked_decisions_and_exports': compared,
                      'source_result': hashes[Path('results.json')], 'summary': by_source, 'passed': passed})
    print(f'Verified {len(hashes)} files and {compared} decisions, render choices and workbench scores.')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    for argument in ('base', 'pack', 'first', 'second', 'receipt'):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    verify(args.base, args.pack, args.first, args.second, args.receipt)
