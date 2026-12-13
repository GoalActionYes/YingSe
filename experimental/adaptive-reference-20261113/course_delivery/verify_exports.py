"""Independent delivery audit, no product inference imports. FFmpeg and Pillow/NumPy only."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

BT709_MP4 = "scale=in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24"
PRORES = ("zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:"
          "primaries=709:transfer=iec61966-2-1:range=full,format=gbrp16le,format=rgb24")


def ff(*args):
    return [str(BINARY), "-v", "error", "-nostdin", "-xerror", "-threads", "3", *map(str,args)]


def audio(path):
    data = subprocess.check_output(ff("-i", path, "-map", "0:a:0", "-c:a", "pcm_s16le",
                                      "-f", "s16le", "pipe:1"), timeout=90)
    return np.frombuffer(data, "<i2")


@contextmanager
def frames(path, filt, w, h):
    args = ff("-i", path, "-map", "0:v:0", "-an", "-fps_mode", "passthrough")
    if filt:
        args += ["-vf", filt]
    args += ["-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE)
    def read(n):
        raw = proc.stdout.read(w*h*3*n)
        return np.frombuffer(raw, np.uint8).reshape(-1,h,w,3)
    try:
        yield read
        if read(1).size or proc.wait(timeout=30):
            raise ValueError("unexpected extra samples or decode failure")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def to_linear(x):
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def to_display(x):
    return np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055)


def apply_lut(cube, images):
    # No raw RGB8 FFmpeg colorspace conversion on the LUT wire.
    assert re.fullmatch("[a-z0-9-]+[.]cube", cube.name)
    gamma24 = cube.name.endswith("-709.cube")
    pixels = images.astype(np.float32)/255
    if gamma24:
        pixels = to_linear(pixels)**(1/2.4)
    planes = np.ascontiguousarray(pixels.transpose(0,3,1,2)[:,[1,2,0]], dtype="<f4")
    n,_,h,w = planes.shape
    args = ff("-f","rawvideo","-pix_fmt","gbrpf32le","-s",f"{w}x{h}","-i","pipe:0",
              "-vf",f"lut3d=file={cube.name}:interp=tetrahedral",
              "-pix_fmt","gbrpf32le","-f","rawvideo","pipe:1")
    result = subprocess.check_output(args, cwd=cube.parent, input=planes.tobytes(), timeout=100)
    rgb = np.frombuffer(result,"<f4").reshape(n,3,h,w)[:,[2,0,1]].transpose(0,2,3,1)
    assert np.isfinite(rgb).all()
    if gamma24:
        rgb = to_display(rgb.clip(0,1)**2.4)
    return np.rint(rgb.clip(0,1)*255).astype(np.uint8)


def image8(f):
    with Image.open(f) as im:
        return np.array(im.convert("RGB"))


def mae(x,y):
    return float(np.abs(x.astype(np.int16)-y).mean())


def check_video(path, record, folder, out):
    config = record["settings"]
    w,h,n = config["width"],config["height"],config["frames"]
    mov = path.suffix == ".mov"
    source = next((folder/"原片").glob("*.mp4"))
    src_audio, dst_audio = audio(source), audio(path)
    assert len(dst_audio) > 0 and config["output_metadata"]["has_audio"]
    pcm_delta = None
    if mov:
        if len(src_audio)==len(dst_audio):
            pcm_delta = int(abs(src_audio.astype(np.int32)-dst_audio).max())
    info = dict(width=w, height=h, frames=n, fps=config["fps"],
                pcm_s16_values_including_channels=[len(src_audio),len(dst_audio)], pcm_max_delta=pcm_delta,
                preserve_mov_audio=bool(pcm_delta is not None and pcm_delta<=1) if mov else None)
    if record["route"]=="spatial":
        with frames(path, PRORES if mov else BT709_MP4,w,h) as read:
            count=0
            while True:
                batch=read(10)
                if not len(batch):break
                count+=len(batch)
        assert count==n
        info.update(scope="spatial playback only. No fixed CUBE is applied.", decoded=count)
        return info
    prefix = "tone" if record["route"]=="tone" else "fixed"
    cube = path.parent/(prefix+"-srgb.cube")
    src_filter = f"scale={w}:{h}" if mov else f"fps=30,scale={w}:{h}"
    # Real footage with a known affine grade, not a human preference reference.
    known = folder.name.startswith("04-")
    errors, biases, known_errors, cube_errors = [], [], [], []
    previous = 0
    reference = image8(next((folder/"参考").glob("*.png")))
    idx = round(record["analysis"]["analysis_time"] * config["fps"])
    points = {}
    with frames(source,src_filter,w,h) as a, frames(path,PRORES if mov else BT709_MP4,w,h) as b:
        while previous < n:
            block = min(n-previous, max(3, 6000000//(w*h)))
            x,y = a(block),b(block)
            assert len(x)==len(y)==block
            goal = apply_lut(cube,x)
            difference = y.astype(np.int16)-goal
            errors.extend(np.abs(difference).mean(axis=(1,2,3)).tolist())
            biases.extend(difference.mean(axis=(1,2)).tolist())
            if known:
                matrix = np.array([[.91,.035,-.01],[.016,.935,0],[-.14,.055,.90]])
                truth = np.rint((x@matrix.T + [16,1,2]).clip(0,255)).astype(np.uint8)
                known_errors.extend(abs(y.astype(np.int16)-truth).mean(axis=(1,2,3)).tolist())
                cube_errors.extend(abs(goal.astype(np.int16)-truth).mean(axis=(1,2,3)).tolist())
            if prefix=="fixed" and previous<=idx<previous+block:
                local=idx-previous
                points["original_vs_ref"] = mae(x[local], reference)
                points["file_vs_ref"] = mae(y[local], reference)
                points["srgb_vs_ref"] = mae(goal[local], reference)
                gamma = apply_lut(path.parent/"fixed-709.cube", x[local:local+1])[0]
                points["gamma24_vs_ref"] = mae(gamma,reference)
                points["gamma24_vs_srgb"] = mae(gamma,goal[local])
            previous+=block
    assert previous==n
    drift = abs(np.diff(biases,axis=0))
    info.update(scope="Compared to independent tetrahedral replay at matched frame cadence in display sRGB",
                whole_mae=float(np.mean(errors)),max_frame_mae=float(max(errors)),
                worst_frame=int(np.argmax(errors)),max_abs_step_channel_bias=float(drift.max()),
                within_1_5=max(errors)<=1.5, reference_frame=points, frame_errors=errors)
    if known:
        info.update(known_grade_vs_file=float(np.mean(known_errors)),
                    known_grade_vs_cube=float(np.mean(cube_errors)),
                    max_frame_known_grade_vs_cube=max(cube_errors))
    return info


def run(root, use):
    report = root/"05-实验与核验"/"实际导出.json"
    records = json.loads(report.read_text(encoding="utf-8"))
    outpath = root/"05-实验与核验"/"独立回读.json"
    out = json.loads(outpath.read_text(encoding="utf-8")) if outpath.exists() else {}
    for key,record in records.items():
        path=root/key
        folder=root/"02-演示输入"/path.parent.name
        actual=sha256(path.read_bytes()).hexdigest()
        assert record["sha256"]==actual
        if use and int(path.parent.name[:2]) not in use:
            continue
        if key in out and out[key]["sha256"]==actual:
            print("checked previously", path.name)
            continue
        if path.suffix == ".cube":
            text=path.read_text(encoding="ascii")
            assert "LUT_3D_SIZE 64" in text and len(re.findall(r"(?m)^\d+\.\d+ \d+\.\d+ \d+\.\d+$",text))==64**3
            info=dict(entries=64**3,space=record["settings"]["color_space"])
            if path.parent.name.startswith(("01-","07-")):
                target=image8(next((folder/"原片").glob("*.png")))
                expected=image8(next(path.parent.glob("*0003*.png" if path.name.startswith("manual") else
                          ("*0007*.png" if path.parent.name.startswith("07-") else "*0002*.png"))))
                rendered=apply_lut(path,target[None])[0]
                err=abs(rendered.astype(np.int16)-expected)
                info.update(mean=float(err.mean()),p99=float(np.quantile(err,.99)),maximum=int(err.max()))
        elif path.suffix == ".png":
            pixels=image8(path)
            assert pixels.shape==image8(next((folder/"原片").glob("*.png"))).shape
            info=dict(dimensions=list(pixels.shape),decoded_rgb_sha256=sha256(pixels.tobytes()).hexdigest())
        else:
            info=check_video(path,record,folder,out)
        print(path.name, str({k:v for k,v in info.items() if k not in ("frame_errors","scope")})[:540],flush=True)
        out[key] = dict(info,sha256=actual)
        temp=outpath.with_suffix(".tmp")
        temp.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding="utf-8")
        temp.replace(outpath)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("ffmpeg",type=Path)
    parser.add_argument("use",nargs="*",type=int)
    args=parser.parse_args()
    BINARY=args.ffmpeg.resolve()
    run(args.root,args.use)
