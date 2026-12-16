// Final course profile. Share the existing editor's history, export and preview queues.
const course = window.course = (() => {
  const board = $('course-board');
  const modes = ['spatial', 'tone'];
  const names = {manual:'原片调色', spatial:'智能分区', tone:'统一风格', aligned:'同帧还原', identity:'原色保持', monochrome:'黑白参考'};
  const messages = {
    manual:'直接在原片上应用预设与微调。',
    spatial:'按画面位置调整。人物与背景可能各有变化，请看肤色和白墙。可导出成片。',
    tone:'整张画面共用一条估计曲线。请检查过暗、过暖和肤色。可带入剪辑软件。',
    aligned:'画面结构与颜色校验通过。整段使用同一套调色，可输出全局色表。',
    identity:'当前画面与参考相同。保留原色，仍可手动微调。',
    monochrome:'按黑白参考处理。局部结果保留在成片中。'
  };
  let strategy = 'spatial', current = null, peer = null, loading = false;
  let boardRequest = 0, holding = false, zoom = false;
  const compare = $('course-compare');
  const available = () => Boolean(state.mapping && current && modes.includes(current.route));
  const busy = () => loading || state.analyzing || state.uploading > 0;
  const video = () => state.target?.kind === 'video';

  function receive(result) {
    current = result.course ?? null;
    if (modes.includes(current?.strategy)) strategy = current.strategy;
    if (result.output_settings) $('course-quality').value = result.output_settings.mp4_quality === 'standard' ? 'standard' : 'fine';
    if (video() && Number.isFinite(result.analysis_time)) {
      $('frame-time').value = String(result.analysis_time);
      if (result.metadata) actualTime(result.metadata);
      if (current?.location?.matched && !result.output_settings) {
        const generation = state.generation;
        showFrame('target').catch(error => {
          if (state.generation === generation) status(error.message, 'error');
        });
      }
    }
  }

  function matchText(location) {
    if (!location) return '';
    const scope = location.limited ? '在所选时刻附近限时查找，最多 60 秒或 3600 帧。' : '';
    if (location.matched) {
      return '已检查 ' + location.examined + ' 帧，定位到 ' + location.preview_seconds.toFixed(3) + ' 秒。' + scope;
    }
    if (location.status === 'scan_unavailable') return '定位超时或缩略图不可用。可以手动指定时刻。';
    if (location.status === 'flat') return '参考缺少纹理，无法可靠定位。';
    if (location.status === 'alpha') return '参考含透明区域，请手动选帧。';
    return scope + '未找到可验证的同帧调色，保留所选时刻。';
  }

  let timing = null;
  function showMovCheck() {
    const hint = $('course-mov-hint');
    hint.hidden = $('format').value !== 'mov' || !video();
    if (hint.hidden) return;
    const source = state.target.id;
    if (timing?.id !== source) {
      timing = {id:source, pending:true, message:'正在检查尺寸和时间戳…'};
      api('/api/course-mov', {media_id:source}).then(result => {
        if (state.target?.id === source) {timing = {...result, id:source}; setButtons();}
      }).catch(() => {
        if (state.target?.id === source) {
          timing = {id:source, message:'预检查暂不可用，导出时会再次检查。'};
          setButtons();
        }
      });
    }
    hint.textContent = timing.message;
    hint.dataset.state = timing.supported === false ? 'blocked' : 'normal';
    if (timing.pending || timing.supported === false) $('export').disabled = true;
  }

  function sync() {
    const ready = Boolean(state.mapping && current);
    const route = ready ? current.route : null;
    const waiting = busy();
    const fixed = ready && !modes.includes(route);
    for (const mode of modes) {
      $('course-'+mode).disabled = waiting || fixed;
      $('course-'+mode).setAttribute('aria-pressed', String(!fixed && strategy === mode));
    }
    const target = !!state.target, ref = !!state.reference;
    const advice = $('course-hint');
    const recommend = video() ? 'tone' : 'spatial';
    $('course-switch').hidden = fixed;
    for (const mode of modes) {
      $('course-'+mode).dataset.suggested = String(ready && !fixed && mode === recommend);
    }
    const hints = {
      manual:'选择预设或手动精调，也可以添加参考图。',
      aligned:'已自动启用同帧还原。可将这套调色导出为 CUBE。',
      identity:'两张画面相同，已保留原色。可继续手动微调。',
      monochrome:'已识别黑白参考。需要保留局部变化，请导出成片。'
    };
    const next = !target && !ref ? '先选原片和参考图，或点下方示例。'
      : !target ? '参考图已就绪。请在原片框选择要调色的素材。'
      : !ref ? '可直接选预设，也可以添加参考图。'
      : '两份素材已就绪。可重新分析。';
    advice.textContent = waiting ? '正在准备画面，请稍候。'
      : !ready ? next : fixed ? hints[route]
      : video() ? '推荐统一风格，整段沿用同一套颜色。想分别调人物和背景，可试智能分区。'
      : '推荐智能分区，先看肤色与背景。需要色表时，可对比统一风格。';
    $('course-route').textContent = waiting ? '处理中' : ready ? names[route] : target ? '等待分析' : '先选原片';
    const matchedPalette = ready && current.shared_palette;
    $('palette-note').hidden = !matchedPalette;
    const detail = $('course-detail');
    detail.textContent = waiting ? '正在处理素材，请稍候。' : ready ? messages[route] : next;
    if (ready && !waiting && current.method === 'cast') {
      detail.textContent = '根据亮部估计整体色偏。请核对肤色和墙面，可导出全局色表。';
    }
    const action = $('course-cube');
    const inactive = effectiveStrength() === 0 && controls.count() === 0;
    action.hidden = !ready || (route !== 'spatial' && !state.fixedCube) || $('format').value === 'cube';
    action.disabled = action.hidden || waiting || !!state.job || inactive;
    action.textContent = route === 'spatial' ? '切换到统一风格并选 CUBE' : '选择 CUBE 导出';
    if (ready && !waiting && inactive) detail.textContent = '当前没有生效的调整。请开启参考效果并提高强度，或手动微调。';
    else if (ready && !waiting && !effectiveStrength()) detail.textContent = '参考效果已关闭，当前画面只包含手动微调。';
    if (ready && !waiting && video() && controls.count()) {
      detail.textContent += ' 手调以正式导出为准，叠加曲线和 HSL 会明显延长渲染。';
    }
    compare.disabled = !ready || waiting || !ref;
    compare.textContent = fixed ? '原片 · 参考 · 调色结果 ↗' : '原片 · 参考 · 两种效果 ↗';
    document.querySelectorAll('[data-example]').forEach(b => {b.disabled = waiting;});
    $('course-find').disabled = !video() || !state.reference || waiting;
    $('course-match').textContent = video() && ready ? matchText(current.location) : '';
    $('course-match').dataset.matched = String(!!current?.location?.matched);
    $('course-match').hidden = !$('course-match').textContent;
    $('course-quality-row').hidden = $('format').value !== 'mp4';
    $('course-strength').disabled = $('strength').disabled;
    $('course-strength').value = $('strength').value;
    $('course-percent').textContent = Math.round(effectiveStrength()*100) + '%';
    $('course-use-time').disabled = waiting;
    const guidance = $('fixed-cube-status');
    if (ready && !waiting && guidance && !guidance.hidden && route === 'tone' &&
        (effectiveStrength() > 0 || controls.count() > 0)) {
      guidance.textContent = '可导出估计的全局曲线和当前微调。未做同帧还原认证，应用到其他镜头前请复核。';
    }
    if (ready && route === 'spatial' && guidance && !guidance.hidden) {
      guidance.textContent = '分区效果随位置变化，单个 CUBE 无法保存。导出成片，或选择统一风格后重新核对画面。';
    }
    if (ready && route === 'manual' && guidance) {
      guidance.textContent=controls.count()?'可导出全局 CUBE，包含当前预设和微调。':'请先选择预设或手动微调。';
    }
    if (ready && route === 'identity' && guidance && !guidance.hidden) {
      guidance.textContent = '原色保持模式可直接导出图片或视频。';
    }
    if (ready && !waiting && guidance && !guidance.hidden && route === 'monochrome') {
      guidance.textContent = '黑白参考含局部调整，请导出图片或视频。';
    }
    showMovCheck();
    window.updateStudio?.();
    const note = $('export-note');
    if (route === 'manual') note.textContent=note.textContent.replaceAll('同画面固定映射','全局微调').replaceAll('局部调色视频','全局调色视频');
    if (route === 'tone') note.textContent = note.textContent.replaceAll('同画面固定映射', '估计的全局曲线');
    if (route === 'tone' || route === 'aligned') note.textContent = note.textContent.replace('局部调色视频', '全局调色视频');
    if ($('format').value === 'mp4' && $('course-quality').value === 'fine' && !note.textContent.startsWith('高质量模式')) {
      note.textContent = '高质量模式压缩较轻，文件更大。' + note.textContent;
    }
  }

  function reset() {
    current = null;
    peer = null;
    holding = false;
    loading = false;
    $('course-hold').setAttribute('aria-pressed','false');
    if (board.open) board.close();
    ++boardRequest;
  }

  async function otherMapping() {
    const mode = current.route === 'tone' ? 'spatial' : 'tone';
    if (peer && peer.course.route === mode) return peer;
    const mapping = state.mapping;
    const serial = state.generation;
    const result = await api('/api/analyze', {target_id:state.target.id, reference_id:state.reference.id,
      time_seconds:Number($('frame-time').value), auto_frame:false, strategy:mode});
    if (serial !== state.generation || mapping !== state.mapping) return null;
    if (result.course?.route !== mode) throw Error('素材状态已变化，请重新分析。');
    result.course.location = current.location;
    peer = result;
    return result;
  }

  async function select(mode) {
    if (busy()) return;
    if (board.open) board.close();
    if (!state.mapping) {
      strategy = mode;
      sync();
      if (state.target && state.reference) await analyze(true, true);
      return;
    }
    if (!available() || current.route === mode) return;
    const serial = state.generation;
    loading = true;
    sync();
    status('正在计算另一种调色，当前画面仍可使用。', 'busy');
    let result;
    try {
      result = await otherMapping();
    } catch(error) {
      if (serial === state.generation) status(error.message, 'error');
    } finally {
      if (serial === state.generation) { loading = false; sync(); }
    }
    if (!result || serial !== state.generation) return;
    const previous = {mapping_id:state.mapping, course:current,
      fixed_cube_supported:state.fixedCube, analysis_time:Number($('frame-time').value)};
    invalidate('正在切换调色方式。', true);
    peer = previous;
    state.mapping = result.mapping_id;
    state.fixedCube = result.fixed_cube_supported === true;
    receive(result);
    $('diagnostics').href = '/api/diagnostics/' + state.mapping;
    $('diagnostics').hidden = false;
    setButtons();
    requestPreview();
    scheduleSave();
    return result.mapping_id;
  }

  // Only a deliberate click can change both the look and export type.
  $('course-cube').addEventListener('click', async () => {
    if ($('course-cube').disabled || !current) return;
    const change = current.route === 'spatial';
    if (change && $('export-dialog').open) $('export-dialog').close();
    const id = change ? await select('tone') : state.mapping;
    const format = $('format');
    if (!id || id !== state.mapping || !state.fixedCube || busy() || state.job ||
        format.querySelector('[value="cube"]').disabled) return;
    format.value = 'cube';
    format.dispatchEvent(new Event('change', {bubbles:true}));
    if (change) {status('已切换为统一风格。请核对画面，再点右上角导出。');return;}
    if (!$('export-dialog').open) window.openStudioExport();
    format.focus({preventScroll:true});
  });

  function zoomTo(on) {
    zoom = on;
    $('course-zoom').setAttribute('aria-pressed', String(on));
    $('course-zoom').textContent = on ? '恢复全图' : '同步放大';
    $('course-grid').classList.toggle('is-zoomed', on);
    for (const key of ['source','left','right']) {
      $('board-'+key).style.transformOrigin = '50% 50%';
      $('board-'+key).parentElement.classList.remove('sampled');
      $('board-'+key+'-rgb').textContent = '';
    }
  }

  async function openBoard() {
    if (!state.mapping || busy()) return;
    const sequence = ++boardRequest;
    const serial = state.generation;
    const pair = available();
    const settings = {strength:effectiveStrength(), adjustments:controls.snapshot(), interactive:false};
    const unchanged = () => board.open && serial === state.generation && boardRequest === sequence;
    zoomTo(false);
    $('course-heading').textContent = pair ? '同一原片，两种调色' : '原片、参考和调色结果';
    $('course-summary').textContent = '正在生成同一尺寸、同一强度的对照…';
    $('course-zoom').disabled = true;
    $('course-read').disabled = true;
    for (const frame of frames) {
      $(frame.id+'-rgb').textContent = '';
      frame.parentElement.classList.remove('sampled');
    }
    $('course-grid').classList.toggle('single', !pair);
    $('board-right-panel').hidden = !pair;
    $('board-left-label').textContent = pair ? names.spatial : names[current.route];
    for (const k of ['source','left','right','ref']) clearImage('board-'+k);
    image('board-ref', $('reference-thumb').src);
    for (const mode of modes) {
      $('course-use-'+mode).hidden = !pair;
      $('course-use-'+mode).disabled = true;
    }
    $('course-foot').textContent = '点同步放大后，移动指针可检查同一位置。';
    board.showModal();
    try {
      const first = await api('/api/preview', {mapping_id:state.mapping, ...settings});
      if (!unchanged()) return;
      image('board-source', first.before);
      const isTone = current.route === 'tone';
      image(isTone ? 'board-right' : 'board-left', first.after);
      if (pair) {
        const other = await otherMapping();
        if (!other || !unchanged()) return;
        const second = await api('/api/preview', {mapping_id:other.mapping_id, ...settings});
        if (!unchanged()) return;
        image(isTone ? 'board-left' : 'board-right', second.after);
        for (const mode of modes) {
          const button = $('course-use-'+mode);
          button.disabled = false;
          button.textContent = (mode === current.route ? '当前 · ' : '选用 ') + names[mode];
          button.className = mode === current.route ? 'secondary' : 'primary';
        }
      }
      $('course-zoom').disabled = false;
      $('course-read').disabled = false;
      $('course-summary').textContent = '当前为' + names[current.route] + '　·　强度 ' + Math.round(settings.strength*100) +
        '%　·　微调 ' + controls.count() + ' 项　·　缩放预览';
      if (settings.strength === 0) $('course-foot').textContent = '当前克隆强度为零，结果仅包含手动调整。';
    } catch(error) {
      if (unchanged()) $('course-summary').textContent = error.message;
    }
  }

  for (const mode of modes) {
    $('course-'+mode).addEventListener('click', () => select(mode));
    $('course-use-'+mode).addEventListener('click', () => select(mode));
  }
  document.querySelectorAll('[data-example]').forEach(button => {
    button.addEventListener('click', () => loadDemo(button.dataset.example));
  });
  compare.addEventListener('click', openBoard);
  $('course-close').addEventListener('click', () => board.close());
  $('course-zoom').addEventListener('click', () => zoomTo(!zoom));
  const frames = ['source', 'left', 'right'].map(k => $('board-'+k));
  // Sample only decoded display pixels. Never send a coordinate into either estimator.
  const sampler = document.createElement('canvas');
  const ctx = sampler.getContext('2d', {willReadFrequently:true});
  sampler.width = sampler.height = 9;
  function sample(frame, x, y) {
    const w = frame.naturalWidth, h = frame.naturalHeight;
    if (!w || !h) throw Error('图像仍在载入，请稍后再试。');
    const px = Math.min(w-1, Math.floor(x*w)), py = Math.min(h-1, Math.floor(y*h));
    const l = Math.max(0, px-4), t = Math.max(0, py-4);
    const width = Math.min(w,px+5)-l, height = Math.min(h,py+5)-t;
    ctx.drawImage(frame,l,t,width,height,0,0,width,height);
    const data = ctx.getImageData(0,0,width,height).data;
    const sums = [0,0,0];
    for (let i=0; i<data.length; i+=4) {
      for (let ch=0; ch<3; ++ch) sums[ch] += data[i+ch];
    }
    return sums.map(v => Math.round(v/(width*height)));
  }
  function readAt(x,y) {
    if ($('course-read').disabled) return;
    const shown = frames.filter(frame=>!frame.hidden);
    try {
      const values = shown.map(frame=>sample(frame,x,y));
      shown.forEach((frame,i)=>{
        const area = frame.parentElement.getBoundingClientRect();
        const fit = Math.min(area.width/frame.naturalWidth, area.height/frame.naturalHeight);
        const px = area.width/2 + (x-.5)*frame.naturalWidth*fit;
        const py = area.height/2 + (y-.5)*frame.naturalHeight*fit;
        frame.parentElement.style.setProperty('--mx',px+'px');
        frame.parentElement.style.setProperty('--my',py+'px');
        frame.parentElement.classList.add('sampled');
        frame.style.transformOrigin = px+'px '+py+'px';
        $(frame.id+'-rgb').textContent='RGB  '+values[i].join('  /  ');
      });
      $('course-foot').textContent = '预览像素均值，取样范围最大 9 × 9。点击原片或结果换位置，参考图不参与同点测量。';
    } catch(error) {$('course-foot').textContent = error.message;}
  }
  $('course-read').addEventListener('click',()=>readAt(.5,.5));
  for (const frame of frames) frame.parentElement.addEventListener('click',event=>{
    const area = frame.parentElement.getBoundingClientRect();
    const scale = Math.min(area.width/frame.naturalWidth,area.height/frame.naturalHeight);
    const x = .5+(event.clientX-area.left-area.width/2)/(frame.naturalWidth*scale);
    const y = .5+(event.clientY-area.top-area.height/2)/(frame.naturalHeight*scale);
    if (x>=0 && x<1 && y>=0 && y<1) readAt(x,y);
  });
  for (const frame of frames) frame.parentElement.addEventListener('pointermove', event => {
    if (!zoom) return;
    for (const image of frames) image.parentElement.classList.remove('sampled');
    const area = frame.parentElement.getBoundingClientRect();
    const scale = Math.min(area.width / frame.naturalWidth, area.height / frame.naturalHeight);
    const w = frame.naturalWidth * scale, h = frame.naturalHeight * scale;
    if (!w || !h) return;
    const norm = (offset, outer, inner) => Math.min(100, Math.max(0, 50 + 100*(offset-outer/2)/inner));
    const x = norm(event.clientX-area.left, area.width, w), y = norm(event.clientY-area.top, area.height, h);
    // object-fit letterboxing is included in the transform's coordinate system.
    const px = 50+(x-50)*w/area.width, py = 50+(y-50)*h/area.height;
    for (const link of frames) link.style.transformOrigin = px + '% ' + py + '%';
  });
  $('course-find').addEventListener('click', () => analyze(true, true));
  $('course-quality').addEventListener('change', () => {invalidateExport();setButtons();scheduleSave();});
  $('course-strength').addEventListener('input', () => {
    $('strength').value = $('course-strength').value;
    strengthChanged();
  });
  $('course-use-time').addEventListener('click', () => {
    const player = $('live-video-source');
    if (!video() || !Number.isFinite(player.currentTime) || busy()) return;
    const time = Math.min(Math.max(0, state.target.metadata.duration_seconds-.001), player.currentTime);
    $('frame-time').value = time.toFixed(5);
    $('frame-time').dispatchEvent(new Event('input'));
    $('frame-load').click();
  });
  const hold = $('course-hold');
  function raw(on) {
    holding = on;
    hold.setAttribute('aria-pressed', String(on));
    window.strengthVideo?.sync();
  }
  hold.addEventListener('pointerdown', event => {
    hold.setPointerCapture?.(event.pointerId);
    raw(true);
  });
  for (const type of ['pointerup','pointercancel','lostpointercapture','blur']) {
    hold.addEventListener(type, () => raw(false));
  }
  hold.addEventListener('keydown', e => { if (e.key === ' ' || e.key === 'Enter') {e.preventDefault();raw(true);} });
  hold.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') raw(false); });
  window.addEventListener('blur', () => {if (holding) raw(false);});
  return {sync, reset, receive, strategy: () => strategy, holding: () => holding};
})();


