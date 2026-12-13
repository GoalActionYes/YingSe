"""Assemble the local rehearsal and verify copies. Keeps the course checkout external."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PANEL = ROOT/'outputs/2026-12-12-映色跨场景30组'
OLD = ROOT/'outputs/2026-12-09-映色实拍交接验收'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


class Links(HTMLParser):
    def __init__(self, folder):
        super().__init__()
        self.folder = folder
        self.count = 0

    def handle_starttag(self, tag, attrs):
        for key,value in attrs:
            if key in ('src','href') and not value.startswith('#'):
                p = self.folder/value.split('#')[0]
                if not p.is_file():
                    raise FileNotFoundError(p)
                self.count += 1


def build(out, checkout):
    launcher = checkout/'00-从这里开始/16-打开视频颜色一致试用版.cmd'
    for p in [launcher,launcher.with_name('15-打开映色课程版.cmd'),
              checkout/'.tools/adaptive-env/Scripts/python.exe']:
        if not p.is_file():
            raise FileNotFoundError(p)
    photos = read(out/'results.json')
    motion = read(out/'motion/results.json')
    handoff = read(out/'交接核验.json')
    evidence = dict(course=photos,motion=motion,replay=handoff)
    if not (photos['exact']==35 and motion['weights']==photos['weights'] and
            motion['build']==photos['build'] and len(motion['frame_mae'])==90 and
            max(motion['frame_mae'])<5 and handoff['frame_and_audio_gate_passed']):
        raise ValueError('Incomplete evidence')
    for f,h in handoff['files'].items():
        if digest(out/f)!=h or digest(OLD/f)!=h:
            raise ValueError(f)
    for r in photos['photos']:
        if digest(out/'photos'/(r['id']+'.png'))!=r['sha']:
            raise ValueError(r['id'])
    if digest(out/'motion/motion.mp4')!=motion['sha']:
        raise ValueError('motion')
    inputs = out/'演示输入'
    for target,source in [
        ('01-照片/目标帆船.png',PANEL/'A/T10.png'),
        ('01-照片/参考赛场.png',PANEL/'C/R04.png'),
        ('02-跨场景视频/目标视频.mp4',out/'target.mp4'),
        ('02-跨场景视频/参考赛场.png',PANEL/'C/R04.png'),
        ('03-同镜头交接/目标视频.mp4',out/'target.mp4'),
        ('03-同镜头交接/第1秒已调样帧.png',out/'reference.png')]:
        p = inputs/target
        p.parent.mkdir(parents=True,exist_ok=True)
        if not p.exists():
            shutil.copyfile(source,p)
        if digest(p)!=digest(source):
            raise ValueError(target)
    html = (HERE/'course_demo.html').read_text(encoding='utf8')
    links = Links(out)
    links.feed(html)
    (out/'0-从这里开始.html').write_text(html,encoding='utf8')
    only_task = html.split('<section id="test">')[1].split('<p>如需单独比较')[0]
    simple = html.split('<header>')[0]+'<h1>映色试用任务</h1>'+only_task[only_task.index('<aside>'):]
    (out/'2-给试用同学.html').write_text(simple+'<script>'+html.split('<script>')[1],encoding='utf8')
    cmd = ['@echo off','chcp 65001 >nul','setlocal',f'set "APP={launcher}"',
           'if not exist "%APP%" (echo 本机课程版目录有变化，请查看演示说明。 & pause & exit /b 1)',
           'if /i "%~1"=="--path-only" exit /b 0','call "%APP%"']
    (out/'1-打开映色课程版.cmd').write_text('\n'.join(cmd)+'\n',encoding='utf8',newline='\r\n')
    (out/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('Validated rehearsal files and',links.count,'links')


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]).resolve())
