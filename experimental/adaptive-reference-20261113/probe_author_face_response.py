"""Measure face and non-face components of two real author preview revisions."""

from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from PIL import Image, ImageDraw
import torch

from probe_gros_local_editor_channel import serving
from probe_paired_style_response import REGIONS, put, read_photo
from probe_portrait_published_edits import diagnose_alignment
from probe_portrait_warmth_only import WHITE, load, read_targets, save_json
from probe_reference_relative_cast import digest, json_from
from probe_target_mirror_chroma import panel
from probe_warmer_author_choice import VERSIONS, readings
from probe_warmth_development_workbench import Case, Picture, export_cases, read_export, record_routes
from verify_clemons_frontal_warmth import BOUNDS, WEIGHTS, crop, fingerprint, linear_rgb


TIM = "f38bcf509c5d41d0f9d6aba19ed4ff636cc78ed9cc932793341b83a7e2fa3af2"
HERE = Path(__file__).resolve().parent
ARMS = ("base", "full", "face", "outside")
FACES = {
    "tim": ((.485,.205),(.626,.167),(.728,.171),(.770,.235),(.765,.320),(.738,.370),
            (.674,.445),(.588,.479),(.496,.469),(.423,.411),(.393,.339),(.414,.281),(.448,.226)),
    "mairi": ((.335,.205),(.408,.174),(.486,.178),(.548,.212),(.587,.285),(.589,.346),
              (.550,.423),(.505,.468),(.437,.467),(.388,.428),(.349,.382),(.331,.300)),
}
BOXES = {
    "tim": {"cheek_left": (.419,.329,.469,.361), "cheek_right": (.630,.355,.683,.386),
            "forehead": (.565,.210,.642,.235), "clothing": (.635,.670,.705,.721),
            "background": (.180,.260,.255,.360)},
    "mairi": {"cheek_left": (.372,.315,.410,.348), "cheek_right": (.527,.317,.560,.351),
              "forehead": (.393,.212,.444,.228), "clothing": (.780,.564,.850,.627),
              "background": (.722,.235,.803,.342)},
}
SHIFTS = ((0,0),(-2,0),(2,0),(0,-2),(0,2))


def bounds_of(image, box, shift=(0,0)):
    height, width = image.shape[:2]
    x0, y0, x1, y1 = [round(p*d)+s for p,d,s in zip(box,(width,height,width,height),shift*2,strict=True)]
    return (slice(y0,y1),slice(x0,x1))


def split(first, second, face):
    height, width = first.shape[:2]
    area = np.zeros((height,width), dtype=np.uint8)
    points = np.rint(np.asarray(face)*[width,height]).astype(np.int32)
    cv2.fillPoly(area,[points],1)
    feather = max(1, round(.015*min(width,height)))
    weight = np.minimum(cv2.distanceTransform(area,cv2.DIST_L2,5)/feather,1.)
    original, altered = (f.astype(np.int16) for f in (first,second))
    difference = altered-original
    component = np.rint(difference*weight[...,None]).astype(np.int16)
    face_rgb, outside_rgb = (original+component,altered-component)
    assert face_rgb.min() >= 0 and face_rgb.max() <= 255 and outside_rgb.min() >= 0 and outside_rgb.max() <= 255
    np.testing.assert_array_equal(face_rgb+outside_rgb,original+altered)
    return weight, face_rgb.astype(np.uint8), outside_rgb.astype(np.uint8)


def sources(base):
    tim = base/"warmer-author-choice-final-a"
    tim_receipt = json_from(tim/"results.json",TIM)
    mairi = base/"portrait-white-balance-choice-a"
    mairi_receipt = json_from(mairi/"exports.json",WHITE)
    albums = [(tim,tim_receipt["receipts"],tim_receipt["inputs"]["references"]["portrait"],("complex","simple")),
              (mairi,mairi_receipt,
               {name:mairi_receipt["13"]["outputs"]["gros"][name]["reference"] for name in ("window","wall")},
               ("window","wall"))]
    material = {}
    for key, (root, refs, items, names) in zip(("tim","mairi"), albums, strict=True):
        established = [f"portrait-{n}" for n in names] if key == "tim" else names
        photos = {arm:read_photo(root/"inputs"/f"{path}.png",items[role])
                  for arm,path,role in zip(("base","full"), established,names,strict=True)}
        material[key] = (photos,refs,names)
    return material


