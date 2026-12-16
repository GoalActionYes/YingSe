"""Independent loopback spatial-grading app, preserving the stable editor UI."""
import argparse
import base64
import io
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import zipfile
import zlib
from http.server import ThreadingHTTPServer
import numpy as np
from PIL import Image
from canonical_model import ROOT
sys.path.insert(0,str(ROOT))
from aligned_spatial import cube_encoding_for
from reference_color_app.server import Handler,WEB,RequestError,png,public_metadata,public_media
from reference_color_app.preview import PreviewFrames
from reference_color_app.storage import _json
from reference_color_app.adjustments import normalize,transform
from spatial_render import SpatialEngine,finish_spatial
from spatial_store import SpatialStore
from spatial_video_color import ConsistentVideoColorStore, CourseVideoColorStore
from spatial_jobs import SpatialJobs, validate_mp4_quality
from spatial_build import build_tag
from spatial_video_playback import stream_mp4
from temporal_grid import normalize_video_cut_frames
from reference_black_padding import toggle_reference_padding


def _course_preview_png(rgb):
    # Only the downsampled loopback preview uses this compression level.
    # Exported PNGs and the original editor keep their own encoding policy.
    image = Image.fromarray(rgb)
    if image.width > 1440 or image.height > 960:
        return png(rgb)
    out = io.BytesIO()
    image.save(out, format='PNG', compress_level=1)
    return 'data:image/png;base64,' + base64.b64encode(out.getbuffer()).decode('ascii')


def strength_preview_script(js):
    def once(old,new):
        nonlocal js
        if js.count(old)!=1:raise ValueError('强度预览脚本发生变化，需重新适配')
        js=js.replace(old,new)
    once('const status =',"""const fastStrength=window.SpatialStrengthPreview?new window.SpatialStrengthPreview({
      target:$('after'),
      current:()=>({mapping:state.mapping,generation:state.generation,strength:effectiveStrength(),neutral:controls.count()===0,version:manualVersion,adjustments:controls.snapshot()}),
      onPaint:()=>{$('after-placeholder').hidden=true;$('preview-state').textContent=controls.count()?`微调 ${controls.count()} 项 · 预览中`:`强度 ${Math.round(effectiveStrength()*100)} · 预览中`;}
    }):{clear(){},render(){return false;},needsBasis(){return false;},accept(){},serverApplied(){}};
    const status =""")
    once('++state.generation; ++pickVersion;','fastStrength.clear(); ++state.generation; ++pickVersion;')
    once('function requestPreview() {','function requestPreview() {\n  fastStrength.render();')
    once('function strengthChanged(){','function strengthChanged(){ fastStrength.render();')
    once("window.addEventListener('manual-change',()=>{","window.addEventListener('manual-change',()=>{ fastStrength.render();")
    once('interactive:true});','interactive:true,include_basis:fastStrength.needsBasis(request.mapping,request.generation)});')
    check='      if(request.generation!==state.generation || request.mapping!==state.mapping || request.strength!==effectiveStrength() || request.manualVersion!==manualVersion)continue;'
    once(check,"      if(result.basis && request.generation===state.generation && request.mapping===state.mapping)fastStrength.accept(request.mapping,request.generation,result.before,result.basis);\n"+check)
    once("      image('before',result.before);image('after',result.after);","      fastStrength.serverApplied(); image('before',result.before);image('after',result.after);")
    once('} catch(error) {if(request.generation', '} catch(error) {if(request.generation===state.generation && request.mapping===state.mapping)fastStrength.clear();if(request.generation')
    return js


