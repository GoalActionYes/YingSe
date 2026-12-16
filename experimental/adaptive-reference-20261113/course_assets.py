"""Append course controls only to the final profile, after other optional features."""
from pathlib import Path

BASE = Path(__file__).parent
MODES = """
<section class="course-modes" aria-label="参考调色方式">
  <div class="section-label">调色方式</div>
  <div id="course-switch" class="course-switch" role="group" aria-label="选择调色方式">
    <button id="course-spatial" aria-pressed="true">智能分区</button>
    <button id="course-tone" aria-pressed="false">统一风格</button>
  </div>
  <p id="course-hint">选好两份素材，自动检查是否来自同一画面。</p>
  <button id="course-compare" class="secondary" disabled>对比两种效果 ↗</button>
  <button type="button" id="course-cube" class="secondary" hidden disabled>选择 CUBE 导出</button>
  <details class="course-help"><summary>这三种方式怎么选？</summary>
    <p><b>智能分区</b>　不同位置分别调色。适合检查人物与背景的关系。局部变化请用成片保留。</p>
    <p><b>统一风格</b>　整张图或整段视频用同一套颜色规则。适合保持一致、导出 CUBE。留意现场光被误当成风格。</p>
    <p><b>同帧还原</b>　参考是原图或原视频某一帧的调色版时，校验通过后自动启用。裁切过的截图可能无法匹配。</p>
    <small>技术对应　智能分区用 13 号模型，统一风格用参考曲线。</small>
  </details>
</section>
<section class="course-cases" aria-label="实拍练习">
  <div class="section-label">快速体验</div>
  <button data-example="piano"><span>夜曲</span><small>冷暖迁移</small></button>
  <button data-example="surf"><span>潮汐</span><small>逆光层次</small></button>
  <button data-example="parrots"><span>鹦鹉</span><small>观察红黄羽毛降饱和后是否仍有层次</small></button>
  <button data-example="dusk"><span>暮色</span><small>跨镜头调色</small></button>
  <button data-example="movie"><span>电影同帧</span><small>同画面调色还原，非跨场景</small></button>
  <button data-example="street"><span>街影</span><small>暗部细节</small></button>
  <button data-example="beach"><span>海滩</span><small>胶片参考</small></button>
  <button data-example="harbor"><span>码头帆船</span><small>对比两种调色</small></button>
  <button data-example="sunset"><span>切镜</span><small>缩小版对比</small></button>
  <button data-example="person"><span>人物运动</span><small>自动定位</small></button>
  <button data-example="flowers"><span>窗边花朵</span><small>墙面偏色</small></button>
  <button data-example="failure"><span>保留原色</span><small>查看反例</small></button>
</section>
"""
ROUTE = """
<div class="course-route" aria-live="polite">
  <strong id="course-route">先选素材</strong><span id="course-detail">左侧选原片，右侧选参考。也可从快速体验开始。</span>
</div>
"""
MATCH = """
<button id="course-find" class="secondary" type="button">自动找帧</button>
<small id="course-match" role="status"></small>
"""
LIVE = """
<div class="time-row course-live-controls">
  <label for="course-strength">播放强度</label>
  <input type="range" id="course-strength" min="0" max="100" value="100">
  <output id="course-percent" for="course-strength">100%</output>
  <button class="secondary" type="button" id="course-hold" aria-pressed="false">按住看原片</button>
  <button class="quiet" type="button" id="course-use-time">用播放时刻</button>
</div>
"""
QUALITY = """
<p id="course-mov-hint" role="status" hidden></p>
<div class="export-row" id="course-quality-row" hidden>
  <label for="course-quality">MP4 画质</label>
  <select id="course-quality">
    <option value="fine" selected>高质量 · 文件较大</option>
    <option value="standard">标准 · 便于分享</option>
  </select>
</div>
"""
BOARD = """
<dialog id="course-board" aria-labelledby="course-heading">
  <div class="course-heading">
    <div><h2 id="course-heading">同一原片，两种调色</h2><p id="course-summary" role="status"></p></div>
    <button id="course-read" class="secondary" type="button" disabled>同点取色</button>
    <button id="course-zoom" class="secondary" aria-pressed="false" disabled>同步放大</button>
    <button id="course-close" class="quiet" type="button">关闭 ✕</button>
  </div>
  <div class="course-grid" id="course-grid">
    <figure><figcaption>原片 <output id="board-source-rgb"></output></figcaption><div><img id="board-source" alt="原片"></div></figure>
    <figure><figcaption>参考图</figcaption><div><img id="board-ref" alt="参考图"></div></figure>
    <figure><figcaption><span id="board-left-label">智能分区</span> <output id="board-left-rgb"></output></figcaption><div><img id="board-left" alt="第一种结果"></div></figure>
    <figure id="board-right-panel"><figcaption>统一风格 <output id="board-right-rgb"></output></figcaption><div><img id="board-right" alt="统一风格结果"></div></figure>
  </div>
  <div class="course-choice">
    <p id="course-foot">放大后在原片或结果上移动指针，可检查同一位置。</p>
    <button id="course-use-spatial" class="secondary" disabled>用智能分区</button>
    <button id="course-use-tone" class="secondary" disabled>用统一风格</button>
  </div>
</dialog>
"""