def observe_source(photos, name, weight):
    base, full = (photos[arm] for arm in ("base","full"))
    alignment = diagnose_alignment(base,full)
    if (not alignment["same_coordinates"] or max(map(abs,alignment["shift"])) > 2.
            or alignment["phase_response"] < .10):
        raise ValueError(f"Author source did not reproduce the alignment gate: {name}")
    values = {"whole": readings(base,full)}
    for zone, box in BOXES[name].items():
        values[zone] = {}
        for shift in SHIFTS:
            roi = bounds_of(base,box,shift)
            selected = weight[roi]
            if zone in ("clothing","background"):
                assert not np.any(selected)
            else:
                assert selected.min() >= .98
            values[zone][f"{shift[0]},{shift[1]}"] = readings(base[roi],full[roi])
    total_variation = np.abs(full.astype(np.int16)-base).sum()
    face_diff = photos["face"].astype(np.int16)-base
    other_diff = photos["outside"].astype(np.int16)-base
    face_variation = np.abs(face_diff).sum()
    return dict(source=values, alignment=alignment, inside_area=float((weight>0).mean()), full_inside_area=float((weight==1).mean()),
                face_rgb_share=float(face_variation/total_variation),
                face_changed_fraction=float(np.any(face_diff,axis=-1).mean()),
                outside_changed_fraction=float(np.any(other_diff,axis=-1).mean()),
                absolute_rgb_code_delta=dict(face=int(face_variation),outside=int(total_variation-face_variation)))


def source_annotation(path, rgb, name):
    image = Image.fromarray(rgb)
    pen = ImageDraw.Draw(image)
    h, w = rgb.shape[:2]
    shape = [tuple(map(int,point)) for point in np.rint(np.array(FACES[name])*[w,h])]
    pen.line((*shape,shape[0]),fill="#3bfbc2",width=4)
    for zone, box in BOXES[name].items():
        y,x = bounds_of(rgb,box)
        pen.rectangle((x.start,y.start,x.stop,y.stop),outline="#fbcc48",width=4)
        pen.text((x.start,y.start-14),zone,fill="#fff8da")
    image.thumbnail((660,780))
    return put(path,np.asarray(image))


def factorial(pixels):
    support = np.logical_and.reduce([np.all((pic>=16)&(pic<=239),axis=-1) for pic in pixels])
    coverage = float(support.mean())
    result = dict(coverage=coverage, count=int(support.sum()))
    if coverage < .5:
        return result
    values = np.stack([pic[support].astype(np.int32) for pic in pixels])
    colors = np.log(linear_rgb(values[:, :, 0]))-np.log(linear_rgb(values[:, :, 2]))
    luma = values @ WEIGHTS / 10000.
    rb = values[:,:,0]-values[:,:,2]
    for label,group in (("linear_red_blue",colors),("luma",luma),("rgb8_red_minus_blue",rb)):
        base, full, face, outside = group
        result[label] = {
            "full":float(np.median(full-base)),
            "face_alone":float(np.median(face-base)),
            "outside_alone":float(np.median(outside-base)),
            "face_given_outside":float(np.median(full-outside)),
            "outside_given_face":float(np.median(full-face)),
            "interaction":float(np.median(full-face-outside+base)),
        }
    return result


def score(out, exports, targets, source_pictures, names, retained, display=False):
    bounds = json_from(BOUNDS,REGIONS)
    recovered = {}
    for key, (family, target_name) in names.items():
        target = targets[target_name]
        authored = source_pictures[family]
        _, prior, roles = retained[family]
        overlay = {"reference":authored,"target":{"original":target}}
        result = {}
        for version, receipt in exports.items():
            target_sha = receipt["targets"][key]
            same = read_export(out/version/f"identity-{target_sha}.png",receipt["identities"][target_sha],target.shape)
            np.testing.assert_array_equal(same,target)
            old_key = f"portrait-{target_name}" if family=="tim" else target_name
            archive = prior[version]["outputs"][old_key]
            archived_target = prior[version]["targets"][old_key]
            assert receipt["identities"][target_sha] == prior[version]["identities"][archived_target]
            for arm, role in zip(ARMS[:2],roles,strict=True):
                assert receipt["outputs"][key][arm]["output"] == archive[role]["output"]
            figures = {arm:read_export(out/version/"cases"/key/f"{arm}.png", receipt["outputs"][key][arm]["output"], target.shape)
                       for arm in ARMS}
            overlay[version] = figures
            zones = ("whole","cheek_left","cheek_right","screen_left","screen_right") if target_name == "gros" else ("whole","cheek")
            result[version] = {zone:factorial([*figures.values()] if zone=="whole" else
                                              [crop(pic,target_name,zone,bounds) for pic in figures.values()]) for zone in zones}
        board = out/"comparisons"/f"{key}.png"
        if display:
            board.parent.mkdir(exist_ok=True)
            panel(board,overlay)
        recovered[key] = dict(scores=result,board=digest(board))
    return recovered