def video_playback_assets(html, js):
    display = '<div class="status" id="status"'
    if html.count(display) != 1:
        raise ValueError('视频成片显示入口发生变化，需重新适配')
    player = ('<section class="video-review" id="export-video-review" aria-labelledby="export-video-title" hidden>'
              '<h3 id="export-video-title">播放调色成片</h3>'
              '<video id="export-video-playback" controls preload="metadata" playsinline></video>'
              '<p id="export-video-error" hidden>无法在此播放，请使用完成文件下载。</p></section>\n')
    html = html.replace(display, player + display)
    changes = {
        'function invalidateExport() {':
            'function invalidateExport() {\n  clearExportPlayback();',
        "state.job='starting';state.exportStale=false;":
            "clearExportPlayback();state.job='starting';state.exportStale=false;",
        "$('result-links').hidden=false;}else{":
            "$('result-links').hidden=false;if(job.kind==='mp4')showExportPlayback(id);}else{",
    }
    for before, after in changes.items():
        if js.count(before) != 1:
            raise ValueError('视频成片状态脚本发生变化，需重新适配')
        js = js.replace(before, after)
    js += '''
function clearExportPlayback() {
  $('export-video-review').hidden=true;
  const video=$('export-video-playback');
  if(!video.hasAttribute('src'))return;
  video.pause();
  video.removeAttribute('src');
  video.load();
}
function showExportPlayback(id) {
  $('export-video-error').hidden=true;
  $('export-video-playback').src='/api/jobs/'+id+'/play';
  $('export-video-review').hidden=false;
}
$('export-video-playback').addEventListener('error',()=>{
  if(!$('export-video-review').hidden)$('export-video-error').hidden=false;
});
'''
    return html, js


def video_cut_assets(html, js):
    marker = '<section class="video-review" id="export-video-review"'
    controls = '''<details id="video-cut-tools" class="video-cut-tools" hidden>
  <summary>切镜标记</summary>
  <p>在新镜头开始处重置调色平滑，避免沿用上一镜头的颜色。</p>
  <div class="time-row">
    <label for="cut-time">时间（秒）</label>
    <input id="cut-time" type="number" min="0" step="any">
    <button id="cut-use-preview" type="button" class="quiet">使用预览时刻</button>
    <button id="cut-add" type="button" class="secondary">添加</button>
  </div>
  <p id="cut-message" role="status"></p>
  <ul id="cut-list" aria-label="已标记的切镜"></ul>
</details>
'''
    if html.count(marker) != 1:
        raise ValueError('切镜标记入口发生变化，需重新适配')
    html = html.replace(marker, controls + marker)
    hooks = {
        'function setButtons() {':
            "function setButtons() {\n  $('video-cut-tools').hidden=state.target?.kind!=='video';",
        'function showMedia(which, record) {':
            "function showMedia(which, record) {\n  if(which==='target' && state.target?.id!==record.id)resetVideoCuts();",
        "...cubeEncodingSettings($('format').value)}}};":
            "...cubeEncodingSettings($('format').value),...videoCutSettings($('format').value)}}};",
        "...cubeEncodingSettings(kind)});":
            "...cubeEncodingSettings(kind),...videoCutSettings(kind)});",
        "state.mapping=project.mapping_id;$('strength').value":
            "setVideoCuts(project.output_settings.video_cut_frames ?? []);\n    state.mapping=project.mapping_id;$('strength').value",
    }
    for before, after in hooks.items():
        if js.count(before) != 1:
            raise ValueError('切镜设置脚本发生变化，需重新适配')
        js = js.replace(before, after)
    js += '''
function videoCutSettings(kind) {
  const frames=state.videoCutFrames ?? [];
  return ['mp4','mov'].includes(kind) && frames.length ? {video_cut_frames:[...frames]} : {};
}
function setVideoCuts(frames) {
  state.videoCutFrames=frames;
  const list=$('cut-list');
  list.replaceChildren();
  for(const frame of frames) {
    const item=document.createElement('li');
    const label=`${(frame/30).toFixed(3)} 秒 · 帧 ${frame}`;
    const remove=document.createElement('button');
    remove.type='button';
    remove.className='quiet';
    remove.textContent='移除';
    remove.setAttribute('aria-label','移除切镜 '+label);
    remove.addEventListener('click',()=>{
      changeVideoCuts(state.videoCutFrames.filter(value=>value!==frame),'已移除 '+label);
      $('cut-add').focus();
    });
    item.append(label,remove);
    list.append(item);
  }
}
function resetVideoCuts() {
  setVideoCuts([]);
  $('cut-time').value='';
  $('cut-message').textContent='';
}
function changeVideoCuts(frames, message) {
  setVideoCuts(frames);
  $('cut-message').textContent=message;
  invalidateExport();
  scheduleSave();
}
function addVideoCut() {
  if(state.target?.kind!=='video')return;
  const input=$('cut-time');
  const time=input.valueAsNumber;
  const duration=state.target.metadata.duration_seconds;
  const frame=Math.round(time*30);
  if(!Number.isSafeInteger(frame) || frame<1 || time>=duration || frame/30>=duration) {
    $('cut-message').textContent='请输入视频范围内的切镜时间，首帧已自动重置。';
    return;
  }
  const frames=state.videoCutFrames ?? [];
  if(frames.includes(frame)) {
    $('cut-message').textContent='这个切镜已标记。';
    return;
  }
  changeVideoCuts([...frames,frame].sort((a,b)=>a-b),'已标记切镜，导出时生效。');
}
$('cut-use-preview').addEventListener('click',()=>{
  $('cut-time').value=$('frame-time').value;
  $('cut-time').focus();
});
$('cut-add').addEventListener('click',addVideoCut);
$('cut-time').addEventListener('keydown',event=>{
  if(event.key==='Enter')addVideoCut();
});
'''
    return html, js


