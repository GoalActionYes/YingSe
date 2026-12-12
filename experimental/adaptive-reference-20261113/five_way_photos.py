"""Academic photo benchmark only. Run from repo root with PYTHONPATH=repo."""
from io import BytesIO
from pathlib import Path
import json
import subprocess
import sys

import numpy as np
from PIL import Image
import torch

from independent_coco import ROOT, digest
from prototype import grading
from reference_color_app.media import ffmpeg_path
from spatial_render import SpatialEngine, finish_spatial
from train_triplet_pilot import author_model
from training_checks import finite_output

OUT = ROOT / "outputs"
DATA = OUT / "adaptive-reference-20261113"
BANK = DATA / "tst100k/reserved-multiref-v1"
GREEN = OUT / "2026-12-12-映色新实拍局部偏色对照"
FILM = OUT / "2026-12-08-Sparks电影画面对照/对照"
AUTHOR = "d704e7cdf51529d6e7938c2c84ecb4f3b4903d1344a6fe43a181c2ed4dd0a464"
ARMS = ("original", "palette", "author", "tuned")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def checked(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Unexpected asset {path.name}")
    return path


def rgb(path, square=False, box=None):
    with Image.open(path) as im:
        im = im.convert("RGB")
        if box:
            im = im.crop(box)
        if square:
            im = im.resize((256, 256), Image.Resampling.BILINEAR)
        return np.array(im)


class Original(SpatialEngine):
    """Use the same renderer as 13, loading only the original author's weights."""
    def __init__(self):
        checked(ROOT / ".tools/Hist2Style-source/demo/model-epoch=1500-val_loss=2.79.ckpt", AUTHOR)
        self.model, self.api, self.author = author_model()
        self.model.eval().requires_grad_(False)
        self.device = next(self.model.parameters()).device
        self.checkpoint_sha = AUTHOR


@torch.inference_mode()
def square_prediction(engine, target, reference):
    def tensor(a):
        return (torch.from_numpy(a).permute(2, 0, 1)[None].float()/255).cuda()

    def histogram(a):
        return engine.api["batch_histogram_1D"](engine.api["srgb_to_ycbcr"](a))

    c, s = tensor(target), tensor(reference)
    raw, grid = engine.model(c, histogram(c), histogram(s))
    finite_output(grid, (1, 13, 8, 16, 16))
    raw = finite_output(raw, c.shape)
    return np.rint(raw[0].clamp(0, 1).cpu().permute(1, 2, 0).numpy()*255).astype(np.uint8)


def render(dest, engines, a, b, level, preview=None):
    dest.mkdir()
    x = a.astype(np.float32)/255
    weights, _ = grading.recommend(x, b.astype(np.float32)/255)
    mix, gain = grading.split_strength(weights)
    palette = grading.apply_lut(x, grading.make_lut(mix, gain*level))
    images = {"original": a, "reference": b, "palette": np.rint(palette*255).clip(0, 255).astype(np.uint8)}
    for arm, engine in engines.items():
        if preview is None:
            images[arm] = square_prediction(engine, a, b)
        else:
            reg = engine.prepare(a, b).apply(a)
            images[arm] = finish_spatial(a, reg, level)
    if preview is not None:
        images["preview"] = preview
    hashes = {}
    for key, image in images.items():
        file = dest / (key+".png")
        Image.fromarray(image).save(file)
        hashes[key] = digest(file)
    return {"level": level, "palette_weights": weights, "sha256": hashes}


def fixtures():
    film = read(FILM / "verification-native.json")["inputs_and_outputs_sha256"]
    yield ("film", 1., *(rgb(checked(FILM / (k+".png"), film[k]))
                         for k in ("target", "reference", "jianying-preview")))
    source = read(GREEN / "inputs.json")["prepared"]
    captures = read(GREEN / "jianying-preview-summary.json")["source_preview_sha256"]
    for state in ("base", "warm"):
        ref = f"reference-{state}.png"
        yield ("green-"+state, .8, rgb(checked(GREEN / "target.png", source["target.png"])),
               rgb(checked(GREEN / ref, source[ref])),
               rgb(checked(GREEN / f"jianying-preview-{state}.jpg", captures[state]), box=(0, 70, 639, 922)))
    for num, (directory, clip, manifest) in enumerate((
        ("jianying-native-cross-scene-20261207", "target-sdr.mp4", "cross-scene-preview-evidence"),
        ("jianying-gros-second-target-20261207", "gros-p2-sdr.mp4", "gros-second-target-inputs")
    ), 1):
        folder = DATA / directory
        meta = read(ROOT / f"docs/research/2026-12-07-jianying-{manifest}.json")
        files = meta["inputs_sha256"]
        shots = meta["local_preview_capture"]["local_media_sha256"]
        video = checked(folder / clip, files[clip])
        frame = subprocess.check_output([str(ffmpeg_path()), "-v", "error", "-nostdin", "-ss", "1",
            "-i", str(video), "-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "pipe:1"],
            timeout=20)
        for state, ref, shot in (("base", "reference-light-only.png", "cyan-80-window.jpeg"),
                                 ("warm", "reference-light-and-warm-look.png", "warm-80-repeat-window.jpeg")):
            capture = checked(folder / "native-preview-comparison" / shot, shots[shot])
            yield (f"cyan{num}-{state}", .8, rgb(BytesIO(frame)), rgb(checked(folder / ref, files[ref])),
                   rgb(capture, box=(824, 102, 1370, 467)))


def mae(a, b):
    return float(np.abs(a.astype(float)-b).mean())


def compare(rows, arm):
    other = np.array([r[arm] for r in rows])
    tuned = np.array([r["tuned"] for r in rows])
    delta = tuned-other
    severe = (delta > 5) & (tuned > other*1.25)
    win, loss = int(sum(delta < -.1)), int(sum(delta > .1))
    reduction = 1-tuned.mean()/other.mean()
    results = dict(reduction=float(reduction), wins=win, losses=loss, ties=len(rows)-win-loss,
                   severe=[r["id"] for r, bad in zip(rows, severe) if bad],
                   worst=rows[int(delta.argmax())]["id"])
    if arm in ("author", "palette"):
        results["pass"] = bool(win >= 20 and reduction >= (.05 if arm == "author" else .1)
                               and severe.sum() <= (1 if arm == "author" else 2))
    return results


def regions(out):
    results = {}
    for zone, (x, y, u, v) in {"left": (382,216,398,235), "right": (432,224,448,240),
                               "wall": (55,408,118,520)}.items():
        def area(state, arm):
            return rgb(out / ("green-"+state) / (arm+".png"))[y:v, x:u].astype(float)
        target = area("base", "original")
        expected = np.rint(np.clip(target + 4.8*(np.array([1, 0, -1])-.1404), 0, 255))
        record = {}
        for arm in ARMS:
            base, warm = area("base", arm), area("warm", arm)
            dr, dg, db = (base-target).mean((0, 1))
            response = (warm-base).mean((0, 1))
            record[arm] = dict(base=mae(base, target), warm=mae(warm, expected),
                               green=float(dg-(dr+db)/2), luma=float(.2126*dr+.7152*dg+.0722*db),
                               response=float(response[0]-response[2]))
        results[zone] = record
    ok = all(r["tuned"]["response"] >= 6.75 and r["tuned"][k] <= r["author"][k]+.3
             for r in results.values() for k in ("base", "warm"))
    return results, ok and any(r["author"]["warm"]-r["tuned"]["warm"] > .5 for r in results.values())


def main(out):
    out.mkdir(exist_ok=False, parents=True)
    torch.set_num_threads(4)
    engines = {"tuned": SpatialEngine("multiref-v1"), "author": Original()}
    manifest = {"weights": {k:e.checkpoint_sha for k,e in engines.items()},
                "protocol": digest(Path(__file__).with_name("five-way-photo-protocol.md")),
                "palette": digest(Path(grading.__file__)), "script": digest(Path(__file__)), "cases": {}}
    for key, level, a, b, preview in fixtures():
        manifest["cases"][key] = render(out / key, engines, a, b, level, preview)
        print(key, flush=True)
    rows = read(BANK / "predictions.json")["cases"]
    if len(rows) != 32 or len(manifest["cases"]) != 7:
        raise ValueError("Incomplete development set")
    for row in rows:
        label, item = str(row["index"]), row["triplet"]
        a, b = (rgb(BANK / "srgb" / (item[k]+".png"), square=True) for k in ("content", "reference"))
        manifest["cases"][label] = render(out / label, engines, a, b, 1.)
    save(out / "frozen.json", manifest)
    for label, case in manifest["cases"].items():
        for arm, checksum in case["sha256"].items():
            checked(out / label / (arm+".png"), checksum)
    scores = []
    for row in rows:
        label = str(row["index"])
        for arm, old in (("original", "input"), ("tuned", "candidate")):
            prior = row["outputs"][old]
            previous = rgb(checked(BANK / prior["path"], prior["sha256"]))
            if not np.array_equal(previous, rgb(out / label / (arm+".png"))):
                raise ValueError("Historical output mismatch "+label+" "+arm)
        truth = rgb(BANK / "srgb" / (row["triplet"]["gt"]+".png"), square=True)
        Image.fromarray(truth).save(out / label / "answer.png")
        scores.append(dict(id=label, **{arm:mae(rgb(out / label / (arm+".png")), truth) for arm in ARMS}))
    for state in ("base", "warm"):
        if not np.array_equal(rgb(out / ("green-"+state) / "tuned.png"),
                              rgb(GREEN / f"run-a/cases/portrait/{state}.png")):
            raise ValueError("Full-resolution regression "+state)
    film = {arm:mae(rgb(out / "film" / (arm+".png")), rgb(out / "film/reference.png")) for arm in ARMS}
    local, passed = regions(out)
    summary = dict(scope="Consumed development. No Jianying export or human votes.",
                   frozen=digest(out / "frozen.json"), weights=manifest["weights"],
                   means={arm:sum(r[arm] for r in scores)/len(scores) for arm in ARMS},
                   versus={arm:compare(scores, arm) for arm in ARMS[:-1]},
                   film=film, green=local, green_pass=passed)
    print(json.dumps(summary, indent=2))
    save(out / "scores.json", dict(**summary, rows=scores))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
