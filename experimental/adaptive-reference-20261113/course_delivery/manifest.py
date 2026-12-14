"""Generate a reproducible local manifest using only the approved teaching tree."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil

from verify_package import sha


def selected(root):
    for current,dirs,items in os.walk(root):
        where=Path(current)
        dirs[:]=[d for d in dirs if d not in {"dev-data","__pycache__",".git"}]
        for name in items:
            f=where/name
            if name in {"desktop.ini","Thumbs.db","文件核对表.json"}:
                continue
            if f.is_symlink() or not f.resolve().is_relative_to(root):
                raise ValueError(f)
            yield f


def install(root):
    dest=root/"07-回退与环境"
    src=Path(__file__).parent/"verify_package.py"
    shutil.copyfile(src,dest/"文件检查.py")
    lines=["@echo off","chcp 65001 >nul","setlocal",
           'set "PYTHONHOME="','set "PYTHONPATH="',
           'set "PY=%~dp0..\\运行依赖\\python\\python.exe"',
           'if not exist "%PY%" (','  echo 缺少本机解释器，请打开现场备用演示。','  pause','  exit /b 1',')',
           '"%PY%" -B -X utf8 -u "%~dp0文件检查.py" %*',
           'set "CODE=%ERRORLEVEL%"','if "%~1"=="" pause','exit /b %CODE%']
    (dest/"检查交付文件.cmd").write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\r\n")
    check=root/"08-剪辑时间线"
    check.mkdir(exist_ok=True)
    for name in ("check_handoff.py","verify_exports.py"):
        shutil.copyfile(Path(__file__).parent/name,check/name)
    handoff=['@echo off','chcp 65001 >nul','setlocal',
             'set "PYTHONHOME="','set "PYTHONPATH="',
             'set "PY=%~dp0..\\运行依赖\\python\\python.exe"',
             'if not exist "%PY%" (','  echo 请保留完整运行依赖。',
             '  if "%~1"=="" pause','  exit /b 2',')',
             '"%PY%" -B -X utf8 -u "%~dp0check_handoff.py" %*',
             'set "CODE=%ERRORLEVEL%"','if "%~1"=="" pause','exit /b %CODE%']
    (check/"交片核对.cmd").write_text("\n".join(handoff)+"\n",encoding="utf-8",newline="\r\n")
    stop=["@echo off","chcp 65001 >nul","setlocal",
          'call "%~dp0..\\启动映色.cmd" --stop','set "CODE=%ERRORLEVEL%"',
          'if "%~1"=="" pause','exit /b %CODE%']
    (dest/"停止当前课程版.cmd").write_text("\n".join(stop)+"\n",encoding="utf-8",newline="\r\n")


def build(root, *, standalone=False):
    read=lambda p:json.loads(p.read_text(encoding="utf-8"))
    for app in (("app",) if standalone else ("app","old")):
        r=root/"运行依赖"/app
        snapshot=read(r/"snapshot.json")
        if snapshot["local_changes"] or any(sha(r/k)!=v for k,v in snapshot["files"].items()):
            raise ValueError("App does not match frozen snapshot")
    def item(f):
        return dict(path=f.relative_to(root).as_posix(),size=f.stat().st_size,sha256=sha(f))
    with ThreadPoolExecutor(max_workers=3) as pool:
        records=list(pool.map(item,sorted(selected(root))))
    count=sum(r["size"] for r in records)
    out=dict(version=1,bytes=count,files=records)
    manifest=root/"07-回退与环境"/"文件核对表.json"
    temp=manifest.with_suffix(".tmp")
    temp.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    temp.replace(manifest)
    print(len(records),count,sha(manifest))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--install-only",action="store_true")
    parser.add_argument("--standalone", action="store_true", help="Verify only app when rollback lives in a separate folder")
    args=parser.parse_args()
    root=args.root.resolve()
    install(root)
    if not args.install_only:
        build(root, standalone=args.standalone)