def reference_padding_assets(html, js):
    anchor = '<div class="strength-row">'
    if html.count(anchor) != 1:
        raise ValueError('参考图工具入口发生变化，需重新适配')
    html = html.replace(anchor, '<button id="reference-black-padding" class="quiet" type="button" hidden>'
                        '去掉参考黑边</button>\n' + anchor)
    replacements = {
        "$('analyze').disabled=!state.target || !state.reference || waiting;":
            "const padding=$('reference-black-padding');padding.hidden=!state.reference;\n"
            "  padding.disabled=waiting;\n"
            "  padding.textContent=state.reference?.metadata?.uncropped_reference_id"
            "?'恢复参考原图':'去掉参考黑边';\n"
            "  $('analyze').disabled=!state.target || !state.reference || waiting;",
        "function invalidate(message='素材已更改，等待分析。')":
            "function invalidate(message='素材已更改，等待分析。',keepHistory=false)",
        "controls.clearSample();controls.resetHistory(); state.mapping=null;":
            "controls.clearSample();if(keepHistory!==true)controls.resetHistory(); state.mapping=null;",
        "async function analyze(){": "async function analyze(keepHistory=false){",
        "invalidate('正在分析两份素材并生成颜色映射，请稍候…');":
            "invalidate('正在分析两份素材并生成颜色映射，请稍候…',keepHistory);",
    }
    for before, after in replacements.items():
        if js.count(before) != 1:
            raise ValueError('参考图工具脚本发生变化，需重新适配')
        js = js.replace(before, after)
    handler = Path(__file__).with_name('reference_black_padding.js').read_text(encoding='utf-8')
    return html, js + '\n' + handler


def live_strength_assets(html, js):
    anchor = '<section class="video-review" id="export-video-review"'
    markup = '''<section id="live-video-panel" class="live-video" hidden aria-label="播放时调整强度">
  <button id="live-video-prepare" class="secondary" type="button">准备播放预览</button>
  <p>播放时拖动右侧「强度」滑杆可即时预览参考调色。手动微调和原尺寸效果以正式导出为准。</p>
  <p id="live-video-message" role="status"></p>
  <div id="live-video-player" hidden>
    <video id="live-video-source" preload="auto" playsinline></video>
    <canvas id="live-video-canvas" aria-label="视频调色预览"></canvas>
    <div class="time-row">
      <button id="live-video-play" class="secondary" type="button">播放</button>
      <input id="live-video-time" type="range" min="0" step="any" value="0" aria-label="预览播放进度">
    </div>
  </div>
</section>
'''
    if html.count(anchor) != 1:
        raise ValueError('视频实时预览入口发生变化')
    html = html.replace(anchor, markup + anchor)
    for name in ('setButtons', 'invalidateExport'):
        hook = f'function {name}() {{'
        if js.count(hook) != 1:
            raise ValueError('视频实时预览的状态入口发生变化')
        js = js.replace(hook, hook + '\n  window.strengthVideo?.sync();')
    script = Path(__file__).with_name('spatial_live_strength.js').read_text(encoding='utf-8')
    return html, js + '\n' + script


