"""Test a face-chroma-only condition with ordinary reference and target RGB."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image
import torch

from probe_author_face_response import TIM, sources
from probe_camera_exposure_direction import passing_checks
from probe_lamp_native_histograms import render as render_histograms
from probe_paired_style_axis_control import CONTROL, look_at
from probe_paired_style_response import REGIONS, grade, put, read_photo, selected_sources, transform
from probe_portrait_warmth_only import load, read_targets, save_json
from probe_reference_relative_cast import digest, json_from
from probe_sparks_shared_chroma import LUMA, chroma, render as compose_chroma
from probe_target_mirror_chroma import panel
from probe_warmer_author_choice import readings
from region_histogram import weighted_histogram
from segment import LABELS, SHA256, Segmenter
from spatial_render import SpatialEngine
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint


HERE = Path(__file__).resolve().parent
ARMS = ("baseline", "half", "face")
BUDGET = 240.
NEGATIVE_ROUTE = {"same":"same", "no-face-reference":"no_reference_face", "no-face-target":"no_target_face"}


def get_face(segmenter, rgb):
    probabilities, proof = segmenter.predict(rgb)
    assert proof["model_sha256"] == SHA256
    face = probabilities[..., LABELS.index("face_skin")]
    supported = int(np.count_nonzero(face >= .70))
    raw = np.clip((face-.30)/.40,0.,1.)
    weight = (raw*raw*(3.-2.*raw)).astype(np.float32)
    return weight, dict(core=supported, fraction=supported/face.size,
                        supported=supported >= max(256,.01*face.size))


def rgb_histograms(engine, reference, weights):
    ycbcr = engine.api["srgb_to_ycbcr"](engine.analysis(reference))
    whole = engine.api["batch_histogram_1D"](ycbcr)
    local = None
    if weights is not None:
        resized = np.array(Image.fromarray(weights).resize((256,256),Image.Resampling.BILINEAR))
        probability = torch.from_numpy(resized)[None,None]
        use = weighted_histogram(ycbcr.cpu(),probability).to(engine.device)
        local = torch.cat((whole[:,:1],use[:,1:]),dim=1)
        assert torch.equal(whole[:,:1],local[:,:1])
    return whole,local


def histogram_digest(channel):
    return sha256(channel.cpu().contiguous().numpy().astype("<f4").tobytes()).hexdigest()


def shade(engine, target, reference, target_mask, reference_mask):
    if np.array_equal(target,reference):
        return {name:target.copy() for name in ARMS},dict(route="same",luma_peak=0.,outside_change=0)
    keep = target_mask[1]["supported"] and reference_mask[1]["supported"]
    whole,local = rgb_histograms(engine,reference,reference_mask[0] if keep else None)
    options = {"baseline":whole} if local is None else {"baseline":whole,"conditional":local}
    outputs = render_histograms(engine,target,options)
    base = outputs["baseline"]
    half = np.rint((target.astype(np.int16)+base)*.5).astype(np.uint8)
    if local is None:
        route = "no_target_face" if not target_mask[1]["supported"] else "no_reference_face"
        return dict(baseline=base,half=half,face=base.copy()),dict(route=route,luma_peak=0.,outside_change=0)
    weight = target_mask[0][...,None]
    alternate = outputs["conditional"]
    light = base @ LUMA
    colors = chroma(base,light)*(1.-weight) + chroma(alternate,alternate@LUMA)*weight
    final,gamut = compose_chroma(colors,light)
    final[weight[...,0]==0] = base[weight[...,0]==0]
    peak = float(np.abs((final.astype(np.int32)-base) @ WEIGHTS).max()/10000)
    outside = int(np.any(final[weight[...,0]==0]!=base[weight[...,0]==0],axis=-1).sum())
    assert peak <= .5 and outside==0
    return dict(baseline=base,half=half,face=final),dict(route="face",luma_peak=peak,outside_change=outside,
           limited=gamut,y=[histogram_digest(hist[:,:1]) for hist in (whole,local)],
           chroma_movement=(.5*(local-whole).abs().sum(dim=-1))[0,1:].tolist())


def enroll(base):
    targets = {name:load(base,base,record) for name,record in read_targets(base)[0].items()}
    authors = sources(base)
    groups = {family:(tuple(targets),photos) for family,(photos,_,_) in authors.items()}
    recorded = selected_sources(base)
    for family in ("gros2","gros3","gros4"):
        for light,images in recorded[family].items():
            original = read_photo(*images["off"])
            groups[f"{family}-{light}"] = (("linus",),dict(off=original,on=transform(original,(.10,0.))))
    path = base/"warmer-author-choice-final-a"
    published = json_from(path/"results.json",TIM)
    scenes = {role:read_photo(path/"inputs"/f"warm-{role}.png",sha)
              for role,sha in published["inputs"]["references"]["warm"].items()}
    targets["scene"] = scenes["edit"]
    groups["no-face-reference"] = (("gros",),scenes)
    groups["no-face-target"] = (("scene",),{"person":authors["tim"][0]["full"]})
    groups["same"] = (("gros",),{"gros":targets["gros"]})
    return targets,authors,groups


def run(base,out):
    clock = monotonic()
    torch.set_num_threads(4)
    targets,authors,groups = enroll(base)
    engine = SpatialEngine("multiref-v1")
    segmenter = Segmenter()
    out.mkdir()
    (out/"masks").mkdir()
    bindings, mask_log = {},{}
    try:
        target_masks = {name:get_face(segmenter,rgb) for name,rgb in targets.items()}
        for name, (weight, _) in target_masks.items():
            np.save(out/"masks"/f"{name}.npy",weight,allow_pickle=False)
        for group,(names,views) in groups.items():
            ready = {role:get_face(segmenter,rgb) for role,rgb in views.items()}
            mask_log[group] = {role:row[1] for role,row in ready.items()}
            bindings[group] = {}
            for name in names:
                target = targets[name]
                target_mask = target_masks[name]
                bucket = {}
                for tag,reference in views.items():
                    images,detail = shade(engine,target,reference,target_mask,ready[tag])
                    receipts = {arm:put(out/group/name/tag/f"{arm}.png",photo) for arm,photo in images.items()}
                    if group in authors:
                        _,old,roles = authors[group]
                        previous = old["13"]["outputs"][f"portrait-{name}" if group=="tim" else name][roles[int(tag=="full")]]
                        assert receipts["baseline"] == previous["output"]
                    if group=="no-face-reference":
                        old = json_from(base/"warmer-author-choice-final-a/results.json",TIM)["receipts"]
                        assert receipts["baseline"] == old["13"]["outputs"]["warm-gros"][tag]["output"]
                    if group=="same":
                        np.testing.assert_array_equal(images["face"],target)
                    bucket[tag] = dict(files=receipts,metadata=detail)
                bindings[group][name] = dict(views=bucket,target_mask=target_mask[1])
    finally:
        segmenter.close()
    save_json(out/"exports.json",bindings)
    scored = score(out,bindings,targets,groups,make_boards=True)
    report = dict(results=scored,face_masks=mask_log,baseline_model=engine.checkpoint_sha,model=SHA256,
                  protocol=digest(HERE/"face-conditioned-chroma-protocol.md"),code=digest(Path(__file__)),
                  exports=digest(out/"exports.json"))
    if monotonic()-clock > BUDGET:
        raise TimeoutError("Exceeded preregistered photo budget")
    save_json(out/"results.json",report)
    print(scored["verdict"],flush=True)


def score(out,bindings,targets,groups,make_boards=False):
    bounds = json_from(BOUNDS,REGIONS)
    author,controlled,negatives = {},{},{}
    for group,cases in bindings.items():
        if group in ("tim","mairi"):
            author[group] = {}
        for name,row in cases.items():
            target = targets[name]
            views = {role:{arm:read_photo(out/group/name/role/f"{arm}.png",sha) for arm,sha in row["files"].items()}
                     for role,row in row["views"].items()}
            if group in ("tim","mairi"):
                zones = ("cheek_left","cheek_right","screen_left","screen_right") if name=="gros" else ("cheek",)
                measures = {}
                for arm in ARMS:
                    measures[arm] = {}
                    for zone in zones:
                        a,b,ref = (crop(photo,name,zone,bounds) for photo in (views["base"][arm],views["full"][arm],target))
                        point = readings(a,b,ref)
                        if zone.startswith("screen"):
                            others = [crop(views[role]["baseline"],name,zone,bounds) for role in ("base","full")]
                            point["from_baseline"] = max(float(np.abs(pic.astype(np.int32)-old).mean())
                                                        for pic,old in zip((a,b),others,strict=True))
                        measures[arm][zone] = point
                author[group][name] = measures
                tiles = {"source":groups[group][1],"target":{"original":target},"base":views["base"],"full":views["full"]}
                folder = out/"comparison"
                if make_boards:
                    folder.mkdir(exist_ok=True)
                    panel(folder/f"{group}-{name}.png",tiles)
                continue
            if group in ("same","no-face-reference","no-face-target"):
                negatives[group] = {role:dict(equal=np.array_equal(pics["baseline"],pics["face"]),
                                               route=row["views"][role]["metadata"]["route"]) for role,pics in views.items()}
                continue
            family,light = group.rsplit("-",1)
            controlled.setdefault(family,{})[light] = views
    truths = {role:grade(targets["linus"],CONTROL["gros"][role]) for role in ("off","on")}
    protected = np.load(out/"masks/linus.npy",allow_pickle=False)==0
    lower_bounds = {}
    regions = {}
    for family,lights in controlled.items():
        regions[family] = {}
        lower_bounds[family] = {}
        for light,cases in lights.items():
            lower_bounds[family][light] = {}
            for role,photos in cases.items():
                diff = photos["baseline"].astype(np.int32)-truths[role]
                light_delta = np.abs(diff @ WEIGHTS)/10000
                fixed = np.abs(diff[protected]).sum()
                movable = np.maximum(light_delta[~protected]-.5,0.).sum()/max(LUMA)
                lower_bounds[family][light][role] = float((fixed+movable)/diff.size)
        for arm in ARMS:
            states = {name:{role:pics[arm] for role,pics in group.items()} for name,group in lights.items()}
            regions[family][arm] = {zone:look_at(states,truths,targets["linus"],"linus",zone,bounds)
                                    for zone in ("whole","cheek")}
    passed_groups = {arm:[family for family,variants in regions.items() if all(zone["passed"] for zone in variants[arm].values())]
                     for arm in ARMS}
    counts = {arm:len(families) for arm,families in passed_groups.items()}
    positives = {}
    for family,report in author.items():
        positives[family] = {}
        for name,rows in report.items():
            signals = {}
            for zone,m in rows["face"].items():
                if zone.startswith("screen"):
                    passed = m["from_baseline"] <= .25
                else:
                    baseline = rows["baseline"][zone].get("log_rb_delta",0.)
                    value = m.get("log_rb_delta",0.)
                    passed = m["evidence"] and value > 0 and (family!="mairi" or value>=.75*max(0.,baseline))
                signals[zone] = passed
            positives[family][name] = signals
    losses = {family: sorted(passing_checks({"zones":variants["baseline"]})-
                             passing_checks({"zones":variants["face"]})) for family,variants in regions.items()}
    no_regression = not any(losses.values())
    basic_cases_ok = all(m["equal"] and m["route"]==NEGATIVE_ROUTE[name]
                         for name,batch in negatives.items() for m in batch.values())
    serious = []
    for family,variants in regions.items():
        for zone,b in variants["baseline"].items():
            after = variants["face"][zone]
            for light,record in b["cases"].items():
                for role, endpoint in record["ends"].items():
                    old = endpoint["rgb"]
                    new = after["cases"][light]["ends"][role]["rgb"]
                    if new > old+5. and new>1.25*old:
                        serious.append([family,zone,light,role])
    authored_ok = all(ok for family in positives.values() for target in family.values() for ok in target.values())
    gains = sorted(set(passed_groups["face"])-set(passed_groups["baseline"])-set(passed_groups["half"]))
    verdict = dict(positives=positives,counts=counts,newly_passing=gains,no_regression=no_regression,losses=losses,
                   negatives=basic_cases_ok,severe=serious,advance=bool(authored_ok and basic_cases_ok and no_regression and not serious and gains))
    return dict(author=author,controlled=regions,lower_bounds=lower_bounds,negatives=negatives,verdict=verdict)


def audit(base,first,second):
    checksums = fingerprint(first)
    assert checksums==fingerprint(second)
    data = json.loads((first/"results.json").read_bytes())
    assert data["code"]==digest(Path(__file__))
    assert data["protocol"]==digest(HERE/"face-conditioned-chroma-protocol.md")
    targets,_,groups = enroll(base)
    bindings = json_from(first/"exports.json",data["exports"])
    # JSON stores gate identifiers as arrays, while passing_checks uses tuples.
    assert json.loads(json.dumps(score(first,bindings,targets,groups)))==data["results"]
    verified = 0
    for group,assigned in bindings.items():
        for name,row in assigned.items():
            for tag,ledger in row["views"].items():
                a,b = (read_photo(first/group/name/tag/f"{arm}.png",ledger["files"][arm]) for arm in ("baseline","face"))
                delta = b.astype(np.float64)-a
                measured = np.einsum("...i,i->...",delta,np.array([.2126,.7152,.0722]))
                np.testing.assert_allclose(np.abs(measured).max(),ledger["metadata"]["luma_peak"],atol=1e-10,rtol=0)
                p = np.load(first/"masks"/f"{name}.npy",allow_pickle=False)
                assert np.array_equal(a[p==0],b[p==0])
                hashes = ledger["metadata"].get("y")
                if hashes is not None:
                    assert len(hashes)==2 and hashes[0]==hashes[1]
                verified+=1
    print(dict(identical=len(checksums),pixel_luma_verifications=verified,verdict=data["results"]["verdict"]),flush=True)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--repeat",type=Path)
    args = parser.parse_args()
    if args.repeat:
        audit(args.base,args.out,args.repeat)
    else:
        run(args.base,args.out)
