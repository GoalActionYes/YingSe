"""Compare forced and partial palette transport on ordinary image pairs."""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree
import torch

from probe_global_warm_light_look_overlap import LIGHTS, cohorts, score
from probe_gros_local_editor_channel import serving
from probe_openstill_look_intake import apply_table, read_tables
from probe_paired_wall_warmth_coordinate import lab, rgb_from_lab
from probe_target_mirror_chroma import STRENGTH, digest, json_to, panel, save
from probe_warmth_development_workbench import (
    Case, Picture, export_cases, read_export, record_routes, research13,
)


LOOKS = ("golden-hour", "cooler", "lift-shadows")
MODES = ("full", "partial")
STATES = ("off", *LOOKS)
ROLES = tuple(f"{lamp}-{state}" for lamp in LIGHTS for state in STATES)
CELL = 10.
PALETTE_LIMIT = 96
EDGE = 17
REJECT_COST = 162.
BUDGET_SECONDS = 300


def palette(image):
    h, w = image.shape[:2]
    scale = min(256/max(h,w), 1.)
    small = cv2.resize(image, (max(1,round(w*scale)),max(1,round(h*scale))), interpolation=cv2.INTER_AREA)
    values = lab(small.reshape(-1,3))
    _, indices, counts = np.unique(np.floor(values/CELL).astype(np.int16), axis=0,
                                   return_inverse=True, return_counts=True)
    sums = np.stack([np.bincount(indices, weights=values[:,i]) for i in range(3)], axis=1)
    means = sums / counts[:,None]
    largest = np.argsort(-counts,kind="stable")[:PALETTE_LIMIT]
    centers = means[largest]
    if len(largest) < len(means):
        groups = cKDTree(centers).query(means)[1]
        counts = np.bincount(groups, weights=counts, minlength=len(centers))
        centers = np.stack([np.bincount(groups,weights=x,minlength=len(centers)) for x in sums.T],axis=1)
        centers /= counts[:,None]
    else:
        counts = counts[largest]
    return centers, counts/counts.sum()


def plan(centers, a, donors, b, partial):
    shift = donors[None,:,:]-centers[:,None,:]
    cost = np.sum(shift**2,axis=-1)
    real_rows, real_cols = cost.shape
    if partial:
        extended = np.full((real_rows+1,real_cols+1),REJECT_COST)
        extended[:-1,:-1] = cost
        extended[-1,-1] = 0.
        cost = extended
        a = np.append(a,1.)
        b = np.append(b,1.)
    rows, cols = cost.shape
    r = np.repeat(np.arange(rows),cols)
    c = np.tile(np.arange(cols),rows)
    constraints = coo_matrix(
        (np.ones(2*cost.size),(np.concatenate((r,rows+c)),np.tile(np.arange(cost.size),2))),
        shape=(rows+cols,cost.size),
    ).tocsr()
    demand = np.concatenate((a,b))
    answer = linprog(cost.ravel(), A_eq=constraints, b_eq=demand, bounds=(0,None),
                     method="highs", options={"time_limit":4.})
    if not answer.success or np.max(np.abs(constraints@answer.x-demand))>1e-7 or answer.x.min() < -1e-9:
        raise ValueError(f"Palette transport violated its mass constraints: {answer.message}")
    real = answer.x.reshape(cost.shape)[:real_rows,:real_cols]
    weights = a[:real_rows]
    return np.sum(real[...,None]*shift,axis=1)/weights[:,None], float(real.sum())


def model_table(centers, delta):
    rgb_axis = np.linspace(0,255,EDGE)
    rgb = np.stack(np.meshgrid(rgb_axis,rgb_axis,rgb_axis,indexing="ij")[::-1],axis=-1)
    coords = lab(rgb.reshape(-1,3))
    count = min(4,len(centers))
    distance,index = cKDTree(centers).query(coords,k=list(range(1,count+1)))
    factor = -.5*(distance/CELL)**2
    weight = np.exp(factor-factor.max(axis=1,keepdims=True))
    shifts = (delta[index]*weight[...,None]).sum(axis=1)/weight.sum(axis=1,keepdims=True)
    value = rgb_from_lab(coords+shifts).reshape(EDGE,EDGE,EDGE,3)
    return value.clip(0,255)/255, float(((value<0)|(value>255)).any(axis=-1).mean())


def match(image, reference, target_palette, donor_palette, partial):
    if np.array_equal(image,reference):
        return image.copy(), dict(mass=1., clipped_cube_fraction=0., identical=True)
    centers,a = target_palette
    donors,b = donor_palette
    delta, mass = plan(centers,a,donors,b,partial)
    lut, clipping = model_table(centers,delta)
    return apply_table(image,lut), dict(mass=mass, clipped_cube_fraction=clipping, identical=False)


def controls():
    centers = np.array([[50.,0.,0.],[50.,4.,0.]])
    weights = np.array([.4,.6])
    for partial in (False,True):
        displacement, mass = plan(centers,weights,centers,weights,partial)
        if not np.allclose(displacement,0) or not np.isclose(mass,1):
            raise ValueError("Same palette must preserve the colors")
    displacement, mass = plan(centers,weights,centers+np.array([50.,0.,0.]),weights,True)
    if mass != 0 or np.any(displacement!=0):
        raise ValueError("Distant colors must go to the unmatched bins")