// 光台 rearranges the original controls without replacing file inputs or their handlers.
(() => {
  const q = selector => document.querySelector(selector);
  const node = (name, cls, html='') => {
    const el = document.createElement(name);
    el.className = cls;
    el.innerHTML = html;
    return el;
  };
  document.body.classList.add('studio');
  $('reset').textContent = '参考强度归零';
  $('reset').title = '将参考强度设为 0，保留预设和手动精调';
  for (const [id, mirror] of [['manual-undo', false], ['manual-redo', true]]) {
    const button = $(id);
    const label = button.textContent.replace(/^[↶↷]\s*/, '').trim();
    const tooltip = button.title;
    button.setAttribute('aria-label', label);
    const wrapper = document.createElement('span');
    wrapper.className = 'manual-history-icon';
    wrapper.title = tooltip;
    button.before(wrapper);
    wrapper.append(button);
    button.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><g' + (mirror ? ' transform="translate(24 0) scale(-1 1)"' : '') + '><path d="M4 8v5h5M4 13l4-5a7 7 0 0 1 12 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g></svg>';
  }
  q('.brand').innerHTML = '<svg width="34" height="30" viewBox="0 0 34 30" aria-hidden="true"><path fill="#ff794d" d="M0 5h8l10 18h-8z"/><path fill="#ffb570" d="M10 5h8l5 9-4 7z"/><path fill="#ffede0" d="M26 5h8L23 25h-8z"/></svg>映色 <small>YINGSE</small>';
  const rail = q('.adjustments');
  const stage = q('.stage');
  const header = q('.stage .panel-heading');
  const tools = q('.preview-toolbar');
  const source = q('.inputs');
  const clone = q('.clone-section');
  const modes = q('.course-modes');
  const samples = q('.course-cases');
  const comparison = $('comparison');
  const upload = node('div','source-pair','<div><b>原片</b></div><div><b>参考图</b></div>');
  rail.prepend(upload);
  upload.firstChild.append($('target-drop'));
  upload.firstChild.append($('target-name'),$('target-meta'));
  upload.firstChild.querySelector('.upload-link').textContent = '图片或视频';
  upload.lastChild.append($('reference-drop'),$('reference-name'),$('reference-meta'),$('reference-black-padding'));
  q('.reference-picker .section-label').textContent = '选择参考图';
  q('.reference-tile').append(node('span','pick-tip','选择图片'));
  $('target-file').setAttribute('aria-label','导入原片，图片或视频');
  q('.clone-heading .check-label span').textContent = '参考调色';
  const more = node('details','file-notes','<summary>导入说明</summary>');
  more.append(q('.support'),q('.media-help'));
  more.querySelector('.media-help p').textContent = '左框导入原片，右框导入参考图。完成分析后拖动强度，检查画面再导出。';
  const title = node('div','source-heading','<h1>素材配对</h1>');
  title.append(more);
  rail.prepend(title,upload,modes,clone);
  q('.adjustments>.panel-heading h2').textContent = '手动精调';
  q('.clone-heading').append($('course-route'));
  q('.course-help').append($('course-detail'));
  q('.course-route').remove();
  q('.course-help').append(q('.panel-note'));


  const film = node('div','film-head','<h2>实拍示例</h2>');
  film.append(q('.demo-actions'));
  q('.course-cases .section-label').remove();
  const titles = {
    piano:['夜曲','冷暖迁移'], surf:['潮汐','逆光层次'], parrots:['羽色','低饱和迁移'],
    dusk:['暮色','跨镜头调色',8], movie:['桥上','自动找帧',8], street:['街影','暗部细节'],
    beach:['海滩','胶片色调'], harbor:['帆影','双模式对比'], flowers:['花窗','墙面偏色'],
    failure:['瀑布','原色反例'], person:['人像','播放调强度',3], sunset:['切镜','小尺寸预览',8]
  };
  const gallery = node('button','quiet','全部示例 ↗');
  gallery.onclick=()=>$('browse-samples').click();
  film.append(gallery);
  for (const item of samples.querySelectorAll('[data-example]')) {
    const key = item.dataset.example;
    const img = document.createElement('img');
    img.alt = '';
    img.addEventListener('error',()=>img.hidden=true);
    img.src = '/studio-'+key+'.jpg';
    item.prepend(img);
    const [name,feature,duration] = titles[key];
    item.dataset.media=duration?'video':'photo';
    const ref = document.createElement('img');
    ref.src='/studio-'+key+'-ref.jpg';
    ref.alt='';
    ref.className='case-ref';
    ref.onerror=()=>{ref.hidden=true;};
    item.append(ref);
    item.title = name+' · '+feature;
    item.querySelector('span').textContent = name;
    item.querySelector('small').textContent = feature;
    item.append(node('em','case-type',duration?'▶  '+duration+' 秒':'照片'));
    if (duration) item.classList.add('film-video');
  }
  const strip = node('div','film');
  strip.append(film,samples);
  stage.append(strip);
  source.remove();

  // Layout preferences belong to this browser, never to the color project.
  const layout = node('div','layout-picker',
    '<button type="button" id="layout-button" aria-expanded="false" aria-controls="layout-menu">布局 ▾</button>'+
    '<div id="layout-menu" hidden><b>工作区布局</b><label><input type="checkbox" id="layout-left">工具放左侧</label>'+
    '<label><input type="checkbox" id="layout-film" checked>显示实拍示例</label></div>');
  $('top-export').before(layout);
  const opener = $('layout-button'), menu = $('layout-menu');
  function layoutMenu(open) {
    opener.setAttribute('aria-expanded',String(open));
    menu.hidden = !open;
  }
  opener.onclick = () => layoutMenu(menu.hidden);
  document.addEventListener('click',e=>{if (!layout.contains(e.target)) layoutMenu(false);});
  layout.addEventListener('focusout',e=>{if (!layout.contains(e.relatedTarget)) layoutMenu(false);});
  layout.addEventListener('keydown',e=>{
    if (e.key==='Escape') {e.stopPropagation();layoutMenu(false);opener.focus();}
  });
  for (const name of ['left','film']) {
    const checkbox = $('layout-'+name);
    const key = 'yingse.layout.'+name;
    try {
      const saved = localStorage.getItem(key);
      if (saved !== null) checkbox.checked = saved === 'true';
    } catch {} // Private browser sessions may block storage.
    const apply = () => {
      document.body.classList.toggle('show-'+name,checkbox.checked);
      window.updateStudio?.();
    };
    apply();
    checkbox.onchange = () => {
      apply();
      try {localStorage.setItem(key,String(checkbox.checked));} catch {}
    };
  }
  const panels = mountStudioPanels({rail,stage,title,upload,modes,clone,strip,node,q,menu});
  const refreshPanels = panels.refresh;
  header.querySelector('h2').textContent = '画面预览';
  header.insertBefore(tools,$('preview-state'));
  $('view-original').textContent = '原片';
  $('view-result').textContent = '效果';
  $('view-compare').textContent = '并排';
  const switcher = node('button','view-button','滑动对比');
  $('before-placeholder').querySelector('small').textContent = '在原片框中选择图片或视频';
  $('after-placeholder').querySelector('small').textContent = '选择原片和参考图，自动分析色彩';
  switcher.id = 'view-wipe';

  switcher.addEventListener('click',()=>setView('wipe'));
  tools.append(switcher);
  const focus = node('button','studio-focus','专注看图');
  focus.id = 'studio-focus';
  focus.title = '收起调色栏与示例，按 Esc 退出';
  header.append(focus);
  function focusMode(on) {
    document.body.classList.toggle('focus-mode',on);
    focus.textContent = on ? '返回编辑' : '专注看图';
    focus.setAttribute('aria-pressed',String(on));
    if (!on) refreshPanels();
  }
  focusMode(false);
  focus.onclick = () => focusMode(!document.body.classList.contains('focus-mode'));
  document.addEventListener('keydown',e=>{
    if (e.key==='Escape' && !$('course-board').open && !$('export-dialog').open) focusMode(false);
  });
  $('top-export').addEventListener('click',()=>focusMode(false),true);
  const sample = node('div','sample-preview',
    '<img alt="夜曲示例原片" src="/studio-original.jpg"><img alt="夜曲智能分区示例" src="/studio-candidate.jpg">');
  const handle = node('div','wipe-control',
    '<span>原片</span><span>调色后</span><i aria-hidden="true">‹　›</i><input id="wipe-position" type="range" min="0" max="100" value="46" aria-label="左右移动查看调色前后">');
  comparison.append(sample,handle);
  const slider = $('wipe-position');
  const move = () => comparison.style.setProperty('--split',slider.value+'%');
  slider.addEventListener('input',move);
  slider.addEventListener('dblclick',()=>{slider.value='50';move();});
  move();
  const ribbon = node('div','sample-caption','<img src="/studio-piano-ref.jpg" alt="冷蓝室内参考图"><span>夜曲　/　冷蓝室内 → 暖光琴房</span><button type="button">用智能分区重算 · 100% ↗</button>');
  comparison.after(ribbon);
  const demo = q('[data-example="piano"]');
  ribbon.querySelector('button').onclick = () => {
    if (!idle || demo.disabled || state.target || state.reference) return;
    focusMode(false);
    $('course-spatial').click();
    $('strength').value='100';
    $('clone-enabled').checked=true;
    syncStrength();
    demo.click();
  };
  let failed = false, idle, lastTarget;
  function update() {
    if (state.target?.id && lastTarget !== state.target.id) {
      lastTarget = state.target.id;
      rail.scrollTop = 0;
      stage.scrollTop = 0;
    }
    panels.refresh();
    const show = !failed && !state.target && !state.reference && !state.uploading && !state.analyzing;
    if (idle !== show) {
      idle = show;
      comparison.classList.toggle('sample-mode',show);
      ribbon.hidden = !show;
      if (show || comparison.dataset.view==='wipe') setView(show?'wipe':'result');
    }
    const valid = show || (state.mapping && !$('before').hidden && !$('after').hidden);
    switcher.disabled = !valid;
    if (!valid && comparison.dataset.view==='wipe') setView('result');
    ribbon.querySelector('button').disabled = demo.disabled;
  }
  for (const img of sample.children) img.addEventListener('error',()=>{failed=true;update();});
  const previewReady = new MutationObserver(update);
  for (const side of ['before','after']) previewReady.observe($(side),{attributes:true,attributeFilter:['hidden']});
  window.updateStudio = update;
  update();
})();