def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("课程版界面发生变化，需重新适配 " + old[:50])
    return text.replace(old, new, 1)


def studio_images(assets):
    """Use only fixed teaching stills. Never read user project media for the start screen."""
    from io import BytesIO
    from PIL import Image
    from course_examples import EXAMPLES, PHOTO_PAIRS, GALLERY, SHOWCASE, inputs

    def add(name, path, width):
        try:
            with Image.open(path) as frame:
                frame.thumbnail((width, width), Image.Resampling.LANCZOS)
                stream = BytesIO()
                frame.convert("RGB").save(stream, "JPEG", quality=93)
        except (OSError, ValueError):
            return
        assets["/studio-" + name + ".jpg"] = (stream.getvalue(), "image/jpeg")

    for name in (*PHOTO_PAIRS, *EXAMPLES):
        _, target, reference = inputs(name)
        add(name, target if target.suffix == ".png" else SHOWCASE/(("sunset" if name=="dusk" else name)+".jpg"), 520)
        add(name+"-ref", reference, 320)
    reel = SHOWCASE/"映色_实拍演示_32秒.mp4"
    if reel.is_file() and reel.stat().st_size < 48*1024*1024:
        assets["/showcase.mp4"] = (reel.read_bytes(), "video/mp4")
    # Frozen still only for the idle screen. Loading the example recomputes the grade.
    add("original", GALLERY/"T18/original.png", 1600)
    add("candidate", GALLERY/"T18/tuned.png", 1600)



