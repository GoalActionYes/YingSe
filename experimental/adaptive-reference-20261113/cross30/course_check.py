"""Verify a separate checkout's course server against the frozen photo study.
Only uses a private, loopback HTTP instance with a new data directory.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import threading
from reference_color_app.media import ffmpeg_path
from temporal_grid import TemporalGrid
import time
from urllib.parse import quote
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

import numpy as np
from PIL import Image
from spatial_workbench import make_spatial_workbench
from reference_color_app.adjustments import normalize


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def save(p, value):
    p.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n', encoding='utf8')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rgb(p):
    with Image.open(p) as im:
        return np.asarray(im.convert('RGB'), dtype=np.int16)


def preview(url):
    return rgb(io.BytesIO(base64.b64decode(url.split(',', 1)[1])))


def run(server, panel, old, out, result, motion):
    prefix = f'http://127.0.0.1:{server.server_port}'
    local = build_opener(ProxyHandler({}))

    def api(path, body=None):
        if isinstance(body, Path):
            headers = {'Content-Type':'application/octet-stream','X-Filename':quote(body.name)}
            raw = body.read_bytes()
        else:
            headers = {'Content-Type':'application/json'}
            raw = json.dumps(body).encode() if body is not None else None
        with local.open(Request(prefix+path, data=raw, headers=headers), timeout=150) as r:
            return json.load(r) if r.headers.get_content_type()=='application/json' else r.read()

    def analyze(a, c, seconds=0):
        return api('/api/analyze', dict(target_id=a, reference_id=c, time_seconds=seconds))

    def send(a, m, ext, strength=1, **kw):
        return api('/api/export', dict(mapping_id=m, media_id=a, kind=ext, strength=strength, **kw))

    def export(a, m, path, strength=1, **kw):
        start = time.monotonic()
        if kw.pop('play',False):
            job = api('/api/video-strength-preview',dict(media_id=a, mapping_id=m))
        else:
            job = send(a, m, path.suffix[1:], strength, **kw)
        while job['status'] in ('queued','running'):
            check(time.monotonic()-start < 180, 'timeout')
            time.sleep(.08)
            job = api('/api/jobs/'+job['id'])
        check(job['status']=='done', job.get('error', 'job failed'))
        path.write_bytes(api(job['result_url']))
        elapsed = round(time.monotonic()-start, 3)
        return elapsed, api(job['report_url']) if job.get('report_url') else {}

    def rejected(a, m):
        try:
            send(a, m, 'cube')
        except HTTPError as error:
            check(error.code==400, error.code)
            return json.loads(error.read())['error']
        raise ValueError('unexpected CUBE export')

    def upload(p):
        return api('/api/media', p)['id']

    health = api('/api/health')
    check(health['consistent_video_colors'] and health['build']==read(old/'新版重跑核验.json')['health']['build'], 'build')
    result['build'] = health['build']
    result['weights'] = server.store.engine.checkpoint_sha
    audit = read(panel/'measured.json')['audit']
    check(result['weights']==audit['weights']['tuned'], 'different weights')
    check(sha(panel/'inputs.json')==audit['inputs'] and sha(panel/'m1/frozen.json')==audit['frozen'], 'inputs')
    frozen = read(panel/'m1/frozen.json')['outputs']
    check(len(api('/'))>1000, 'page')
    print('Build and weights verified', flush=True)
    if motion:
        def decode(path, *args):
            return subprocess.check_output([str(ffmpeg_path()), '-v','error','-xerror','-i',
                str(path),*args,'pipe:1'],timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)

        def frames(path,w,h,filt):
            raw = decode(path,'-an','-vf',filt,'-pix_fmt','rgb24','-f','rawvideo')
            check(len(raw)==90*w*h*3, 'frames')
            return np.frombuffer(raw,np.uint8).reshape(90,h,w,3)

        ref = panel/'C/R04.png'
        src = old/'target.mp4'
        check(sha(ref)==read(panel/'inputs.json')[9]['C'], 'motion reference')
        result.update(target=sha(src), reference=sha(ref))
        start = time.monotonic()
        a,c = upload(src), upload(ref)
        result['upload_s'] = round(time.monotonic()-start,3)
        start = time.monotonic()
        m = analyze(a,c,1)
        result['analysis_s'] = round(time.monotonic()-start,3)
        check(not m['fixed_cube_supported'], 'spatial')
        mid = m['mapping_id']
        result['rejection'] = rejected(a,mid)
        out_video = out/'motion.mp4'
        result['export_download_s'], report = export(a,mid,out_video)
        save(out/'motion-report.json',report)
        result['temporal'] = report['settings']['temporal']
        result['sha'] = sha(out_video)
        print('motion export complete', result['export_download_s'],flush=True)
        base = frames(src,640,360,'fps=30')
        graded = frames(out_video,640,360,'scale=in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24')
        result['audio_samples'] = len(decode(out_video,'-map','0:a:0','-c:a','pcm_s16le','-f','s16le'))//2
        check(result['audio_samples']>132000,'audio')
        reference = rgb(ref).astype('uint8')
        grid = TemporalGrid(relative_cut=True)
        scores = []
        for index,frame in enumerate(base):
            prepared = grid.smooth(server.store.engine.prepare(frame,reference),frame)
            expected = prepared.apply(frame)
            scores.append(round(float(np.abs(expected.astype(np.int16)-graded[index]).mean()),5))
        result['frame_mae'] = scores
        print('decoded',len(scores),'worst',max(scores),flush=True)
        play = out/'preview.mp4'
        result['prepare_preview_s'], _ = export(a,mid,play,play=True)
        pairs = frames(play,960,270,'null')
        result['preview_pair_change'] = round(float(np.abs(
            pairs[:,:,:480].astype(np.int16)-pairs[:,:,480:]).mean()),4)
        check(result['preview_pair_change']>1, 'identical preview')
        check(max(scores)<5,'temporal oracle')
        return
    result['photos'] = []
    folder = out/'photos'
    folder.mkdir()
    start = time.monotonic()
    for r in read(panel/'inputs.json'):
        k = r['id']
        src, ref = panel/'A'/(k+'.png'), panel/'C'/(r['ref']+'.png')
        original = panel/'m1'/k/'tuned.png'
        check(sha(src)==r['A'] and sha(ref)==r['C'] and sha(original)==frozen[k]['sha']['tuned'], k)
        a, c = upload(src), upload(ref)
        mapping = analyze(a, c)
        mid = mapping['mapping_id']
        path = folder/(k+'.png')
        sec, _ = export(a, mid, path)
        err = np.abs(rgb(path)-rgb(original))
        info = dict(id=k, fixed=mapping['fixed_cube_supported'], max=int(err.max()),
                    mae=round(float(err.mean()), 6), sha=sha(path))
        result['photos'].append(info)
        print(k, info['fixed'], info['max'], info['mae'], flush=True)
        if k=='T10':
            result['spatial_cube_rejection'] = rejected(a, mid)
            def view(value, settings=None):
                x = api('/api/preview', dict(mapping_id=mid, strength=value,
                        adjustments=settings, interactive=True))
                return preview(x['after']), preview(x['before'])
            zero, before = view(0)
            half, _ = view(.5)
            full, _ = view(1)
            check(np.array_equal(zero,before), 'original')
            residual = float(np.abs((zero+full)/2-half).max())
            check(residual<=1 and not np.array_equal(full,zero), 'strength')
            settings = normalize()
            settings['basic']['brightness'] = 15
            adjusted, _ = view(.5,settings)
            check(not np.array_equal(half,adjusted), 'manual')
            again, _ = view(.5)
            check(np.array_equal(again,half), 'reset')
            api('/api/projects', dict(mapping_id=mid, strength=.5,
                output_settings=dict(kind='png', clone_enabled=True, adjustments=settings)))
            restored = api('/api/projects/latest')
            check(restored['mapping_id']==mid and restored['strength']==.5, 'restore')
            extra = folder/'manual-test.png'
            export(a, mid, extra, .5, adjustments=settings)
            check(np.array_equal(rgb(extra),server.store.render(mid,rgb(src).astype('uint8'),.5,settings)),
                  'manual export')
            result['manual'] = dict(half_max_error=residual, restored=True, reset=True,
                                    rendered=True, size=list(full.shape))
    result['photo_workflow_seconds'] = round(time.monotonic()-start, 3)
    for file in ('target.mp4','reference.png'):
        shutil.copyfile(old/file, out/file)
    shutil.copyfile(Path(__file__).with_name('verify_handoff.py'),out/'verify_handoff.py')
    result['video'] = video = {}
    start = time.monotonic()
    a, c = upload(out/'target.mp4'), upload(out/'reference.png')
    video['upload_s'] = round(time.monotonic()-start, 3)
    wrong = analyze(a,c)
    check(not wrong['fixed_cube_supported'], 'wrong frame')
    video['wrong_frame'] = rejected(a,wrong['mapping_id'])
    start = time.monotonic()
    selected = analyze(a,c,1)
    video['analysis_s'] = round(time.monotonic()-start, 3)
    check(selected['fixed_cube_supported'], '1 s')
    for ext in ('cube','mov','mp4'):
        path = out/('yingse.'+ext)
        sec, report = export(a,selected['mapping_id'],path)
        save(out/(ext+'-report.json'), report)
        video[ext] = dict(export_download_s=sec, sha=sha(path), same=sha(path)==sha(old/path.name))
        print(ext,video[ext],flush=True)
    result['exact'] = sum(r['max']==0 for r in result['photos'])
    check(result['exact']==35, 'some photos differ')


def main():
    parser = argparse.ArgumentParser()
    for name in ('panel','old','out'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--motion', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    data = args.out/'.build'
    data.mkdir()
    start = time.monotonic()
    server = make_spatial_workbench(data/'state', enhanced=True, monochrome_reference=True,
                                    consistent_video_colors=True)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    result = dict(server_init_s=round(time.monotonic()-start,3))
    try:
        run(server, args.panel, args.old, args.out, result, args.motion)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        save(args.out/'results.json',result)


if __name__=='__main__':
    main()