def assets(enhanced=False, *, consistent_video_colors=False):
    html=(WEB/'index.html').read_text(encoding='utf-8')
    html=html.replace('<title>映色 · 参考图调色</title>','<title>映色 · 局部参考调色研究版</title>')
    cube_option = '<option value="cube">.cube · 颜色映射</option>'
    if html.count(cube_option) != 1:
        raise ValueError('界面导出选项发生变化，需重新适配')
    html = html.replace(cube_option, '<option value="cube" data-fixed-cube hidden disabled>.cube · 同画面调色</option>'
                        if enhanced else '')
    if enhanced:
        html = html.replace('<p class="export-note" id="export-note">',
                            '<div id="cube-encoding-row" class="export-row" hidden>'
                            '<label for="cube-encoding">色表编码</label>'
                            '<select id="cube-encoding"><option value="srgb">sRGB</option>'
                            '<option value="rec709-gamma24">Rec.709 Gamma 2.4</option></select></div>'
                            '<p class="export-note" id="fixed-cube-status" role="status" hidden></p>'
                            '<p class="export-note" id="export-note">')
    html=html.replace('映色 · 1.3 可撤销调色','映色 · 局部参考调色（课程研究）')
    html=html.replace('本地独立实现 · 算法一致性仍在验证','本地课程研究 · 空间自适应调色')
    html=html.replace('图片保留原分辨率；.cube 包含当前强度。','图片保留原尺寸；视频导出为30fps。局部效果请导出图片或视频。')
    html=html.replace('分析帧','预览帧')
    js=(WEB/'app.js').read_text(encoding='utf-8').replace('图片、视频和 CUBE 导出','当前已选的导出格式').replace('导出使用相同映射与当前强度','导出区显示当前可用格式')
    js=js.replace('原尺寸视频（奇数边补齐偶数）；H.264 / AAC 有损编码，保留首条可用音轨。','局部调色视频 · 统一30fps（可补帧／丢帧）；原尺寸，奇数边补齐偶数；H.264 / AAC 有损编码，保留首条可用音轨。')
    restore_line="$('diagnostics').href='/api/diagnostics/'+state.mapping;$('diagnostics').hidden=false;setButtons();requestPreview();"
    if js.count(restore_line)!=1:raise ValueError('工程恢复脚本发生变化，需重新适配')
    js=js.replace(restore_line,"""if(project.needs_analysis){
      $('diagnostics').hidden=true;setButtons();
      await Promise.all([showFrame('target'),showFrame('reference')]);
      if(gen!==state.generation)return;
      status('素材和微调已恢复，正在重新分析更新后的调色效果。','busy');
      await analyze();return;
    }
    """+restore_line)
    if enhanced:
        mp4_option = '<option value="mp4">'
        if html.count(mp4_option) != 1:
            raise ValueError('视频导出选项发生变化，需重新适配')
        html = html.replace(mp4_option, '<option value="mov" hidden disabled>MOV · ProRes 422 HQ</option>' + mp4_option)
        html=html.replace('局部参考调色研究版','自适应参考调色研究版').replace('局部参考调色（课程研究）','自适应参考调色（课程研究）')
        html=html.replace('图片保留原尺寸；视频导出为30fps。局部效果请导出图片或视频。','图片保留原尺寸；视频以30fps导出并平滑色彩过渡，静帧预览可能略有差异。')
        if html.count('<script src="/app.js" defer></script>')!=1:raise ValueError('预览脚本入口发生变化')
        html=html.replace('<script src="/app.js" defer></script>','<script src="/spatial-strength-preview.js" defer></script><script src="/app.js" defer></script>')
        js=strength_preview_script(js)
        html,js=video_playback_assets(html,js)
        html,js=video_cut_assets(html,js)
        html,js=reference_padding_assets(html,js)
        html,js=live_strength_assets(html,js)
    if consistent_video_colors:
        html = html.replace('</title>', ' · 视频颜色一致试用</title>', 1)
    result={'/':(html.encode(),'text/html; charset=utf-8'),'/app.js':(js.encode(),'application/javascript; charset=utf-8')}
    if enhanced:
        stylesheet=(WEB/'styles.css').read_bytes()
        stylesheet += (b'\n.video-review{padding:0 16px 12px}.video-review h3{font-size:13px;margin:8px 0}'
                       b'.video-review video{display:block;width:100%;max-height:420px;background:#151515}'
                       b'.video-review p{font-size:12px;margin:8px 0}\n'
                       b'.video-cut-tools{padding:10px 14px;border-top:1px solid var(--line)}'
                       b'.video-cut-tools summary{cursor:pointer;width:fit-content}'
                       b'.video-cut-tools p,.video-cut-tools ul{font-size:11px;color:#b8b8b8}'
                       b'.video-cut-tools p:empty,.video-cut-tools ul:empty{display:none}'
                       b'.video-cut-tools .time-row{flex-wrap:wrap}'
                       b'.video-cut-tools li button{margin-left:12px}\n'
                       b'.live-video{padding:10px 14px;border-top:1px solid var(--line)}'
                       b'.live-video p{font-size:11px;color:#b8b8b8}.live-video p:empty{display:none}'
                       b'.live-video video{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}'
                       b'.live-video canvas{display:block;max-width:100%;max-height:360px;margin:0 auto 8px}'
                       b'.live-video input[type=range]{flex:1}\n')
        result['/styles.css']=(stylesheet,'text/css; charset=utf-8')
        for name in ['strength-preview','manual-worker','manual-preview']:
            result['/spatial-'+name+'.js']=(Path(__file__).with_name('spatial_'+name.replace('-','_')+'.js').read_bytes(),'application/javascript; charset=utf-8')
    return result


