"""Compare point-color transfer and co-located pairwise color relations."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import splu
import torch

from dense_anchors import guided_upsample
from probe_partial_semantic_color import AnchorRenderer, BASELINE, BASELINE_EXPORTS, GRID, archive_baseline, confidence
from probe_playraw_flash_room_workbench import added_endpoints
from probe_target_mirror_chroma import save
from probe_warmth_development_workbench import (
    CASE_COUNTS, CHANNELS, STRENGTH, checked_json, checked_rgb, digest, input_cases,
    json_to, read_export, read_manifest, score_cases,
)

ARMS = ("point", "relations", "matched-strength")
BUDGET_SECONDS = 240
ANCHOR_PENALTY = .40
EDGE_WEIGHT = .50
RADIUS = 2


def grid_edges(shape):
    indices = np.arange(np.prod(shape)).reshape(shape)
    first = np.concatenate((indices[:, :-1].ravel(), indices[:-1].ravel()))
    second = np.concatenate((indices[:, 1:].ravel(), indices[1:].ravel()))
    return first, second


def graph(weights, donors, shape):
    first, second = grid_edges(shape)
    shared = np.minimum(weights[first], weights[second])
    reference_coords = np.column_stack(np.unravel_index(donors, shape))
    distance = np.abs(reference_coords[first] - reference_coords[second]).max(axis=1)
    usable = (distance > 0) & (distance <= RADIUS) & (shared > 0)
    endpoints = np.column_stack((first[usable], second[usable])).ravel()
    count = int(usable.sum())
    row = np.repeat(np.arange(count), 2)
    signs = np.tile([-1., 1.], count)
    incidence = csr_matrix((signs, (row, endpoints)), shape=(count, len(weights)))
    laplacian = incidence.T @ diags(EDGE_WEIGHT * shared[usable], shape=(count, count)) @ incidence
    return laplacian, count, int(np.count_nonzero(shared))


def solve_fields(raw, weights, laplacian):
    matrix = (diags(weights + ANCHOR_PENALTY) + laplacian).tocsc()
    solve = splu(matrix).solve
    point_rhs = raw * weights[:, None]
    edge_rhs = laplacian @ raw
    return solve(point_rhs), solve(point_rhs + edge_rhs)


def rms(values):
    return float(np.sqrt(np.square(values).mean()))


def matched_strength(original, baseline, candidate):
    proposed = rms(np.subtract(candidate, original, dtype=np.float64))
    delta = np.subtract(baseline, original, dtype=np.float64)
    existing = rms(delta)
    gain = min(proposed / existing, 1.) if existing else 0.
    rendered = np.rint(original + gain * delta).astype(np.uint8)
    measured = rms(np.subtract(rendered, original, dtype=np.float64))
    return rendered, dict(proposed=proposed, existing=existing, measured=measured,
                          factor=gain, equal_amplitude_unavailable=proposed > existing)


class RelationRenderer(AnchorRenderer):
    @torch.inference_mode()
    def render(self, target, original, reference, style, baseline):
        if np.array_equal(original, style):
            return {arm: original.copy() for arm in ARMS}, dict(identity=True)
        target_feature, target_mean = self.describe_image(target, original)
        reference_feature, reference_mean = self.describe_image(reference, style)
        similarity = target_feature @ reference_feature.T
        nearest = similarity.argmax(axis=1)
        weights = confidence(similarity, nearest).astype(np.float64)
        laplacian, edges, supported_edges = graph(weights, nearest, GRID)
        raw = reference_mean.cpu().numpy()[nearest].astype(np.float64) - target_mean.cpu().numpy()
        point, relative = solve_fields(raw, weights, laplacian)

        device = self.model.device
        base = torch.from_numpy(original.copy()).to(device).permute(2, 0, 1)[None].float() / 255
        outputs = {}
        for name, field in (("point", point), ("relations", relative)):
            offset = torch.as_tensor(field.T.reshape(1, 3, *GRID), dtype=base.dtype, device=device)
            pixels = (base + STRENGTH * guided_upsample(base, offset)).clamp(0, 1)
            outputs[name] = torch.round(pixels[0].permute(1, 2, 0) * 255).to(torch.uint8).cpu().numpy()

        outputs["matched-strength"], strength = matched_strength(original, baseline, outputs["relations"])
        analytical_drift = ((point-relative)*(weights+ANCHOR_PENALTY)[:, None]).sum(axis=0)
        if abs(analytical_drift).max() > 1e-8:
            raise ValueError("The relation term moved the fixed weighted mean before synthesis")
        diagnostics = dict(
            matched_patches=int(np.count_nonzero(weights)), nonzero_weight=float(weights.mean()),
            supported_target_edges=supported_edges, paired_edges=edges,
            average_abs_edge_rhs_rgb8=float(np.abs(laplacian @ raw).mean()*255),
            anchored_weighted_mean_error=float(np.abs(analytical_drift).max()),
            relation_vs_point_mae=float(np.abs(np.subtract(outputs["relations"], outputs["point"],
                                                           dtype=np.int16)).mean()),
            matched_strength=strength,
            endpoints={name: added_endpoints(original, output) for name, output in outputs.items()},
        )
        return outputs, diagnostics


def check_small_graph():
    shape = (2, 2)
    unit = np.ones(4)
    raw = np.arange(12).reshape(4, 3) / 18
    laplacian, edges, count = graph(unit, np.arange(4), shape)
    if (edges, count) != (4, 4):
        raise ValueError("Unexpected grid neighborhood")
    first, second = solve_fields(raw, unit, laplacian)
    if np.allclose(first, second):
        raise ValueError("Nonzero reference relationships did not reach the graph output")
    _, shifted = solve_fields(raw + .1, unit, laplacian)
    if not np.allclose(shifted - second, .1 / (1 + ANCHOR_PENALTY)):
        raise ValueError("A common offset leaked into the relation term")
    unsupported, _, _ = graph(unit*0, np.arange(4), shape)
    if np.any(solve_fields(raw, unit*0, unsupported)):
        raise ValueError("Missing correspondence does not preserve input")


def run(base, out):
    began = monotonic()
    check_small_graph()
    torch.set_num_threads(4)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    if STRENGTH != .8:
        raise ValueError("Unexpected strength")

    archives = {suite: (base/folder, checked_json(base/folder/"results.json", identity))
                for suite,(folder,identity) in CHANNELS.items()}
    manifest = read_manifest()
    cases = input_cases(base, archives, manifest)
    renderer = RelationRenderer()
    out.mkdir()
    receipts = {"13": archive_baseline(base, out, cases)}
    for arm in ARMS:
        receipts[arm] = dict(targets={tag: case.target.sha256 for tag, case in cases.items()},
                             identities={}, outputs={})

    diagnostics = {}
    for tag, case in cases.items():
        if monotonic()-began > BUDGET_SECONDS:
            raise TimeoutError("Exceeded the frozen budget before scoring")
        original = checked_rgb(case.target.path, case.target.sha256)
        identity = case.target.sha256
        for arm in ARMS:
            (out/arm/"cases"/tag).mkdir(parents=True)
            receipts[arm]["outputs"][tag] = {}
        if identity not in receipts["point"]["identities"]:
            same, _ = renderer.render(case.target, original, case.target, original, original)
            for arm in ARMS:
                receipts[arm]["identities"][identity] = save(out/arm/f"identity-{identity}.png", same[arm])
        diagnostics[tag] = {}
        for role, member in case.references.items():
            original_grade = read_export(out/"13"/"cases"/tag/f"{role}.png",
                                         receipts["13"]["outputs"][tag][role]["output"], original.shape)
            ref = checked_rgb(member.path, member.sha256)
            results, diagnostics[tag][role] = renderer.render(case.target, original, member, ref, original_grade)
            for arm, frame in results.items():
                dest = out/arm/"cases"/tag/f"{role}.png"
                receipts[arm]["outputs"][tag][role] = dict(reference=member.sha256, output=save(dest, frame),
                                                           shape=list(frame.shape))
        print(tag, flush=True)
    json_to(out/"exports.json", dict(renders=receipts, relationships=diagnostics))
    scored, changes = score_cases(base, out, cases, archives, manifest, receipts)
    passing = {arm: {tag for tag,row in scored.items() if row["passes"][arm]} for arm in receipts}
    complete = {arm: {suite:sum(case.startswith(suite+"/") for case in rows) for suite in CASE_COUNTS}
                for arm,rows in passing.items()}
    won = passing["relations"]
    beats_controls = all(any(tag.startswith(suite+"/") for tag in won - passing[arm])
                         for arm in ("point", "matched-strength") for suite in ("wall", "skin"))
    loses_film = any(row["lost"] for tag,row in changes["relations"].items() if tag.startswith("film/"))
    advances = bool(beats_controls and not loses_film and all(complete["relations"][suite] for suite in ("film","neg")))
    if monotonic()-began > BUDGET_SECONDS:
        raise TimeoutError("Exceeded budget with final scoring")
    code = Path(__file__)
    json_to(out/"results.json", dict(
        base_receipt=BASELINE_EXPORTS, model=renderer.model.provenance, source_sha256=digest(code),
        protocol_sha256=digest(code.with_name("paired-patch-color-relations-protocol.md")),
        output_receipt=digest(out/"exports.json"), complete=complete, scoring=scored, changes=changes,
        beats_controls=beats_controls, loses_film=loses_film, advances=advances,
    ))
    print(complete, "advance:", advances, flush=True)
    print(f"Elapsed {monotonic()-began:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