def enrich(original):
    assets = original.copy()
    studio_images(assets)
    html = assets["/"][0].decode()
    js = assets["/app.js"][0].decode()
    for old, new in [
        ('class="section-label">目标素材</div>', 'class="section-label">① 选择要调色的原片</div>'),
        ('选择本地参考图片</span>', '② 选择想借用色调的参考图</span>'),
        ("映色 · 自适应参考调色研究版 · 视频颜色一致试用", "映色 · 参考调色"),
        ('<span class="project-title">参考图调色</span>', ''),
        ('<div class="demo-actions">', MODES+'<div class="demo-actions">'),
        ('<div class="preview-toolbar"', ROUTE+'<div class="preview-toolbar"'),
        ('<small id="actual-time">', MATCH+'<small id="actual-time">'),
        ('step="0.01" value="0" aria-label="预览帧时间', 'step="any" value="0" aria-label="预览帧时间'),
        ('<canvas id="live-video-canvas"', LIVE+'<canvas id="live-video-canvas"'),
        ('<div id="cube-encoding-row"', QUALITY+'<div id="cube-encoding-row"'),
        ('.cube · 同画面调色', '.cube · 全局色表'),
        ('本地课程研究 · 空间自适应调色', '本地课程研究 · 分区和全局调色'),
        ('自动生成颜色映射。', '自动生成调色预览。'),
        ("</body>", BOARD+"</body>"),
    ]:
        html = once(html, old, new)
    for old, new in [
        ("setButtons();restore();", ""),
        ("fastStrength.clear(); ++state.generation;", "window.course?.reset(); fastStrength.clear(); ++state.generation;"),
        ("\n}\nfunction invalidate(message=", "\n  window.course?.sync();\n}\nfunction invalidate(message="),
        ("'分析时间已更改，点击“应用此帧”更新颜色映射。');", "'分析时间已更改，点击“应用此帧”更新颜色映射。',true);"),
        ("status('画面已更新，即将自动分析。');autoAnalyze();", "status('画面已更新，即将自动分析。');await analyze(true,false);"),
        ("!state.mapping)return analyze();", "!state.mapping)return analyze(false,true);"),
        ("async function analyze(keepHistory=false){", "async function analyze(keepHistory=false,search=false){"),
        ("state.analyzing=true;setButtons();status('正在分析两份素材并生成颜色映射，请稍候…'",
         "state.analyzing=true;setButtons();status(search&&target.kind==='video'?'正在按画面结构找帧，并复核颜色关系…':'正在分析原片与参考…'"),
        ("reference_id:reference.id,time_seconds:Number($('frame-time').value)",
         "reference_id:reference.id,strategy:course.strategy(),auto_frame:search&&target.kind==='video',time_seconds:Number($('frame-time').value)"),
        ("state.mapping=result.mapping_id;state.fixedCube=", "state.mapping=result.mapping_id;course.receive(result);state.fixedCube="),
        ("$('analyze').addEventListener('click',analyze);", "$('analyze').addEventListener('click',()=>analyze(true,true));"),
        ("function cubeEncodingSettings(kind) {", "function cubeEncodingSettings(kind) {\n  if(kind==='mp4')return {mp4_quality:$('course-quality').value};"),
        ("const demo=await api('/api/demo',{kind})", "const demo=await api(['image','video'].includes(kind)?'/api/demo':'/api/course-example',{kind})"),
        ("state.fixedCube=project.fixed_cube_supported===true;", "state.fixedCube=project.fixed_cube_supported===true;course.receive(project);"),
        ("await analyze();return;", "await analyze(true,false);return;"),
        ("await analyze(true);", "await analyze(true,true);"),
        ("ctx.globalAlpha = effectiveStrength();", "ctx.globalAlpha = window.course?.holding() ? 0 : effectiveStrength();"),
    ]:
        js = once(js, old, new)
    js = once(js, "['result','original','compare']){", "['result','original','compare','wipe']){")
    for old, new in [
        ("record.width = output.settings.preview_panel_width;", "record.width = output.settings.preview_panel_width; video.dataset.rate = output.settings.fps;"),
        ("项目已保存在本机 · 重启可恢复", "已保存"),
        ("已恢复上次项目 · 映射缓存有效", "已恢复"),
        ("尚无可恢复的有效项目", ""),
        ("等待保存最新项目…", "保存中…"),
        ("正在保存最新项目…", "保存中…"),
        ("当前素材尚未分析", ""),
        ("$('export-area').scrollIntoView({behavior:'smooth',block:'nearest'});$('export-area').focus({preventScroll:true});",
         "window.openStudioExport();"),
        ("$('status').className='status '+type;", """$('status').className='status '+type;
          $('status').hidden=!type && message.startsWith('预览已更新');"""),
        ("$('live-video-player').hidden = false;", "$('live-video-player').hidden = false; window.setStudioPlayback(true);"),
        ("$('live-video-player').hidden = true;", "$('live-video-player').hidden = true; window.setStudioPlayback?.(false);"),
    ]:
        js = once(js, old, new)
    html = once(html, '<script src="/app.js"', '<script src="/spatial-manual-preview.js" defer></script><script src="/app.js"')
    for old, new in [
        ("function effectiveStrength(){return ", "function effectiveStrength(){if(!state.reference)return 0;return "),
        ("function autoAnalyze(){if(state.target && state.reference &&", "function autoAnalyze(){if(state.target &&"),
        ("if(!state.target || !state.reference || state.uploading>0 || state.analyzing)return;",
         "if(!state.target || state.uploading>0 || state.analyzing)return;"),
        ("status(search&&target.kind==='video'?", "status(!reference?'正在准备原片…':search&&target.kind==='video'?"),
        ("const result=await api('/api/analyze',{target_id:target.id,",
         "const result=!reference ? await api('/api/source-grade',{target_id:target.id,time_seconds:Number($('frame-time').value)}) : await api('/api/analyze',{target_id:target.id,"),
        ("showMedia('reference',project.reference);", "if(project.reference)showMedia('reference',project.reference);"),
        ("output_settings:{kind:", "output_settings:{...window.lookSettings?.(),kind:"),
        ("controls.restore(project.output_settings.adjustments);",
         "{controls.restore(project.output_settings.adjustments);window.restoreLook?.(project.output_settings.look);}"),
        ("fastStrength.accept(request.mapping,request.generation,result.before,result.basis);",
         "{fastStrength.accept(request.mapping,request.generation,result.before,result.basis);window.lookBasis?.(request.mapping,result.before,result.basis.full,result.basis.matte);}"),
        ("        record.width = output.settings.preview_panel_width;",
         """        record.width = output.settings.preview_panel_width;
        record.bars = output.settings.matte_changes || [];"""),
        ("    timeline.value = video.currentTime;",
         """    if(!window.course?.holding() && controls.count()){
      const pixels=ctx.getImageData(0,0,width,height);
      pixels.data.set(window.SpatialManualPixels(pixels.data,pixels.data,0,controls.snapshot()));
      ctx.putImageData(pixels,0,0);
      // Draw source bars again after live manual adjustments, including cuts.
      const frame = Math.floor(video.currentTime * (Number(video.dataset.rate) || 30) + 1e-5);
      const last = active.bars?.findLast(change=>change[0]<=frame);
      if(last){
        const [t,b,l,r] = last[1];
        for(const [x,y,w,h] of [[0,0,width,t],[0,height-b,width,b],[0,0,l,height],[width-r,0,r,height]]){
          if(w && h) ctx.drawImage(video,x,y,w,h,x,y,w,h);
        }
      }
    }
    timeline.value = video.currentTime;"""),
    ]:
        js = once(js, old, new)
    js += "\n" + (BASE/"course_controls.js").read_text(encoding="utf-8") + "\nsetButtons();restore();\n"
    assets["/"] = (html.encode(), assets["/"][1])
    assets["/app.js"] = (js.encode(), assets["/app.js"][1])
    assets["/styles.css"] = (assets["/styles.css"][0]+b"\n"+(BASE/"course_controls.css").read_bytes(),
                              assets["/styles.css"][1])
    return assets
