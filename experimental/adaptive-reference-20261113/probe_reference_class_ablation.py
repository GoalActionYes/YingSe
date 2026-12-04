"""Isolate a reference class by replacing its colors with the target's class."""
from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch
from torch.nn.functional import interpolate
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor

from independent_coco import ROOT
from probe_gros_local_editor_channel import actual_png, request, serving
from probe_public_local_intent import CASES, score
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmth_development_workbench import (
    CHANNELS, CHECKPOINT, checked_json, checked_rgb, evaluate, input_cases,
    Picture, read_manifest, research13, suite_checks,
)

PUBLIC_RESULT = 'e7167168924496c359c5bb6f9012ee52419bd988dd9b50bf59ee8d04352e93df'
MODEL_MANIFEST = '81bbf1a737682aeb5e19246e87fe58b0f4f2eff79e849cc137d2cec73c59e54e'
ARCHIVED = ('film/01-from-02', 'neg/mit-2', 'skin/4-from-2', 'wall/beyond_rgb')
LUMA = np.array([.2126, .7152, .0722])


def build_segmenter():
    assets = ROOT / '.tools/scene-segformer'
    manifest = checked_json(assets / 'manifest.json', MODEL_MANIFEST)
    for entry in manifest['files']:
        if digest(assets / entry['path']) != entry['sha256']:
            raise ValueError('Changed segmentation model asset')
    processor = SegformerImageProcessor.from_pretrained(assets, local_files_only=True)
    model, info = SegformerForSemanticSegmentation.from_pretrained(
        assets, local_files_only=True, use_safetensors=True, output_loading_info=True,
    )
    if any(info.get(key) for key in ('missing_keys', 'unexpected_keys', 'mismatched_keys', 'error_msgs')):
        raise ValueError('Incomplete SegFormer restoration')
    model.eval().requires_grad_(False)

    @torch.inference_mode()
    def segment(rgb):
        height, width = rgb.shape[:2]
        working_scale = min(1., 512 / max(height, width))
        shape = (round(height * working_scale), round(width * working_scale))
        logits = model(**processor(images=rgb, return_tensors='pt')).logits
        probs = interpolate(logits, size=shape, mode='bilinear', align_corners=False).softmax(1)
        confidence, label = probs[0].max(0)
        return label.numpy().astype(np.uint8), confidence.numpy()
    return segment, model.config.id2label


def upload(server, rgb):
    encoded = BytesIO()
    Image.fromarray(rgb).save(encoded, format='PNG')
    return request(server, '/api/media', encoded.getvalue(), 'research.png')['id']


def mask_at(labels, confidence, label, shape):
    supported = (labels == label) & (confidence >= .70)
    full_size = shape[1::-1]
    mask = Image.fromarray(supported).resize(full_size, Image.Resampling.NEAREST)
    weight = Image.fromarray(np.where(supported, confidence, 0.)).resize(
        full_size, Image.Resampling.BILINEAR,
    )
    return np.asarray(mask), np.asarray(weight, dtype=np.float64)


def replace_class(reference, selected, donor):
    pixels = reference[selected]
    ranked_ref = np.argsort(pixels @ LUMA, kind='stable')
    ranked_target = donor[np.argsort(donor @ LUMA, kind='stable')]
    quantiles = (2 * np.arange(len(pixels)) + 1) * len(donor) // (2 * len(pixels))
    pixels[ranked_ref] = ranked_target[quantiles]
    changed = reference.copy()
    changed[selected] = pixels
    return changed


def compare(server, folder, target_id, target, reference, full, segment, labels, target_labels):
    tl, tc = target_labels
    rl, rc = segment(reference)
    support_target = np.bincount(tl[tc >= .70], minlength=len(labels)) / tl.size
    support_reference = np.bincount(rl[rc >= .70], minlength=len(labels)) / rl.size
    common = np.flatnonzero((support_target >= .015) & (support_reference >= .015))
    if not len(common):
        return {'same_regions': full, 'class_effect': full}, []
    full_change = full.astype(np.int16) - target
    fields = {name: np.zeros(target.shape, np.float64) for name in ('same_regions', 'class_effect')}
    rows = []
    for label in common:
        marked, alpha = mask_at(tl, tc, label, target.shape[:2])
        ref_marked, _ = mask_at(rl, rc, label, reference.shape[:2])
        modified = replace_class(reference, ref_marked, target[marked])
        path = folder / f'ablation-{label}.png'
        if np.array_equal(modified, reference):
            cf, receipt = full, save(path, full)
        else:
            cf_id = upload(server, modified)
            cf, receipt = actual_png(server, target_id, cf_id, path)
        effect = full.astype(np.int16) - cf
        fields['same_regions'] += alpha[..., None] * full_change
        fields['class_effect'] += alpha[..., None] * effect
        rows.append(dict(category=int(label), name=labels[int(label)],
                         target_support=float(support_target[label]),
                         reference_support=float(support_reference[label]),
                         output_sha256=receipt,
                         whole_effect_mae=float(np.abs(effect).mean())))
    return {name: np.rint(np.clip(target + change, 0, 255)).astype(np.uint8)
            for name, change in fields.items()}, rows


