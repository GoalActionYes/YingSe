"""Build the local teaching copy from approved files. This utility does not upload anything."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

P = Path("experimental/adaptive-reference-20261113")
ROOT = Path(__file__).resolve().parents[3]
OLD = ("aligned_spatial.py canonical_model.py editing_movie.py frame_transfer.py "
       "independent_coco.py learned_store.py reference_black_padding.py spatial_build.py "
       "spatial_jobs.py spatial_render.py spatial_store.py spatial_video_color.py spatial_video_playback.py "
       "spatial_workbench.py temporal_grid.py train_triplet_pilot.py training_checks.py triplet_color.py "
       "launch_spatial_workbench.py launch_workbench.py DisplayP3-v4.icc spatial_live_strength.js "
       "spatial_strength_preview.js spatial_manual_worker.js spatial_manual_preview.js reference_black_padding.js").split()
NEW = ("course_assets.py course_presets.py course_examples.py course_final_store.py course_locator.py course_lookup.py "
       "course_preflight.py course_controls.js course_controls.css course_tone/__init__.py "
       "course_tone/clipped_cast.py course_tone/frozen.py course_tone/guard.py course_tone/tone_probe.py course_tone/tone_response.py").split()
LIB_A = "torch torchgen torchvision mpmath sympy filelock fsspec jinja2 markupsafe networkx".split()
LIB_B = "PIL astunparse numpy optree six.py typing_extensions.py packaging".split()
IGNORE = {".git","__pycache__","tests","test","idlelib","turtledemo","ensurepip","venv","site-packages"}
EXE = ["python.exe","python3.dll","python312.dll","vcruntime140_1.dll","vcruntime140.dll","LICENSE.txt"]


def digest(path):
    with path.open("rb") as stream:
        return __import__("hashlib").file_digest(stream, "sha256").hexdigest()


def copy(src, dest, update=False):
    if not src.is_file() or src.is_symlink():
        raise ValueError(f"Need regular local file {src.name}")
    if dest.is_file():
        if src.stat().st_size==dest.stat().st_size and digest(src)==digest(dest):
            return
        if not update:
            raise FileExistsError(dest)
    dest.parent.mkdir(exist_ok=True,parents=True)
    tmp=dest.with_name("."+dest.name+".sync")
    shutil.copyfile(src,tmp)
    tmp.replace(dest)


def copy_dir(src, dest, ignore=IGNORE):
    if not src.is_dir():
        raise FileNotFoundError(src)
    for base, folders, names in os.walk(src,followlinks=False):
        folders[:]=[name for name in folders if name not in ignore and not name.startswith(".git")]
        rel=Path(base).relative_to(src)
        for file in names:
            if file.endswith((".pyc",".pyo")):
                continue
            copy(Path(base)/file,dest/rel/file)


def package(lib,selected,site):
    for name in selected:
        source=lib/name
        if source.is_file():
            copy(source,site/name)
        else:
            copy_dir(source,site/name)
        key="pillow" if name=="PIL" else name.split(".")[0]
        for candidate in lib.glob(key+"-*.dist-info"):
            copy_dir(candidate,site/candidate.name)
        for candidate in lib.glob(key+".libs"):
            copy_dir(candidate,site/candidate.name)
        print("module",name)


def interpreter(runtime,python_root,previous):
    dest=runtime/("py16" if previous else "python")
    for name in EXE:
        copy(python_root/name,dest/name)
    folders=[".", "../python/DLLs", "../python/Lib", "../python/Lib/site-packages"]
    app="../old" if previous else "../app"
    folders.extend([app,app+"/"+P.as_posix()])
    (dest/"python312._pth").write_text("\n".join(folders)+"\n",encoding="utf-8")
    if not previous:
        copy_dir(python_root/"Lib",dest/"Lib")
        copy_dir(python_root/"DLLs",dest/"DLLs")
        site=dest/"Lib/site-packages"
        package(ROOT/".tools/adaptive-env/Lib/site-packages",LIB_A,site)
        package(ROOT/".tools/tf-convert-env/Lib/site-packages",LIB_B,site)


def stamp(work, previous):
    folder="old" if previous else "app"
    py="py16" if previous else "python"
    mode="--consistent-video-colors" if previous else "--course-final"
    launcher=work/("07-回退与环境/回退到原16号课程版.cmd" if previous else "启动映色.cmd")
    prefix="%~dp0..\\" if previous else "%~dp0"
    lines=[
        "@echo off","chcp 65001 >nul","setlocal",
        f'set "BASE={prefix}运行依赖"',f'set "APP=%BASE%\\{folder}"',f'set "PY=%BASE%\\{py}\\python.exe"',
        'set "PYTHONHOME="','set "PYTHONPATH="','set "PYTHONUTF8=1"',
        'if not exist "%PY%" (','  echo 请保留完整的本机运行依赖目录。','  if "%~1"=="" pause','  exit /b 1',')',
        'pushd "%APP%" || exit /b 1',
        f'"%PY%" -B -X utf8 "%APP%\\experimental\\adaptive-reference-20261113\\launch_spatial_workbench.py" {mode} %*',
        'set "EXITCODE=%ERRORLEVEL%"','popd',
        'if not "%EXITCODE%"=="0" if "%~1"=="" (','  echo 请查看 07-回退与环境 里的排查说明。','  pause',')',
        'exit /b %EXITCODE%']
    launcher.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\r\n")


def source(src,dest,previous,update):
    names=OLD+([] if previous else NEW)
    selected=[P/name for name in names]
    ref=src/"reference_color_app"
    selected.extend(p.relative_to(src) for p in ref.glob("*.py"))
    selected.append(Path("reference_color_app/curve_tables.json"))
    for directory in ("web","demo"):
        selected.extend(p.relative_to(src) for p in (ref/directory).glob("*") if p.is_file())
    for p in selected:
        copy(src/p,dest/p,update)
    label=subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"], text=True).strip()
    mod=subprocess.run(["git","-C",str(src),"diff","--quiet","HEAD","--",*map(str,selected)]).returncode
    release=dict(base=label,local_changes=bool(mod),files={path.as_posix():digest(dest/path) for path in selected})
    (dest/"snapshot.json").write_text(json.dumps(release,indent=2),encoding="utf-8")
    copy_dir(ROOT/".tools/Hist2Style-source",dest/".tools/Hist2Style-source")
    binary=".deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
    copy(ROOT/binary,dest/binary)
    copy_dir(ROOT/".deps/imageio_ffmpeg-0.6.0.dist-info",dest/".deps/imageio_ffmpeg-0.6.0.dist-info")
    model="outputs/adaptive-reference-20261113/tst100k/multiref-control-v1/epoch-6.pth"
    copy(ROOT/model, dest/model)
    print(dest.name,label,len(selected),"modified",bool(mod))


def main():
    parser=ArgumentParser()
    parser.add_argument("work",type=Path)
    parser.add_argument("previous",type=Path)
    parser.add_argument("--source-only",action="store_true")
    parser.add_argument("--update-selected-code",action="store_true")
    options=parser.parse_args()
    workspace=options.work.resolve()
    rt=workspace/"运行依赖"
    if not (rt/"tone.npz").is_file() or not (workspace/"02-演示输入").is_dir():
        raise ValueError("Expected approved teaching assets and a calibrated tone.npz")
    if not options.source_only:
        if sys.version_info[:2]!=(3,12):
            raise RuntimeError("Use local adaptive CPython 3.12")
        for old in (False,True):
            interpreter(rt,Path(sys.base_prefix),old)
    for old,repo,app in ((False,ROOT,"app"),(True,options.previous,"old")):
        source(repo,rt/app,old,options.update_selected_code)
        stamp(workspace,old)


if __name__=="__main__":
    main()