class SpatialHandler(Handler):
    def analysis_extra_fields(self, record):
        return {'fixed_cube_supported': self.server.store.supports_fixed_cube(record)}

    def export_extra_fields(self):
        if getattr(self.server, 'course_final', False):
            return ('cube_encoding', 'video_cut_frames', 'mp4_quality')
        return ('cube_encoding', 'video_cut_frames') if self.server.variant=='multiref-temporal-v1' else ('cube_encoding',)

    def project_extra_fields(self):
        return self.export_extra_fields() + (('look',) if self.server.course_final else ())

    def normalize_project_extras(self, settings):
        if 'look' in settings:
            look = settings['look']
            if (not isinstance(look, dict) or set(look) != {'key', 'mix'} or
                    not isinstance(look['key'], str) or len(look['key']) > 32 or
                    type(look['mix']) is not int or not 0 <= look['mix'] <= 100):
                raise ValueError('预设强度无效')
        if 'mp4_quality' in settings:
            validate_mp4_quality(settings['kind'], settings['mp4_quality'])
        if 'cube_encoding' in settings:
            settings['cube_encoding'] = cube_encoding_for(settings['kind'], settings['cube_encoding'])
        if 'video_cut_frames' in settings:
            cuts = normalize_video_cut_frames(settings['video_cut_frames'])
            if settings['kind'] not in ('mp4', 'mov'):
                raise ValueError('切镜标记仅用于视频导出。')
            settings['video_cut_frames'] = cuts

    def download_filename(self, job, source, artifact):
        if job.get('cube_encoding') == 'rec709-gamma24':
            extension = 'json' if artifact == 'report' else 'cube'
            return f"{Path(source['name']).stem}-映色-rec709-gamma24.{extension}"
        return super().download_filename(job, source, artifact)

    def handle_route(self,method):
        self.guard()
        if method=='GET' and self.path in self.server.assets:
            body,mime=self.server.assets[self.path];return self.send_bytes(body,mime)
        if method=='GET' and self.path=='/api/health':
            return self.json(dict(app='spatial-reference-workbench',version=1,pid=os.getpid(),build=self.server.build_tag,variant=self.server.variant,instance=hashlib.sha256(str(self.server.store.root).encode()).hexdigest(),active_exports=len(self.server.manager.active_jobs()),consistent_video_colors=self.server.consistent_video_colors,
                                  **({'course_final': True} if self.server.course_final else {})))
        if method == 'POST' and self.server.course_final:
            if self.path == '/api/looks':
                return self.json(self.server.store.library(self.body(('action',), ('key','name','basic'))))
            if self.path == '/api/source-grade':
                body = self.body(('target_id', 'time_seconds'))
                record = self.server.store.source_mapping(self.identifier(body['target_id']), self.number(body['time_seconds']))
                return self.json(dict(mapping_id=record['id'], analysis_time=record['analysis_time'],
                                      metadata=public_metadata(record['diagnostics']['inputs']['target']['metadata']),
                                      course=record['diagnostics']['course'], fixed_cube_supported=True))
            if self.path == '/api/course-mov':
                from course_preflight import check_mov
                data = self.body(('media_id',))
                return self.json(check_mov(self.server.store.get_media(self.identifier(data['media_id']))))
            if self.path == '/api/course-example':
                from course_examples import load
                return self.json(load(self.server.store, self.body(('kind',))['kind']))
            if self.path == '/api/analyze':
                data = self.body(('target_id', 'reference_id'), ('time_seconds', 'strategy', 'auto_frame'))
                record = self.server.store.analyze(
                    self.identifier(data['target_id']), self.identifier(data['reference_id']),
                    self.number(data.get('time_seconds', 0)), strategy=data.get('strategy', 'spatial'),
                    auto_frame=data.get('auto_frame', 'time_seconds' not in data))
                meta = record['diagnostics']['inputs']['target']['metadata']
                return self.json(dict(mapping_id=record['id'], analysis_time=record['analysis_time'],
                                      metadata=public_metadata(meta), course=record['diagnostics']['course'],
                                      **self.analysis_extra_fields(record)))
        parts=self.path.strip('/').split('/')
        if (method=='GET' and len(parts)==4 and parts[:2]==['api','jobs'] and parts[3]=='play'
                and self.server.variant=='multiref-temporal-v1'):
            identifier=self.identifier(parts[2])
            manager=self.server.manager
            if manager.get_job(identifier)['kind']!='mp4':raise RequestError(404,'没有可播放的视频')
            return stream_mp4(self,manager.result_file(identifier))
        if method=='POST' and self.path=='/api/video-strength-preview' and self.server.variant=='multiref-temporal-v1':
            data = self.body(('mapping_id', 'media_id'), ('video_cut_frames',))
            manager = self.server.manager
            with self.server.operation_lock:
                if self.server.stopping:
                    raise RequestError(409, '服务正在关闭')
                identifier = manager.start_export(
                    self.identifier(data['mapping_id']), self.identifier(data['media_id']), 1, 'mp4',
                    video_cut_frames=data.get('video_cut_frames', ()), strength_preview=True,
                )
            return self.json(self.job_public(manager.get_job(identifier)), 202)
        if method=='GET' and len(parts)==3 and parts[:2]==['api','projects']:
            store=self.server.store
            identifier=json.loads((store.root/'latest-project.json').read_text(encoding='utf-8'))['project_id'] if parts[2]=='latest' else parts[2]
            project=json.loads(store._record('projects',self.identifier(identifier)).read_text(encoding='utf-8'))
            record=project['mapping'];target=store.get_media(record['target_id'])
            reference=store.get_media(record['reference_id']) if record['reference_id'] else None
            # Owned-source integrity failures must not be masked as an outdated model.
            needs_analysis=False
            try:store.get_prepared(record['id'])
            except (ValueError,OSError,KeyError,EOFError,zipfile.BadZipFile,zlib.error):needs_analysis=True
            return self.json(dict(id=project['id'],mapping_id=None if needs_analysis else record['id'],needs_analysis=needs_analysis,
                strength=project['strength'],output_settings=project['output_settings'],analysis_time=record['analysis_time'],
                target=public_media(target),reference=public_media(reference) if reference else None,
                fixed_cube_supported=not needs_analysis and store.supports_fixed_cube(record),
                **({'course': record['diagnostics'].get('course')} if self.server.course_final else {})))
        if method=='POST' and self.path=='/api/reference-black-padding' and self.server.variant=='multiref-temporal-v1':
            data=self.body(('reference_id',))
            store=self.server.store
            reference=store.get_media(self.identifier(data['reference_id']))
            if reference['kind']!='image':raise RequestError(400,'参考素材必须是图片')
            result,rows=toggle_reference_padding(store,reference)
            return self.json(dict(media=public_media(result),rows_per_edge=rows))
        if method=='POST' and self.path=='/api/frame':
            data=self.body(('media_id',),('time_seconds',));source=self.server.store.get_media(self.identifier(data['media_id']))
            rgb,meta=self.server.store.decode(source,self.number(data.get('time_seconds',0)))
            return self.json(dict(image=png(rgb),metadata=public_metadata(meta)))
        if method=='POST' and self.path=='/api/preview':
            data=self.body(('mapping_id','strength'),('adjustments','interactive','include_basis'));interactive=data.get('interactive',False);include_basis=data.get('include_basis',False)
            if type(interactive)!=bool or type(include_basis)!=bool:raise RequestError(400,'交互预览标记无效')
            identifier=self.identifier(data['mapping_id']);strength=self.number(data['strength'],1);store=self.server.store
            record=store.get_mapping_record(identifier);source=store.get_media(record['target_id'])
            def load():
                rgb,meta=store.decode(source,record['analysis_time']);image=Image.fromarray(rgb)
                image.thumbnail((960,640) if interactive else (1440,960),Image.Resampling.BILINEAR)
                if self.server.course_final:
                    from course_tone.guard import bars
                    h,w = rgb.shape[:2]
                    edges = bars(rgb)
                    scale = (image.height/h, image.height/h, image.width/w, image.width/w)
                    meta = dict(meta, preview_matte=[round(v*s) for v,s in zip(edges,scale)])
                return np.array(image),meta
            encode = _course_preview_png if self.server.course_final and interactive else png
            rgb,meta,before=self.server.preview_frames.get((source['id'],source['sha256'],record['analysis_time'],interactive),load,encode)
            if self.server.course_final:
                from course_tone.guard import protect
                edges = meta['preview_matte']
            if include_basis:
                full=store.render(identifier,rgb,1,None,preview=True,verified_target=source)
                if self.server.course_final and any(edges):
                    full = protect(rgb,full.copy(),edges)
                after=finish_spatial(rgb,full,strength,data.get('adjustments'))
            else:after=store.render(identifier,rgb,strength,data.get('adjustments'),preview=True,verified_target=source)
            if self.server.course_final:
                after = protect(rgb,after,edges)
            result=dict(mapping_id=identifier,strength=strength,before=before,after=encode(after),metadata=public_metadata(meta),preview_renderer='spatial-cuda')
            if self.server.course_final:
                result['preview_renderer'] = record['diagnostics']['course']['route']
            if include_basis:
                payload = result['after'] if self.server.course_final and np.array_equal(full, after) else encode(full)
                result['basis']=dict(version=1,width=rgb.shape[1],height=rgb.shape[0],full=payload)
                if self.server.course_final and any(edges):
                    result['basis']['matte'] = edges
            return self.json(result)
        if method=='POST' and self.path=='/api/curve-sample':
            data=self.body(('mapping_id','strength','x','y'),('adjustments',));store=self.server.store
            identifier=self.identifier(data['mapping_id']);record=store.get_mapping_record(identifier);source=store.get_media(record['target_id'])
            x,y=self.number(data['x'],1),self.number(data['y'],1);rgb,_=store.decode(source,record['analysis_time'])
            settings=normalize(data.get('adjustments'));settings['curves']['enabled']=False
            graded=store.render(identifier,rgb,self.number(data['strength'],1),settings,preview=False,verified_target=source)
            px=min(rgb.shape[1]-1,int(x*rgb.shape[1]));py=min(rgb.shape[0]-1,int(y*rgb.shape[0]));value=graded[py,px].astype(float)/255
            curves=normalize(data.get('adjustments'))['curves'];points=np.asarray(curves['rgb'])
            channels=np.interp(value,points[:,0],points[:,1]) if curves['enabled'] else value
            return self.json(dict(rgb=value.tolist(),channels=channels.tolist(),pixel=[px,py]))
        return super().handle_route(method)