def captures(base, archives, manifest):
    prior = base / 'public-local-intent-20261205-a'
    report = checked_json(prior / 'results.json', PUBLIC_RESULT)
    cases = {}
    for name in CASES:
        receipt = report['cases'][name]['filename_sha256']
        cases[f'public/{name}'] = (
            Picture(prior / name / 'target.png', receipt['target']),
            {'match': Picture(prior / name / 'reference.png', receipt['reference'])},
            {'match': Picture(prior / name / '13-export.png', receipt['13-export'])},
        )
    old = input_cases(base, archives, manifest)
    for name in ARCHIVED:
        case = old[name]
        cases[name] = (case.target, case.references, case.history['13'])
    return cases


def run(base, output, reverse):
    started = monotonic()
    archives = {name: (base / folder, checked_json(base / folder / 'results.json', sha))
                for name, (folder, sha) in CHANNELS.items()}
    manifest = read_manifest()
    cases = captures(base, archives, manifest)
    output.mkdir()
    torch.set_num_threads(4)
    segment, labels = build_segmenter()
    receipts = {}
    with serving(research13(output / 'session')) as server:
        for tag, (target, references, prior) in sorted(cases.items(), reverse=reverse):
            if monotonic() - started > 240:
                raise TimeoutError('Machine budget exceeded')
            directory = output / tag
            directory.mkdir(parents=True)
            original = checked_rgb(target.path, target.sha256)
            target_id = upload(server, original)
            same, same_sha = actual_png(server, target_id, target_id, directory / 'same.png')
            np.testing.assert_array_equal(same, original)
            target_labels = segment(original)
            statuses = {}
            for role, reference in sorted(references.items(), reverse=reverse):
                frame = checked_rgb(reference.path, reference.sha256)
                old = checked_rgb(prior[role].path, prior[role].sha256)
                folder = directory / role
                folder.mkdir()
                full, full_sha = actual_png(server, target_id, upload(server, frame), folder / '13.png')
                results, support = compare(server, folder, target_id, original, frame, full,
                                           segment, labels, target_labels)
                hashes = {arm: save(folder / f'{arm}.png', rgb) for arm, rgb in results.items()}
                statuses[role] = dict(reference_sha256=reference.sha256, baseline_sha256=prior[role].sha256,
                                      supported_classes=support, output_sha256=hashes, fresh_sha256=full_sha,
                                      baseline_max_difference=int(np.max(np.abs(full.astype(np.int16) - old))))
            receipts[tag] = dict(same_sha256=same_sha, target_sha256=target.sha256, states=statuses)
            print(tag, {key: len(row['supported_classes']) for key, row in statuses.items()}, flush=True)
    json_to(output / 'export-receipt.json', receipts)
    reports = {}
    for tag, (target, references, prior) in sorted(cases.items()):
        original = checked_rgb(target.path, target.sha256)
        directory = output / tag
        recorded = receipts[tag]['states']
        arms = {'13': {key: checked_rgb(directory / key / '13.png', row['fresh_sha256'])
                       for key, row in recorded.items()}}
        for arm in ('same_regions', 'class_effect'):
            arms[arm] = {key: checked_rgb(directory / key / f'{arm}.png', row['output_sha256'][arm])
                         for key, row in recorded.items()}
        suite, name = tag.split('/')
        if suite == 'public':
            scores = {arm: score(name, original, roles['match']) for arm, roles in arms.items()}
            gates = {arm: {key: details[key] for key in ('effect', 'preservation')}
                     for arm, details in scores.items()}
            expected = {}
        else:
            scores, wanted = evaluate(tag, base, original, arms, manifest, archives)
            gates = {arm: {**suite_checks(suite, values),
                           **{f'{zone}/joint': row['passed'] for zone, row in values.items()}}
                     for arm, values in scores.items()}
            expected = {'expected': wanted}
        figures = {'input': {'original': original, **expected}}
        figures.update(arms)
        reports[tag] = dict(
            scores=scores, passed={arm: all(rows.values()) for arm, rows in gates.items()},
            lost={arm: sorted(key for key, ok in gates['13'].items() if ok and not rows[key])
                  for arm, rows in gates.items() if arm != '13'},
            comparison_sha256=panel(directory / 'compare.png', figures),
        )
    json_to(output / 'results.json', dict(model_manifest_sha256=MODEL_MANIFEST,
            checkpoint_sha256=CHECKPOINT, public_results_sha256=PUBLIC_RESULT,
            receipt_sha256=digest(output / 'export-receipt.json'), cases=reports))
    print(json.dumps({'wall_seconds': monotonic() - started,
                      'passes': {key: row['passed'] for key, row in reports.items()}}), flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('base', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--reverse', action='store_true')
    run(**vars(cli.parse_args()))
