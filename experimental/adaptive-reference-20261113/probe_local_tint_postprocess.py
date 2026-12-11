from pathlib import Path
from time import monotonic
from hashlib import sha256
import json, sys

import numpy as np
import torch
from PIL import Image, ImageOps, ImageDraw, ImageFont

from person_segmenter import PersonSegmenter
from probe_gros_local_editor_channel import serving
from probe_warmth_development_workbench import Case, Picture, export_cases, research13, record_routes

LUMA = np.array([.2126, .7152, .0722], np.float32)
WARM = np.array([1., 0., -1.], np.float32)
WARM -= WARM @ LUMA
ROIS = {"左脸颊": (382, 216, 398, 235), "右脸颊": (432, 224, 448, 240),
        "浅墙": (55, 408, 118, 520)}
STATES = ("base", "warm")


def rgb(path):
    with Image.open(path) as im:
        return np.array(im.convert("RGB"))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def clamp(x):
    return np.clip(x, 0, 1)


def protect(source, output, person):
    source = source.astype(np.float32)
    out = output.astype(np.float32)
    y = source @ LUMA
    p = clamp((person-.55)/.35)
    warm = source[..., 0]-source[..., 2]
    red_green = source[..., 0]-source[..., 1]
    chroma = np.ptp(source, axis=-1)
    skin = p * clamp((warm-4)/16) * clamp((red_green-1)/12)
    skin *= clamp((y-50)/45) * clamp((250-y)/20) * clamp((100-chroma)/28)
    neutral = (1-p) * clamp((y-115)/50) * clamp((40-chroma)/22)
    protection = np.maximum(skin, neutral)
    delta = out - source
    off_axis = delta - (delta @ LUMA)[..., None] - ((delta[..., 0]-delta[..., 2])/2)[..., None]*WARM
    step = -.55*protection[..., None]*off_axis
    limit = np.where(step > 0, (255-out)/np.maximum(step, 1e-8),
                     np.where(step < 0, out/np.maximum(-step, 1e-8), 1))
    result = out + np.minimum(1, limit.min(axis=2, keepdims=True))*step
    assert np.max(np.abs((result-out) @ LUMA)) < .001
    assert np.max(np.abs((result-out)[..., 0]-(result-out)[..., 2])) < .001
    return np.rint(result).astype(np.uint8), protection


def roi(im, coord):
    a,b,c,d = coord
    return im[b:d, a:c].astype(np.float32)


def differences(image, original):
    d = image-original
    return dict(mae=float(np.abs(d).mean()), brightness=float((d @ LUMA).mean()),
                warmth=float((d[...,0]-d[...,2]).mean()),
                off_axis=float(np.abs(d[...,1]-(d[...,0]+d[...,2])/2).mean()))


def write_comparison(path, source, reference, target, arms):
    w,h = 322,450
    final = Image.new('RGB',(w*4+25, 55+h*2),'#1b2227')
    d = ImageDraw.Draw(final)
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",18)
    d.text((14,12),"实拍照片｜同一目标，两种参考状态，80% 强度",font=font,fill='white')
    for j,s in enumerate(STATES):
        if s=='base':
            row=(("原参考",reference[s]),("目标原图",source),("13号",arms['13'][s]),("局部偏色候选",arms['candidate'][s]))
        else:
            row=(("同一参考：加暖",reference[s]),("期望暖调",target),("13号",arms['13'][s]),("局部偏色候选",arms['candidate'][s]))
        for i,(label,im) in enumerate(row):
            x,y=12+i*w,44+j*h
            d.text((x,y),label,font=font,fill='white')
            tile=ImageOps.contain(Image.fromarray(im),(w-12,h-33),Image.Resampling.LANCZOS)
            final.paste(tile,(x+(w-12-tile.width)//2,y+27))
    final.save(path)


def run(root, output):
    started = monotonic()
    paths = {k:root/f"reference-{k}.png" for k in STATES}
    picture=lambda p:Picture(p,digest(p))
    output.mkdir()
    with serving(research13(output/"session")) as server:
        exports=export_cases(server,output,{"portrait":Case(picture(root/"target.png"),{k:picture(p) for k,p in paths.items()},{})})
        record_routes(output/"session",exports)
    assert all(x["analysis"]["method"]=="grid" for x in exports["outputs"]["portrait"].values())
    assert all((output/f"identity-{v}.png").exists() for v in exports["identities"])
    original=rgb(root/"target.png")
    assert np.array_equal(original,rgb(output/f"identity-{digest(root/'target.png')}.png"))
    arms={"13":{k:rgb(output/"cases"/"portrait"/f"{k}.png") for k in STATES},"candidate":{}}
    person, _ = PersonSegmenter('cuda' if torch.cuda.is_available() else 'cpu').predict(original)
    for key in STATES:
        filtered, protection = protect(original, arms["13"][key],person)
        arms["candidate"][key]=filtered
        Image.fromarray(filtered).save(output/f"candidate-{key}.png")
    Image.fromarray(np.rint(protection*255).astype(np.uint8)).save(output/"protection.png")
    Image.fromarray(np.rint(person*255).astype(np.uint8)).save(output/"person.png")
    (output/"renders-before-scoring.json").write_text(json.dumps({"13":exports,"candidate":{k:digest(output/f"candidate-{k}.png") for k in STATES}},indent=2),encoding='utf8')
    expected=np.rint(np.clip(original.astype(np.float32)+.8*6*WARM,0,255)).astype(np.uint8)
    Image.fromarray(expected).save(output/"expected.png")
    scores={}
    for name, coord in ROIS.items():
        src, wanted=roi(original,coord),roi(expected,coord)
        scores[name]={"intentional_warmth":differences(wanted,src)["warmth"],
                      "coverage":float(roi(np.repeat(protection[...,None],3,axis=-1),coord).mean())}
        for arm, images in arms.items():
            plain,warm=roi(images["base"],coord),roi(images["warm"],coord)
            scores[name][arm]={"plain":differences(plain,src),"warm_vs_expected":differences(warm,wanted),
                               "warm_switch":differences(warm,plain)["warmth"]}
    source=digest(Path(__file__))
    duration=monotonic()-started
    results={"seconds":duration,"source_sha256":source,"regions":scores,
             "gate":all(all(q["candidate"][key]["mae"] <= q["13"][key]["mae"]+.3 for key in ("plain","warm_vs_expected"))
                        and q["candidate"]["warm_switch"] >= .75*q["intentional_warmth"] for q in scores.values())
             and any(q["13"]["warm_vs_expected"]["mae"]-q["candidate"]["warm_vs_expected"]["mae"]>.5 for q in scores.values())}
    (output/"results.json").write_text(json.dumps(results,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
    write_comparison(output/"映色对照.png", original,{k:rgb(p) for k,p in paths.items()},expected,arms)
    print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    torch.set_num_threads(4)
    run(Path(sys.argv[1]),Path(sys.argv[2]))
