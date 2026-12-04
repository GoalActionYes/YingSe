"""Compare affine replay before and after the same frozen display encoding."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess

os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
import cv2
import numpy as np

from probe_playraw_flash_room import RAW as ROOM_RAW, XMP
from probe_playraw_snow_authored_warmth import BOXES, CLI_SHA, DT, RAW, audit_sources, disable_added, write_json
from probe_snow_wheel_cross import TARGET_ZONES, authored_profiles, checks, history
from probe_target_mirror_chroma import digest, panel, save
from spatial_render import finish_spatial


PROTOCOL = Path(__file__).parents[2]/"docs/research/2026-12-04-snow-scene-linear-fit-protocol.md"
DISPLAY_STRENGTH = .8
REC709_D65 = [.64,.33,.30,.60,.15,.06,.3127,.3290]
SIZES = {"snow":(1440,1080),"room":(1024,682)}
BLOCKED = {"snow":{"agx"},"room":{"sigmoid","bilat"}}


def disabled(data, operations):
    entries = history(data)
    excluded = {key:next(item for item in reversed(entries) if item.get(DT+"operation")==key)
                for key in operations}
    changed = data
    for key,item in excluded.items():
        n = item.get(DT+"num")
        marker = f'darktable:num="{n}"'.encode()
        token, = (hit[0] for hit in re.finditer(rb"<rdf:li\s+[^>]*>",data)
                  if marker in hit[0] and f'darktable:operation="{key}"'.encode() in hit[0])
        if token.count(b'darktable:enabled="1"') != 1:
            raise ValueError(f"Expected active terminal operation {key}")
        changed = changed.replace(token,token.replace(b'darktable:enabled="1"',b'darktable:enabled="0"'),1)
    expected = [dict(row.attrib) for row in entries]
    for item in excluded.values():
        expected[int(item.get(DT+"num"))][DT+"enabled"] = "0"
    if [row.attrib for row in history(changed)] != expected:
        raise ValueError("Scene-linear profile changed unexpected history")
    return changed


def read_exr(path, size):
    blob=path.read_bytes()
    if not blob.startswith(b"v/1\x01"):
        raise ValueError("Expected OpenEXR")
    header=blob[:4096]
    tag=b"chromaticities\0chromaticities\0"
    offset=header.index(tag)+len(tag)
    length=struct.unpack_from("<I",header,offset)[0]
    if length != 32:
        raise ValueError("Unexpected chromaticities encoding")
    coords=struct.unpack_from("<8f", header,offset+4)
    np.testing.assert_allclose(coords,REC709_D65,atol=1e-5,rtol=0)
    tag=b"channels\0chlist\0"
    offset=header.index(tag)+len(tag)
    length=struct.unpack_from("<I",header,offset)[0]
    channels=header[offset+4:offset+4+length]
    for expected in (b"B",b"G",b"R"):
        name, fields=channels.split(b"\0",1)
        if name!=expected or struct.unpack_from("<I",fields)[0]!=2:
            raise ValueError("Expected full float32 RGB channels")
        channels=fields[16:]
    if channels!=b"\0":
        raise ValueError("Unexpected additional channels")
    image=cv2.imdecode(np.frombuffer(blob,np.uint8),cv2.IMREAD_UNCHANGED)
    if image is None or image.dtype!=np.float32 or image.shape!=(*size[::-1],3) or not np.isfinite(image).all():
        raise ValueError("Expected finite float RGB with native dimensions")
    return image[...,::-1]


def render_linear(cli, raw, data, destination, family, arm, cache):
    destination.mkdir(parents=True)
    size=SIZES[family]
    sidecar = destination/"profile.xmp"
    sidecar.write_bytes(data)
    target=destination/"render.exr"
    options=["--width",str(max(size)),"--height",str(max(size)),"--hq","true",
             "--apply-custom-presets","false","--icc-type","lin_rec709","--export_masks","false",
             "--core","--configdir",(destination/"config").as_posix(),"--cachedir",cache.as_posix(),
             "-t","2","-d","opencl","-d","pipe","--conf","opencl=TRUE","--conf","write_sidecar_files=never",
             "--conf","plugins/imageio/format/exr/bpp=32"]
    logfile = destination/"editor.log"
    with logfile.open("wb") as log:
        subprocess.run([p.as_posix() for p in (cli,raw,sidecar,target)]+options,
                       cwd=cli.parent,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
    log=logfile.read_text(encoding="utf-8",errors="replace")
    modules=[m[1] for m in re.finditer(r"(?m)process(?:\s+tiling)?\s+(?:CL\d+|CPU) \[export\]\s+(\S+)",log)]
    key="colorbalancergb.1" if family=="snow" else "colorbalancergb"
    if (not re.search(r"\bCL\d+ \[export\]\s+demosaic\s",log)
            or any(item in modules for item in BLOCKED[family]) or (key in modules)!=(arm=="on")):
        raise ValueError("Native log does not show the expected stages")
    pixels=read_exr(target,size)
    return dict(file_sha256=digest(target),sha256=digest(sidecar),pixels_sha256=sha256(pixels.tobytes()).hexdigest(),
                min=float(pixels.min()),max=float(pixels.max()),negative_channels=int((pixels<0).sum()),
                modules=modules)


def native(cli, snow, room, output, reverse):
    if any(not path.is_absolute() or not path.as_posix().isascii() for path in (cli,snow,room,output)):
        raise ValueError("Use ASCII drive alias for darktable")
    payload,_,_=audit_sources(snow)
    room_source=room/"terry.xmp"
    raws={"snow":snow/"published.orf","room":room/"DSCF8379.raf"}
    if (raws["snow"].stat().st_size,sha1(raws["snow"].read_bytes()).hexdigest())!=RAW or (
        digest(raws["room"]),digest(room_source),digest(cli))!=(ROOM_RAW,XMP,CLI_SHA):
        raise ValueError("Frozen capture or editor changed")
    output.mkdir()
    cache=output/"cache"
    cache.mkdir()
    snow_params=payload["warm.xmp"]
    params={"snow":{"off":disable_added(snow_params)[0],"on":snow_params},
            "room":authored_profiles(snow_params,room_source.read_bytes())}
    variants={family:{arm:disabled(group[arm],BLOCKED[family]) for arm in ("off","on")}
              for family,group in params.items()}
    rendered={}
    for family in reversed(SIZES) if reverse else SIZES:
        family_params=variants[family]
        if sum(a!=b for a,b in zip(*family_params.values(),strict=True))!=1:
            raise ValueError("Prepared controls must differ by one author enable bit")
        rendered[family]={}
        for arm in ("on","off") if reverse else ("off","on"):
            rendered[family][arm]=render_linear(cli,raws[family],family_params[arm],
                                                output/family/arm,family,arm,cache)
            print(family,arm,rendered[family][arm]["pixels_sha256"],flush=True)
    write_json(output/"results.json",dict(rendered=rendered,protocol_sha256=digest(PROTOCOL)))


def display(rgb):
    p=np.maximum(rgb.astype(np.float64),0)
    p=p/(1+p)
    return np.where(p<=.0031308,12.92*p,1.055*p**(1/2.4)-.055)


def quantize(rgb):
    return np.rint(np.clip(rgb,0,1)*255).astype(np.uint8)


def fit(before, after):
    x=before[::4,::4].reshape(-1,3).astype(float)
    y=after[::4,::4].reshape(-1,3).astype(float)
    design=np.column_stack((x,np.ones(len(x))))
    values,_,rank,_=np.linalg.lstsq(design,y,rcond=None)
    if rank!=4 or not np.isfinite(values).all():
        raise ValueError("The reference cannot support the frozen affine fit")
    return values


def apply(values, rgb):
    return rgb@values[:3]+values[3]


def evaluate(native_path, output):
    receipt=json.loads((native_path/"results.json").read_bytes())
    if receipt["protocol_sha256"]!=digest(PROTOCOL):
        raise ValueError("Unexpected floating source")

    def load(family, arm):
        path=native_path/family/arm/"render.exr"
        if digest(path)!=receipt["rendered"][family][arm]["file_sha256"]:
            raise ValueError("Scene linear image changed")
        return read_exr(path,SIZES[family])

    output.mkdir()
    prior={}
    for family,ref in (("snow","room"),("room","snow")):
        directory=output/family
        directory.mkdir()
        original,ref_off,ref_on=load(family,"off"),load(ref,"off"),load(ref,"on")
        identity=quantize(display(original))
        unedited=apply(fit(ref_off,ref_off),original)
        np.testing.assert_array_equal(quantize(display(unedited)),identity)
        native_model=fit(ref_off,ref_on)
        sdr_model=fit(display(ref_off),display(ref_on))
        native_prediction=quantize(display(apply(native_model,original)))
        display_prediction=quantize(apply(sdr_model,display(original)))
        projected={key:finish_spatial(identity,frame,DISPLAY_STRENGTH)
                   for key,frame in (("linear",native_prediction),("display",display_prediction))}
        names={key:save(directory/f"{key}.png",frame) for key,frame in projected.items()}
        prior[family]=dict(identity=identity,projected=projected,hashes=names,coefficients={
            "linear":native_model.tolist(),"display":sdr_model.tolist()})
        save(directory/"original.png",identity)
    frozen={key:row["hashes"] for key,row in prior.items()}
    write_json(output/"exports.json",frozen)

    regions={"snow":BOXES,"room":json.loads(TARGET_ZONES.read_bytes())["rectangles"]}
    scores, passed={}, {}
    for family in prior:
        directory=output/family
        identity=prior[family]["identity"]
        expected=finish_spatial(identity,quantize(display(load(family,"on"))),DISPLAY_STRENGTH)
        expected_hash=save(directory/"expected.png",expected)
        result={key:checks(identity,expected,identity,frame,regions[family])
                for key,frame in prior[family]["projected"].items()}
        passed[family]={key:all(zone["passed"] for zone in rows.values()) for key,rows in result.items()}
        board=panel(directory/"comparison.png",{
            "original and standard":{"off":identity,"native on":expected},"replay":prior[family]["projected"]})
        interior=((identity>=16)&(identity<=239)).all(axis=-1)
        counts={key:int((interior&((frame==0)|(frame==255)).any(axis=-1)).sum())
                for key,frame in {**prior[family]["projected"],"expected":expected}.items()}
        scores[family]=dict(scores=result,coefficients=prior[family]["coefficients"],expected_sha256=expected_hash,
                            endpoint_counts=counts,interior_count=int(interior.sum()),
                            panel_sha256=board,prediction_sha256=frozen[family])
    room=scores["room"]["scores"]
    improvement={key:room["display"][key]["on_mae"]-room["linear"][key]["on_mae"]
                 for key in ("wanted","opposite_wall","cheek")}
    old_snow,new_snow=(scores["snow"]["scores"][key]["foreground_snow"]["on_mae"] for key in ("display","linear"))
    keep=(improvement["cheek"]>=.5 and max(improvement["wanted"],improvement["opposite_wall"])>=.5
          and min(improvement.values())>=-1 and new_snow-old_snow<=1 and any(row["linear"] for row in passed.values()))
    write_json(output/"results.json",dict(scores=scores,passed=passed,room_improvement=improvement,
                                           continued=keep,exports_sha256=digest(output/"exports.json"),
                                           protocol_sha256=digest(PROTOCOL)))


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    prep=sub.add_parser("native")
    for arg in ("cli","snow","room","output"):
        prep.add_argument(arg,type=Path)
    prep.add_argument("--reverse",action="store_true")
    score=sub.add_parser("evaluate")
    for arg in ("native_path","output"):
        score.add_argument(arg,type=Path)
    options=vars(parser.parse_args())
    {"native":native,"evaluate":evaluate}[options.pop("mode")](**options)