def run(base, out):
    start = monotonic()
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    retained = sources(base)
    targets = {key:load(base,out,row) for key,row in read_targets(base)[0].items()}
    out.mkdir()
    full_photos, observations, identity = {}, {}, {}
    for family,(authored,_,_) in retained.items():
        first,last = (authored[name] for name in ("base","full"))
        weight, face, outside = split(first,last,FACES[family])
        full_photos[family] = authored | dict(face=face,outside=outside)
        observations[family] = observe_source(full_photos[family],family,weight)
        observations[family]["annotation"] = source_annotation(out/"comparisons"/f"{family}-regions.png",first,family)
        identity[family] = {arm:put(out/"refs"/family/f"{arm}.png",image) for arm,image in full_photos[family].items()}
    targets_sha = {name:put(out/"targets"/f"{name}.png",image) for name,image in targets.items()}
    cases, names = {}, {}
    for family, refs in identity.items():
        prepared = {arm:Picture(out/"refs"/family/f"{arm}.png",sha) for arm,sha in refs.items()}
        for name,sha in targets_sha.items():
            key = f"{family}-{name}"
            names[key] = (family,name)
            cases[key] = Case(Picture(out/"targets"/f"{name}.png",sha),prepared,{})
    exports = {}
    for name,factory in VERSIONS.items():
        folder = out/name
        with serving(factory(folder/"session")) as server:
            exports[name] = export_cases(server,folder,cases)
            if name=="13":
                record_routes(folder/"session",exports[name])
    data = dict(inputs=identity, targets=targets_sha, names=names, source=observations, exports=exports,
                scores=score(out,exports,targets,full_photos,names,retained,display=True),
                script=digest(Path(__file__)),protocol=digest(HERE/"author-face-response-protocol.md"))
    if monotonic()-start > 360.:
        raise TimeoutError("Exceeded fixed picture comparison budget")
    save_json(out/"results.json",data)
    print({family: {zone: data["source"][family]["source"][zone]["0,0"].get("log_rb_delta")
                    for zone in ("cheek_left","cheek_right","forehead")} for family in FACES},flush=True)


def verify(base, a, b):
    files = fingerprint(a)
    assert files == fingerprint(b)
    data = json.loads((a/"results.json").read_bytes())
    assert data["script"] == digest(Path(__file__))
    assert data["protocol"] == digest(HERE/"author-face-response-protocol.md")
    targets = {name:read_photo(a/"targets"/f"{name}.png",sha) for name,sha in data["targets"].items()}
    sources_on_disk = {}
    independent_count = 0
    for family, inputs in data["inputs"].items():
        pics = {arm:read_photo(a/"refs"/family/f"{arm}.png",sha) for arm,sha in inputs.items()}
        a0, full, face, other = (pics[arm].astype(np.int32) for arm in ARMS)
        np.testing.assert_array_equal((face-a0)+(other-a0),full-a0)
        assert digest(a/"comparisons"/f"{family}-regions.png") == data["source"][family]["annotation"]
        for zone, box in BOXES[family].items():
            roi = bounds_of(a0,box)
            first, last = (pic[roi] for pic in (a0,full))
            combined = np.stack((first,last))
            mask = (np.min(combined,axis=(0,3))>=16)&(np.max(combined,axis=(0,3))<=239)
            expected = data["source"][family]["source"][zone]["0,0"]
            assert int(mask.sum())==expected["count"]
            if "log_rb_delta" in expected:
                u,v = (linear_rgb(block[mask]) for block in (first,last))
                ratio = (v[:,0]*u[:,2])/(v[:,2]*u[:,0])
                np.testing.assert_allclose(np.median(np.log(ratio)),expected["log_rb_delta"],rtol=0,atol=1e-10)
                independent_count += 1
        sources_on_disk[family] = pics
    assert score(a,data["exports"],targets,sources_on_disk,data["names"],sources(base))==data["scores"]
    print({"identical_files":len(files),"independent_reference_zones":independent_count,"case_count":len(data["scores"])},flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--repeat",type=Path)
    args = parser.parse_args()
    if args.repeat:
        verify(args.base,args.out,args.repeat)
    else:
        run(args.base,args.out)
