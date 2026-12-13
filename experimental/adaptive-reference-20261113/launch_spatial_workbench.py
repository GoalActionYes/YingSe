"""Reuse only an identified owned spatial service; never kill by process name."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import webbrowser
from launch_workbench import startup_lock,saved_session,pid_alive
from spatial_build import build_tag

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'dev-data/spatial-reference'
ENHANCED_DATA=ROOT/'dev-data/spatial-multiref'
MONOCHROME_DATA=ROOT/'dev-data/spatial-monochrome-reference'
FINAL_DATA=ROOT/'dev-data/spatial-course-final'
CONSISTENT_VIDEO_DATA=ROOT/'dev-data/spatial-consistent-video-colors'


def stop_owned(record):
    req=Request(record['url']+'/api/stop',data=json.dumps(dict(token=record['token'])).encode(),headers={'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=5) as response:response.read()
    except HTTPError as exc:
        try:message=json.loads(exc.read()).get('error','服务暂时无法关闭')
        except (ValueError,OSError):message='服务暂时无法关闭'
        raise RuntimeError(message) from exc


def probe(data=None,enhanced=False):
    data=DATA if data is None else data;record=saved_session(data)
    if record:
        try:
            with urlopen(record['url']+'/api/health',timeout=1) as response:health=json.load(response)
            variant='multiref-temporal-v1' if enhanced else 'app8'
            if health.get('app')=='spatial-reference-workbench' and health.get('pid')==record['pid'] and health.get('instance')==hashlib.sha256(str(data.resolve()).encode()).hexdigest() and health.get('variant','app8')==variant:return dict(record,build=health.get('build'))
        except (OSError,ValueError):pass
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stop", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--multiref", action="store_true")
    modes.add_argument("--monochrome-reference", action="store_true")
    parser.add_argument("--course-final", action="store_true")
    parser.add_argument("--consistent-video-colors", action="store_true")
    args = parser.parse_args()

    monochrome = args.monochrome_reference or args.consistent_video_colors or args.course_final
    enhanced = args.multiref or monochrome
    if args.course_final:
        data, mode_flags = FINAL_DATA, ["--course-final"]
    elif args.consistent_video_colors:
        data, mode_flags = CONSISTENT_VIDEO_DATA, ["--consistent-video-colors"]
    elif args.monochrome_reference:
        data, mode_flags = MONOCHROME_DATA, ["--monochrome-reference"]
    elif args.multiref:
        data, mode_flags = ENHANCED_DATA, ["--multiref"]
    else:
        data, mode_flags = DATA, []
    # Reading CUDA libraries for the first time from a teaching copy can exceed 30 seconds.
    wait_seconds = 180 if args.course_final else 30
    notify = args.course_final and not args.check and not args.stop
    with startup_lock(data):
        record=probe(data,enhanced);pending=data/'starting.json'
        if args.stop:
            if record:
                stop_owned(record)
            print('局部研究服务已停止' if record else '没有可验证的局部研究服务');return
        if record and record['build']!=build_tag(enhanced, monochrome_reference=monochrome,
                                                 consistent_video_colors=args.consistent_video_colors or args.course_final,
                                                 **({'course_final': True} if args.course_final else {})):
            stop_owned(record)
            deadline=time.monotonic()+10
            while pid_alive(record['pid']) and time.monotonic()<deadline:time.sleep(.1)
            if pid_alive(record['pid']):raise RuntimeError('旧版服务正在结束，请稍后重试')
            record=None
        previous=saved_session(data)
        if record is None:
            if previous is None or not pid_alive(previous['pid']):
                try:previous=json.loads(pending.read_text(encoding='utf-8'))
                except (OSError,ValueError):previous=None
            if previous and type(previous.get('pid')) is int and pid_alive(previous['pid']):
                if notify:
                    print('映色正在加载本机资源，请稍候，无须重复打开。', flush=True)
                deadline=time.monotonic()+wait_seconds
                while time.monotonic()<deadline and pid_alive(previous['pid']):
                    record=probe(data,enhanced)
                    if record:break
                    time.sleep(.2)
                if record is None and pid_alive(previous['pid']):raise RuntimeError('已记录的研究进程仍在运行；服务未通过验证，不会重复启动')
        if record is None:
            if notify:
                print('正在载入调色模型和显卡运行库。首次读取可能需要一分钟，请保留本窗口。', flush=True)
            with (data/'workbench.log').open('ab') as log:
                command=[sys.executable,str(Path(__file__).with_name('spatial_workbench.py')),'--data-dir',str(data)]+mode_flags
                child=subprocess.Popen(command,cwd=ROOT,
                    stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONUTF8='1'),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            temporary=pending.with_suffix('.tmp');temporary.write_text(json.dumps(dict(pid=child.pid)),encoding='utf-8');os.replace(temporary,pending)
            start=time.monotonic()
            deadline=start+wait_seconds
            reminder=start+12
            while time.monotonic()<deadline:
                if notify and time.monotonic() >= reminder:
                    print(f'仍在启动，已等待 {int(time.monotonic()-start)} 秒。完成后会打开本地页面。', flush=True)
                    reminder+=15
                record=probe(data,enhanced)
                if record:break
                if child.poll() is not None:raise RuntimeError(f'研究版启动失败，详见{data}/workbench.log')
                time.sleep(.2)
            if record is None:raise RuntimeError('服务仍在启动，不重复启动；请稍后重试')
        pending.unlink(missing_ok=True);print(record['url'])
        if not args.check:
            if notify:
                print('映色已就绪。若没有自动打开，请复制上方地址到浏览器。', flush=True)
            webbrowser.open(record['url'])


if __name__=='__main__':
    try:main()
    except Exception as exc:print(str(exc),file=sys.stderr);raise SystemExit(1)