def prepare(fixtures, tables, out):
    cases, native = {}, {}
    for family,(refs,_,target,_,_) in fixtures.items():
        folder = out/"source"/family
        folder.mkdir(parents=True)
        path = folder/"target.png"
        original = Picture(path,save(path,target))
        references = {f"{lamp}-{state}": refs[lamp] if state=="off" else apply_table(refs[lamp],tables[state])
                      for lamp in LIGHTS for state in STATES}
        pictures = {}
        for role,image in references.items():
            path = folder/f"{role}.png"
            pictures[role] = Picture(path,save(path,image))
        native[family] = references
        cases[family] = Case(original,pictures,{})
    return cases,native


def prediction(fixtures, inputs, out):
    proof = {}
    for family,(refs,_,target,_,_) in fixtures.items():
        receipts = {mode:{} for mode in MODES}
        originals = palette(target)
        for mode in MODES:
            folder = out/mode/family
            folder.mkdir(parents=True)
            identity, _ = match(target,target,originals,originals,mode=="partial")
            if not np.array_equal(identity,target):
                raise ValueError("Equal-image guard failed")
            receipts[mode]["self"] = save(folder/"self.png",identity)
        for role,reference in inputs[family].items():
            colors = palette(reference)
            for mode in MODES:
                path = out/mode/family/f"{role}.png"
                image, stats = match(target,reference,originals,colors,mode=="partial")
                receipts[mode][role] = dict(stats,sha256=save(path,image))
        proof[family] = receipts
        print("palette",family,flush=True)
    return proof


def grade(original, expected, frames, areas):
    stats = score(original,expected,frames,areas)
    passed = all(row["passed"] and all(read["on_matches_authored_mae"]<=3 for read in row["lights"].values())
                 for row in stats.values())
    return dict(passed=passed,areas=stats)


def evaluate(fixtures,tables,out,basis,receipts):
    picked = {}
    for family,(_,_,original,areas,ids) in fixtures.items():
        baseline = {role: read_export(out/"13/cases"/family/f"{role}.png",
                                      basis["outputs"][family][role]["output"],original.shape) for role in ROLES}
        self_hash = basis["identities"][basis["targets"][family]]
        self_image = read_export(out/"13"/f"identity-{basis['targets'][family]}.png",self_hash,original.shape)
        if not np.array_equal(self_image,original):
            raise ValueError("13 changed same-image pixels")
        images = {"13":baseline}
        images["half"] = {role: np.rint((original.astype(np.float32)+value)/2).astype(np.uint8)
                          for role,value in baseline.items()}
        scale_path = out/"half"/family
        scale_path.mkdir(parents=True)
        for role,image in images["half"].items():
            save(scale_path/f"{role}.png",image)
        for mode in MODES:
            images[mode] = {role: read_export(out/mode/family/f"{role}.png",
                                               receipts[family][mode][role]["sha256"],original.shape)
                            for role in ROLES}
        quality = {}
        for look in LOOKS:
            expected = apply_table(original,tables[look])
            arms = {}
            for mode,states in images.items():
                frames = {f"{lamp}-{state}":states[f"{lamp}-{look if state=='on' else state}"]
                          for lamp in LIGHTS for state in ("off","on")}
                arms[mode] = grade(original,expected,frames,areas)
            board = panel(out/f"{family}-{look}.png",{
                "target":{"original":original,"expected":expected},
                **{arm: {f"{lamp}-{key}":frames[f"{lamp}-{look if key=='on' else key}"]
                         for lamp in LIGHTS for key in ("off","on")} for arm,frames in images.items()},
            })
            quality[look] = dict(arms=arms,board=board)
        picked[family] = dict(source=ids,looks=quality)
    return picked


def run(base,source,out):
    start = monotonic()
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    if STRENGTH != .8:
        raise ValueError("Use existing 80 percent output")
    controls()
    fixtures = cohorts(base)
    tables,records,_ = read_tables(source)
    out.mkdir()
    cases,images = prepare(fixtures,tables,out)
    prediction_receipts = prediction(fixtures,images,out)
    json_to(out/"palette.json",prediction_receipts)
    folder = out/"13"
    folder.mkdir()
    with serving(research13(folder/"session")) as server:
        basis = export_cases(server,folder,cases)
        record_routes(folder/"session",basis)
    json_to(out/"exports.json",basis)
    quality = evaluate(fixtures,tables,out,basis,prediction_receipts)
    if monotonic()-start>BUDGET_SECONDS:
        raise TimeoutError("Exceeded per-run machine budget")
    script = Path(__file__)
    json_to(out/"results.json",dict(
        quality=quality,looks={name:records[name] for name in LOOKS},
        receipts={name:digest(out/f"{name}.json") for name in ("palette","exports")},
        script_sha256=digest(script),protocol_sha256=digest(script.with_name("partial-palette-transport-protocol.md")),
    ))
    print(f"Elapsed: {monotonic()-start:.2f} seconds")


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    for parameter in ("base","source","out"):
        parser.add_argument(parameter,type=Path)
    args=parser.parse_args()
    run(args.base.absolute(),args.source.absolute(),args.out.absolute())