class _CourseHTTPServer(ThreadingHTTPServer):
    def server_close(self):
        try:
            super().server_close()
        finally:
            decoder = getattr(getattr(self, 'store', None), 'decoder_checksum', None)
            if decoder is not None:
                decoder.close()


def make_spatial_workbench(root,port=0,engine=None,enhanced=False,*,monochrome_reference=False,
                           consistent_video_colors=False, course_final=False):
    if any(type(mode) is not bool for mode in (enhanced, monochrome_reference, consistent_video_colors, course_final)):
        raise ValueError('Expected explicit workbench modes')
    if course_final:
        enhanced = monochrome_reference = consistent_video_colors = True
    if monochrome_reference and not enhanced:
        raise ValueError('Black-and-white reference requires the enhanced workbench')
    if consistent_video_colors and not enhanced:
        raise ValueError('Consistent video colors require the enhanced workbench')
    engine=engine if engine is not None else SpatialEngine('multiref-v1' if enhanced else 'app8')
    server_type = _CourseHTTPServer if course_final else ThreadingHTTPServer
    server=server_type(('127.0.0.1',port),SpatialHandler);server.daemon_threads=True
    server.assets=assets(enhanced, consistent_video_colors=consistent_video_colors)
    store_type = CourseVideoColorStore if enhanced else SpatialStore
    if consistent_video_colors:
        store_type = ConsistentVideoColorStore
    server.course_final = course_final
    if course_final:
        from course_presets import PresetStore
        from course_assets import enrich
        server.assets = enrich(server.assets)
        store_type = PresetStore
    server.store = store_type(root, engine, monochrome_reference=monochrome_reference)
    server.manager=SpatialJobs(server.store, temporal=enhanced, mp4_srgb_transfer=consistent_video_colors)
    server.build_tag=build_tag(enhanced,monochrome_reference=monochrome_reference,
                               consistent_video_colors=consistent_video_colors, course_final=course_final)
    server.consistent_video_colors=consistent_video_colors
    server.variant='multiref-temporal-v1' if enhanced else 'app8'
    server.preview_frames=PreviewFrames();server.token=secrets.token_urlsafe(32);server.operation_lock=threading.RLock();server.stopping=False
    return server


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data-dir',type=Path);parser.add_argument('--port',type=int,default=0);parser.add_argument('--multiref',action='store_true')
    parser.add_argument('--monochrome-reference', action='store_true',
                        help='Enable exact black-and-white references in the enhanced workbench')
    parser.add_argument('--consistent-video-colors', action='store_true',
                        help='Use shared RGB8 quantization for explicitly tagged ten-bit SDR RGB video')
    parser.add_argument('--course-final', action='store_true',
                        help='Use the isolated final course application, including the optional estimated response')
    args=parser.parse_args()
    if args.course_final:
        args.consistent_video_colors = True
    monochrome = args.monochrome_reference or args.consistent_video_colors
    enhanced = args.multiref or monochrome
    default_data = 'spatial-multiref' if enhanced else 'spatial-reference'
    if monochrome:
        default_data = 'spatial-monochrome-reference'
    if args.consistent_video_colors:
        default_data = 'spatial-consistent-video-colors'
    if args.course_final:
        default_data = 'spatial-course-final'
    directory = args.data_dir or ROOT / 'dev-data' / default_data
    server=make_spatial_workbench(directory,args.port,enhanced=enhanced,monochrome_reference=monochrome,
                                  consistent_video_colors=args.consistent_video_colors, course_final=args.course_final)
    url=f'http://127.0.0.1:{server.server_address[1]}'
    _json(server.store.root/'session.json',dict(url=url,pid=os.getpid(),token=server.token,app='spatial-reference-workbench'))
    print(url,flush=True)
    try:server.serve_forever()
    finally:server.server_close()


if __name__=='__main__':main()