// Separate views reuse the same inputs, export queue and player throughout.
function mountStudioPanels({rail,stage,title,upload,modes,clone,strip,node,q,menu}) {
  const jumps = node('nav','studio-jumps');
  jumps.setAttribute('aria-label','工作区');
  const pages = ['素材','调色','精调'].map((name,i)=>{
    const pane = node('section','studio-page');
    pane.id = 'studio-page-'+i;
    pane.setAttribute('aria-label',name);
    const b = node('button','jump',name);
    b.setAttribute('aria-controls',pane.id);
    b.onclick=()=>selectPage(i);
    jumps.append(b);
    return {pane,b};
  });
  function selectPage(active) {
    pages.forEach(({pane,b},i)=>{
      pane.hidden = i!==active;
      b.setAttribute('aria-current',String(i===active));
    });
    rail.scrollTop = 0;
  }
  const source = pages[0].pane, grade = pages[1].pane, manual = pages[2].pane;
  rail.prepend(jumps,source,grade,manual);
  source.append(title,upload);
  const sourceActions = node('div','source-actions',
    '<button class="primary" id="to-grade">进入调色 →</button><button class="secondary" id="browse-samples">浏览示例</button>');
  source.append(sourceActions);
  const refMore = node('details','ref-more','<summary>参考图选项</summary>');
  const paddingAction = $('reference-black-padding');
  const paddingTools = node('div','reference-padding-tools');
  const cropButton = node('button','','去掉参考上下黑边');
  const undoButton = node('button','reference-padding-undo','↶');
  cropButton.type = undoButton.type = 'button';
  cropButton.title = '仅去除参考图上下对称的纯黑边，原文件保持不变';
  undoButton.title = '撤销去掉参考上下黑边';
  undoButton.setAttribute('aria-label','撤销去掉参考上下黑边，恢复参考原图');
  paddingAction.classList.add('reference-padding-internal');
  function syncPaddingTools() {
    const cropped = !!state.reference?.metadata?.uncropped_reference_id;
    paddingTools.hidden = paddingAction.hidden;
    cropButton.disabled = paddingAction.disabled || cropped;
    const label = cropped ? '已去掉参考上下黑边' : '去掉参考上下黑边';
    if (cropButton.textContent !== label) cropButton.textContent = label;
    undoButton.disabled = paddingAction.disabled || !cropped;
  }
  cropButton.onclick = () => { if (!state.reference?.metadata?.uncropped_reference_id) paddingAction.click(); };
  undoButton.onclick = () => { if (state.reference?.metadata?.uncropped_reference_id) paddingAction.click(); };
  paddingTools.append(cropButton,undoButton);
  refMore.append(paddingAction,paddingTools);
  syncPaddingTools();
  // Only promote the existing crop tool when both edges look like letterbox bars.
  // Cropping still requires a deliberate user action.
  $('reference-thumb').addEventListener('load',event=>{
    const img=event.target;
    if (img.hidden || !img.naturalWidth) return;
    const canvas=document.createElement('canvas');
    canvas.width=canvas.height=64;
    const ctx=canvas.getContext('2d');
    ctx.drawImage(img,0,0,64,64);
    const data=ctx.getImageData(0,0,64,64).data;
    const dark=(x,y)=>{
      const i=(y*64+x)*4;
      return data[i+3]>245 && Math.max(data[i],data[i+1],data[i+2])<16;
    };
    const darkRow=y=>{
      let count=0;
      for(let x=0;x<64;x++) if(dark(x,y)) count++;
      return count>=62;
    };
    refMore.open=!!state.reference?.metadata?.uncropped_reference_id ||
      (darkRow(0) && darkRow(63) && !darkRow(32));
  });
  source.append(refMore);
  const hints = node('details','studio-info','<summary>帮助与技术信息</summary>');
  const meta = node('p','file-meta');
  const frameNote=node('p','frame-label');
  upload.after(frameNote);
  function refreshMeta(){
    meta.textContent=['target','reference'].filter(key=>state[key]).map(key=>
      (key==='target'?'原片：':'参考图：')+$(key+'-meta').textContent).join('　');
  }
  hints.addEventListener('toggle',refreshMeta);
  const metaObserver=new MutationObserver(refreshMeta);
  for (const key of ['target','reference']) metaObserver.observe($(key+'-meta'),{childList:true,subtree:true,characterData:true});
  hints.append(meta);
  hints.append(node('p','','照片和视频在本机处理。预览会缩小，导出保留原尺寸。暂不支持 HDR 或 Log 色彩管理。'),$('diagnostics'));
  source.append(hints);
  const pair = node('button','pair-link','<span>更换素材</span><span>↗</span>');
  pair.onclick=()=>selectPage(0);
  const ref = node('img','grade-thumb');
  ref.alt='参考图';
  pair.append(ref);
  pair.append(pair.children[1]);
  const thumb = $('reference-thumb');
  function updateThumb(){
    ref.hidden=thumb.hidden || !thumb.getAttribute('src');
    if(!ref.hidden && ref.src!==thumb.src) ref.src=thumb.src;
  }
  new MutationObserver(updateThumb).observe(thumb,{attributes:true,attributeFilter:['hidden','src']});
  updateThumb();
  const more = node('details','grade-more','<summary>更多选项</summary>');
  more.append($('analyze'));
  const paletteNote=node('p','palette-note','强冷暖参考 · 两种模式共用基础色调');
  paletteNote.id='palette-note';
  paletteNote.hidden=true;
  grade.append(pair,modes,paletteNote,clone,more);
  const help = modes.querySelector('.course-help');
  help.querySelector('summary').textContent='?';
  help.querySelector('summary').setAttribute('aria-label','调色方式说明');
  modes.querySelector('.section-label').after(help);
  clone.after(modes.querySelector('#course-compare'));
  const toManual = node('button','secondary to-manual','手动精调 →');
  toManual.onclick=()=>selectPage(2);
  grade.append(toManual);
  for (const el of rail.querySelectorAll(':scope > .panel-heading,:scope > .tabs,:scope > .manual-overview,:scope > [role=tabpanel]')) manual.append(el);
  // Each look is a complete basic adjustment, independent of the reference strength.
  const looks = [
    ['人像','柔光人像','柔化反差，轻提肤色亮度',
      {temperature:5,tint:3,contrast:-8,brilliance:14,highlights:-12,saturation:-4}],
    ['人像','逆光提亮','提亮暗部，压住高光',
      {shadows:32,blacks:-12,brilliance:22,highlights:-24,vibrance:9}],
    ['旅行','日落暖金','增暖并保留亮部层次',
      {temperature:24,tint:3,highlights:-18,contrast:7,vibrance:14}],
    ['夜景','清冷蓝调','降低色温，收敛杂色',
      {temperature:-22,tint:-4,saturation:-10,contrast:9,shadows:9}],
    ['电影','淡彩胶片','抬黑位，降低饱和度',
      {temperature:8,blacks:24,shadows:7,highlights:-18,saturation:-19,contrast:4}],
    ['电影','黑白光影','去色，强调明暗轮廓',
      {saturation:-100,contrast:17,shadows:11,highlights:-13}],
    ['人像','窗边白纱','提亮中间调，压柔窗外高光',
      {temperature:-4,tint:4,brightness:6,contrast:-16,whites:-6,highlights:-13,saturation:-12}],
    ['人像','蜜桃柔粉','偏粉暖调，适合自然光近景',
      {temperature:15,tint:21,shadows:14,brilliance:6,highlights:-17,vibrance:14}],
    ['人像','午后拿铁','暖棕低饱和，保留五官反差',
      {temperature:24,tint:-2,saturation:-33,contrast:10,blacks:12,highlights:-26,shadows:6}],
    ['人像','街头肖像','加深轮廓，压低环境杂色',
      {temperature:1,contrast:19,highlights:-21,shadows:16,blacks:6,saturation:-29,brilliance:6}],
    ['旅行','海盐晴空','清澈蓝青，突出海水与晴空',
      {temperature:-14,tint:-12,contrast:4,shadows:14,highlights:-23,saturation:6,vibrance:17}],
    ['旅行','雨后山林','绿调偏冷，压亮部、提暗叶',
      {temperature:-6,tint:-23,vibrance:26,highlights:-28,shadows:16,blacks:-8,brightness:-4}],
    ['旅行','沙丘余晖','琥珀偏暖，压低正午亮度',
      {temperature:34,tint:-7,contrast:12,highlights:-36,shadows:16,brightness:-6,saturation:-9}],
    ['旅行','雪地漫游','冷白低反差，留住亮处的纹理',
      {temperature:-18,tint:5,contrast:-10,saturation:-28,brilliance:19,highlights:-17,blacks:10}],
    ['旅行','市集鲜彩','突出摊位色彩，轻压高光',
      {contrast:5,vibrance:32,saturation:6,highlights:-27,shadows:16,blacks:4}],
    ['夜景','霓虹紫夜','偏紫蓝，增强招牌与街灯色彩',
      {temperature:-25,tint:28,contrast:7,vibrance:16,shadows:16,highlights:-33,blacks:5}],
    ['夜景','钨丝灯下','减轻室内黄光，保留暖灯层次',
      {temperature:-32,tint:5,brilliance:15,shadows:10,highlights:-24,saturation:-9}],
    ['夜景','深夜青城','冷青暗调，收紧暗部反差',
      {temperature:-28,tint:-19,contrast:12,brightness:-6,shadows:20,highlights:-18,saturation:-16}],
    ['夜景','灯火长街','温暖灯光，增强暗部色彩',
      {temperature:26,tint:10,contrast:14,vibrance:29,shadows:25,blacks:4,highlights:-34,brilliance:8}],
    ['夜景','夜行纪实','提亮暗巷，减弱彩色噪点的存在感',
      {shadows:38,blacks:-13,brilliance:28,highlights:-32,contrast:-3,saturation:-35}],
    ['电影','银幕漂白','大幅去色，保留硬朗的明暗边界',
      {saturation:-66,contrast:23,highlights:-20,shadows:20,blacks:11,temperature:-4}],
    ['电影','旧日放映','泛黄低反差，抬起黑位',
      {temperature:29,tint:-10,contrast:-12,saturation:-38,blacks:19,highlights:-27,brightness:-3}],
    ['电影','雨幕灰蓝','低饱和蓝灰，压暗亮面',
      {temperature:-20,tint:10,saturation:-49,contrast:-3,highlights:-32,brightness:-6,blacks:20}],
    ['电影','雾面黑白','柔化高光与黑位，营造哑光灰阶',
      {saturation:-100,contrast:-14,blacks:25,highlights:-22,brilliance:11}]
  ];
  // The first six indices are stored in existing projects. Append new looks only.
  const builtins=looks.map(([category,name,hint,values],i)=>({category,name,hint,values,key:String(i)}));
  const presets=node('section','basic-looks',`
    <div class="look-head"><b>风格预设</b><button class="quiet" id="save-look">＋ 保存当前基础参数</button></div>
    <div class="look-filter" role="group" aria-label="预设分类">
      <button>精选</button><button>全部</button><button>收藏</button><button>我的</button>
      <button>人像</button><button>旅行</button><button>夜景</button><button>电影</button>
    </div>
    <div class="look-grid"></div>
    <label class="look-mix"><span>预设强度</span><input aria-label="预设强度" type="range" min="0" max="100" value="100" disabled><output>100%</output></label>
    <p class="look-note" role="status"></p>
    <div class="look-foot"><button class="quiet" id="look-undo">撤销微调</button><button class="quiet" id="clear-look">重置基础</button></div>`);
  toManual.before(presets);
  const quick=node('button','secondary','直接选预设 →');
  quick.id='quick-looks';
  sourceActions.append(quick);
  const removeRef=node('button','quiet','移除参考图，仅调原片');
  removeRef.onclick=()=>{
    if(state.uploading||state.analyzing)return;
    ++state.uploadVersion.reference;
    state.reference=null;
    clearImage('reference-thumb');
    $('reference-name').textContent='选择参考图（可选）';
    $('reference-meta').textContent='';
    analyze(true,false);
  };
  sourceActions.append(removeRef);
  const grid=presets.querySelector('.look-grid'), mix=presets.querySelector('input');
  const lookFilters=[...presets.querySelectorAll('.look-filter button')];
  const noteText=presets.querySelector('.look-note');
  const noteLook=msg=>noteText.textContent=msg;
  const helpLook='替换基础参数，保留 HSL 和曲线。';
  let library={items:[],stars:[]}, tab='精选', cards=[], selected=null, pendingLook;
  let basis=null, paintTimer, lastPaint='', writing=false, loaded=false;
  const allLooks=()=>builtins.concat(library.items);
  const scaled=(item,weight)=>Object.fromEntries(Object.entries(item.values).map(([k,v])=>[k,Math.round(v*weight/100)]));
  const sameBasic=(basic,values)=>basic.enabled && Object.keys(basic).every(k=>k==='enabled'||basic[k]===(values[k]??0));
  const matches=(item,weight)=>sameBasic(controls.snapshot().basic,scaled(item,weight));
  const memory=new Map();
  function markLook(){
    const basic=controls.snapshot().basic, fingerprint=JSON.stringify(basic);
    if(!selected || !allLooks().some(x=>x.key===selected.key) || !matches(selected,+mix.value)){
      const prev=memory.get(fingerprint);
      selected=prev && allLooks().find(item=>item.key===prev.key && matches(item,prev.mix));
      mix.value=selected ? prev.mix : 100;
      if(!selected)selected=allLooks().find(item=>matches(item,100));
    }
    for(const {item,button} of cards)button.setAttribute('aria-pressed',String(item.key===selected?.key));
    mix.disabled=!selected;
    presets.querySelector('.look-mix span').textContent=selected?.name||'预设强度';
    presets.querySelector('output').textContent=mix.value+'%';
    $('look-undo').disabled=$('manual-undo').disabled;
    if(selected){
      memory.set(fingerprint,{key:selected.key,mix:+mix.value});
      if(memory.size>80)memory.delete(memory.keys().next().value);
    }
  }
  window.lookSettings=()=>selected ? {look:{key:selected.key,mix:+mix.value}} : {};
  window.restoreLook=look=>{
    if(!loaded){pendingLook=look;return;}
    if(!look)return;
    const item=allLooks().find(x=>x.key===look.key);
    if(item && matches(item,look.mix)){selected=item;mix.value=look.mix;markLook();}
  };
  function applyLook(item,weight,group=false){
    if(!item)return;
    selected=item;
    mix.value=weight;
    controls.applyBasic(scaled(item,weight),group);
    markLook();
    scheduleSave();
    noteLook(item.hint||'个人基础预设');
  }
  mix.onpointerdown=controls.beginLook;
  mix.oninput=()=>applyLook(selected,+mix.value,true);
  mix.onchange=mix.onpointercancel=mix.onblur=controls.endLook;
  $('look-undo').onclick=()=>$('manual-undo').click();
  $('clear-look').onclick=()=>{selected=null;memory.clear();$('basic-reset').click();noteLook(helpLook);};
  function paintLooks(){
    if(!basis || basis.id!==state.mapping)return;
    const settings=controls.snapshot();
    for(const {item,canvas} of cards){
      settings.basic={enabled:true,...item.values};
      const data=window.SpatialManualPixels(basis.before,basis.full,effectiveStrength(),settings);
      if(basis.inset){
        const [t,b,l,r]=basis.inset;
        const {width:w,height:h}=canvas;
        for(let y=0;y<h;y++){
          const start=y*w*4,end=start+w*4;
          if(y<t || y>=h-b)data.set(basis.before.subarray(start,end),start);
          else {
            if(l)data.set(basis.before.subarray(start,start+l*4),start);
            if(r)data.set(basis.before.subarray(end-r*4,end),end-r*4);
          }
        }
      }
      canvas.getContext('2d').putImageData(new ImageData(data,canvas.width,canvas.height),0,0);
    }
  }
  function scheduleLooks(){
    clearTimeout(paintTimer);
    paintTimer=setTimeout(paintLooks,120);
  }
  window.lookBasis=async(id,before,full,matte)=>{
    const sample=async src=>{
      const img=new Image();
      img.src=src;
      await img.decode();
      const surface=document.createElement('canvas');
      surface.width=144;surface.height=88;
      const ctx=surface.getContext('2d');
      const s=Math.max(144/img.width,88/img.height);
      ctx.drawImage(img,(144-img.width*s)/2,(88-img.height*s)/2,img.width*s,img.height*s);
      const inset=matte?.map((v,i)=>Math.max(0,Math.round(v*s+(i<2?88-img.height*s:144-img.width*s)/2)));
      return {pixels:ctx.getImageData(0,0,144,88).data,inset};
    };
    try{
      const pair=await Promise.all([sample(before),sample(full)]);
      if(state.mapping!==id)return;
      basis={id,before:pair[0].pixels,full:pair[1].pixels,inset:pair[0].inset};
      paintLooks();
    }catch{if(state.mapping===id)noteLook('缩略图暂不可用，可点选后看主画面。');}
  };
  async function libraryAction(body){
    if(writing)return;
    writing=true;
    try{
      library=await api('/api/looks',body);
      if(body.action==='add')tab='我的';
      loaded=true;
      drawCards();
      if(pendingLook){window.restoreLook(pendingLook);pendingLook=null;}
      noteLook(body.action==='add'?'已保存到本机「我的」。':helpLook);
    }catch(error){noteLook(error.message);}
    finally{writing=false;}
  }
  function drawCards(){
    lookFilters.forEach(b=>b.setAttribute('aria-pressed',String(b.textContent===tab)));
    grid.scrollTop=0;
    cards=[];
    grid.replaceChildren();
    for(const item of allLooks()){
      const starred=library.stars.includes(item.key);
      const visible=tab==='全部' || (tab==='精选' && builtins.slice(0,6).includes(item)) ||
        (tab==='收藏' && starred) || (tab==='我的' && library.items.includes(item)) || item.category===tab;
      if(!visible)continue;
      const cell=node('div','look-cell'), button=node('button','look-tile');
      const name=node('span','look-name');
      name.textContent=item.name;
      button.title=item.hint||item.name;
      const canvas=node('canvas','look-image');
      canvas.width=144;canvas.height=88;
      button.append(canvas,name);
      button.onclick=()=>applyLook(item,100);
      const star=node('button','look-star',starred?'★':'☆');
      star.title=(starred?'取消收藏':'收藏')+' · '+item.name;
      star.setAttribute('aria-label',star.title);
      star.setAttribute('aria-pressed',String(starred));
      star.onclick=()=>libraryAction({action:'star',key:item.key});
      cell.append(button,star);
      if(tab==='我的'){
        const remove=node('button','look-delete','×');
        remove.title='删除 '+item.name;
        remove.onclick=()=>{if(confirm('删除个人预设「'+item.name+'」？'))libraryAction({action:'remove',key:item.key});};
        cell.append(remove);
      }
      grid.append(cell);
      cards.push({item,button,canvas});
    }
    if(!cards.length)grid.append(node('p','look-empty',tab==='收藏'?'点缩略图上的 ☆ 收藏风格。':'在精调中调好基础参数后，点上方保存。'));
    markLook();
    scheduleLooks();
  }
  lookFilters.forEach(button=>button.onclick=()=>{tab=button.textContent;drawCards();});
  $('save-look').onclick=()=>{
    const basic=controls.snapshot().basic;
    if(!basic.enabled||sameBasic(basic,{})){noteLook('请先选预设或调整基础参数。');return;}
    const name=prompt('为当前基础参数命名（最多 16 字，不包含参考图、HSL 和曲线）');
    if(name?.trim())libraryAction({action:'add',name:name.trim(),basic});
  };
  window.addEventListener('manual-change',()=>{markLook();noteLook(selected?.hint||helpLook);scheduleLooks();});
  window.addEventListener('manual-restored',markLook);
  quick.onclick=()=>{selectPage(1);presets.scrollIntoView({block:'nearest'});};
  drawCards();
  libraryAction({action:'read'});
  q('.implementation-note').remove();
  selectPage(0);
  $('to-grade').onclick=()=>selectPage(1);
  const samples = node('dialog','sample-dialog','<div class="dialog-head"><h2>实拍示例</h2><button class="quiet">关闭 ✕</button></div>');
  samples.setAttribute('aria-label','实拍示例');
  document.body.append(samples);
  const dock = node('div','film-dock');
  stage.append(dock);
  dock.append(strip);
  const cases=strip.querySelector('.course-cases');
  // Keep the alternate resolution accessible without repeating the same movie card.
  const smallCut=cases.querySelector('[data-example=sunset]');
  smallCut.className='secondary';
  smallCut.textContent='暮色 · 小尺寸';
  strip.querySelector('.demo-actions').append(smallCut);
  const filters=node('div','case-filters');
  const intro=node('p','case-key','左侧原片，右侧参考图。选择一组，载入工作台。');
  const screen=node('video','case-screen');
  screen.controls=true;
  screen.playsInline=true;
  screen.preload='none';
  screen.hidden=true;
  screen.setAttribute('aria-label','映色实拍对照短片');
  const launch=node('button','primary watch-reel','▶　连播 32 秒');
  const tabs=['精选','照片','视频'].map((name,i)=>{
    const btn=node('button','case-filter',name);
    btn.onclick=()=>filter(i);
    filters.append(btn);
    return btn;
  });
  function filter(which){
    tabs.forEach((tab,i)=>tab.setAttribute('aria-pressed',String(i===which)));
    [...cases.children].forEach((item,i)=>{
      item.hidden=which===0?i>=6:item.dataset.media!==(which===1?'photo':'video');
    });
  }
  filters.append(launch);
  samples.append(filters,intro,screen);
  function watch(on){
    cases.hidden=on;
    screen.hidden=!on;
    tabs.forEach(b=>b.hidden=on);
    strip.hidden=on;
    intro.textContent=on?'原片与导出对照 · 无声演示 · 按 Esc 关闭':'左侧原片，右侧参考图。选择一组，载入工作台。';
    launch.textContent=on?'返回选片':'▶　连播 32 秒';
    if (on) {
      if(!screen.hasAttribute('src')) screen.src='/showcase.mp4';
      screen.currentTime=0;
      screen.play().catch(()=>{if(!screen.hidden) intro.textContent='未能自动播放。可使用下方播放键，或打开交付目录中的实拍演示。';});
    } else if(screen.hasAttribute('src')) screen.pause();
  }
  launch.onclick=()=>watch(screen.hidden);
  $('browse-samples').onclick=()=>{filter(0);samples.append(strip);samples.showModal();};
  samples.querySelector('button').onclick=()=>samples.close();
  samples.addEventListener('close',()=>{
    watch(false);
    for(const item of cases.children) item.hidden=false;
    dock.append(strip);
  });
  strip.addEventListener('click',event=>{
    if (samples.open && event.target.closest('[data-example],#demo,#video-demo')) samples.close();
  },true);

  const dialog = node('dialog','studio-export');
  dialog.id='export-dialog';
  dialog.setAttribute('aria-label','导出作品');
  document.body.append(dialog);
  const area = $('export-area');
  dialog.append(area);
  area.querySelector('h2').textContent='导出作品';
  const close = node('button','quiet','关闭 ✕');
  close.id='close-export';
  close.onclick=()=>dialog.close();
  area.querySelector('.export-heading').append(close);
  const settings = node('details','output-details','<summary>编码与输出说明</summary>');
  settings.append($('export-note'));
  const run = node('div','export-run');
  run.append($('cancel'),$('export'));
  run.querySelector('#export').textContent='开始导出';
  const download = node('p','download-tip','完成后点击下载，保存位置由浏览器设置决定。');
  const cubeNote=node('p','output-details','色表只记录全局颜色。原片黑边保护不会写入 CUBE，剪辑时请在调色后再加黑边。');
  area.append($('course-cube'),cubeNote,settings,download,run,$('job-area'));
  const check = node('p','output-error');
  check.setAttribute('role','alert');
  area.append(check);
  const mirror = () => {
    check.textContent=$('status').classList.contains('error') ? $('status').textContent : '';
  };
  new MutationObserver(mirror).observe($('status'),{childList:true,attributes:true});
  window.openStudioExport = ()=>{
    if (!dialog.open) dialog.showModal();
    $('format').focus();
  };

  const frame=$('frame-control'), live=$('live-video-panel'), player=$('live-video-player');
  const video=$('live-video-source'), prepare=$('live-video-prepare');
  const options=node('details','video-options','<summary>选帧与切镜</summary>');
  const actions=node('div','video-actions');
  const matched=node('span','frame-label');
  const row=node('div','transport');
  const clock=node('output','play-clock');
  const back=node('button','quiet','静帧');
  back.title='回到静帧对比';
  const resume=node('button','secondary','继续预览');
  resume.onclick=()=>window.setStudioPlayback(true);
  const seek=(step)=>{
    const b=node('button','quiet',step<0?'◀':'▶');
    b.title=step<0?'上一帧':'下一帧';
    b.setAttribute('aria-label',b.title);
    b.onclick=()=>{
      video.pause();
      video.currentTime=Math.max(0,Math.min(video.duration,video.currentTime+step/(Number(video.dataset.rate)||30)));
    };
    return b;
  };
  const stamp=t=>[Math.floor(t/60),Math.floor(t%60)].map(n=>String(n).padStart(2,'0')).join(':');
  const updateTime=()=>{clock.textContent=stamp(video.currentTime||0)+' / '+stamp(video.duration||0);};
  for (const event of ['loadeddata','durationchange','timeupdate']) video.addEventListener(event,updateTime);
  const fullscreen=node('button','quiet','全屏');
  fullscreen.hidden=!player.requestFullscreen;
  fullscreen.onclick=async()=>{
    try {
      if(document.fullscreenElement) await document.exitFullscreen();
      else await player.requestFullscreen();
    } catch { $('live-video-message').textContent='当前窗口不支持全屏，可用专注看图。'; }
  };
  document.addEventListener('fullscreenchange',()=>{fullscreen.textContent=document.fullscreenElement?'退出全屏':'全屏';});
  row.append($('live-video-play'),seek(-1),seek(1),$('live-video-time'),clock,fullscreen,back);
  const previousRow=player.querySelector(':scope > .time-row:not(.course-live-controls)');
  previousRow?.remove();
  player.append(row,q('.course-live-controls'));
  const note=live.querySelector('p:not([id])');
  note.textContent='播放预览包含预设与微调，叠加曲线或 HSL 可能降低帧率。';
  const retry=node('button','quiet','重新找帧');
  retry.onclick=()=>$('course-find').click();
  options.append(frame,$('video-cut-tools'));
  actions.append(prepare,resume,matched,retry);
  live.prepend(actions);
  live.append(options,note);
  window.setStudioPlayback = on => {
    if (!on) {
      video.pause();
      if (document.fullscreenElement===player) document.exitFullscreen().catch(()=>{});
    }
    stage.classList.toggle('playing-view',on);
    resume.hidden=on || player.hidden;
    prepare.hidden=!player.hidden;
    if (on) {options.open=false;stage.scrollTop=0;}
  };
  back.onclick=()=>window.setStudioPlayback(false);
  $('course-use-time').addEventListener('click',()=>window.setStudioPlayback(false));
  window.setStudioPlayback(false);
  let lastPair='';
  function refresh(){
    const ready=!!state.mapping;
    const key=[state.target?.id,state.reference?.id].join('/');
    if (ready && key!==lastPair) {
      lastPair=key;
      more.open=false;
      selectPage(1);
    }
    dock.hidden=!!(state.target || state.reference);
    $('to-grade').disabled=!ready;
    $('top-export').textContent=state.job?'导出中…':!$('result-links').hidden?'查看导出 ↗':'导出 ↗';
    $('course-hint').hidden=ready;
    const standalone=ready && !state.reference;
    quick.hidden=!state.target;
    quick.disabled=!ready;
    removeRef.hidden=!state.reference || !state.target;
    modes.hidden=clone.hidden=more.hidden=standalone;
    presets.hidden=!ready;
    if(ready && lastPaint!==state.mapping+'/'+effectiveStrength()){
      lastPaint=state.mapping+'/'+effectiveStrength();
      scheduleLooks();
    }
    if(!ready && basis){basis=null;for(const {canvas} of cards)canvas.getContext('2d').clearRect(0,0,144,88);}
    $('course-compare').hidden=standalone;
    $('course-strength').parentElement.hidden=standalone;
    pair.firstChild.textContent=standalone?'添加参考图，使用智能分区或统一风格':ready?'参考图 · 更换素材':'选择原片和参考图';
    $('format').querySelector('[value=mp4]').hidden=state.target?.kind!=='video';
    $('format').querySelector('[value=png]').hidden=state.target?.kind==='video';
    $('browse-samples').hidden=!dock.hidden && document.body.classList.contains('show-film');
    $('to-grade').hidden=!ready || standalone;
    if (!ready && $('status').classList.contains('error') && state.target && state.reference) more.open=true;
    refMore.hidden=!state.reference;
    syncPaddingTools();
    const found=$('course-match').dataset.matched==='true';
    const sameFrame=found && ready && state.target?.kind==='video';
    const seconds=Number($('frame-time').value).toFixed(3);
    matched.textContent=sameFrame?'已匹配参考帧':'';
    frameNote.textContent=sameFrame?'同帧参考 · 左侧为原片 '+seconds+' 秒，右侧为对应调色图。':'';
    frameNote.hidden=!sameFrame;
    if (hints.open) refreshMeta();
    retry.hidden=!ready || found || standalone;
    retry.disabled=$('course-find').disabled;
    $('actual-time').hidden=true;
    $('course-match').hidden=found || !$('course-match').textContent;
    const cube=$('format').value==='cube';
    cubeNote.hidden=!cube;
    $('course-cube').hidden ||= !$('format').querySelector('[value=cube]').disabled;
    if(!cube && $('course-cube').hidden) $('fixed-cube-status').hidden=true;
    // A warning about an estimate or a failed match belongs next to the relevant choice.
    if (ready && !found && state.target?.kind==='video') retry.title=$('course-match').textContent;
  }
  return {refresh};
}
