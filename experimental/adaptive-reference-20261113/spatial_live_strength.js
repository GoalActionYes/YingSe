// Play original and fully graded pixels through a single decoded video.
window.strengthVideo = (() => {
  const panel = $('live-video-panel');
  const video = $('live-video-source');
  const canvas = $('live-video-canvas');
  const prepare = $('live-video-prepare');
  const play = $('live-video-play');
  const timeline = $('live-video-time');
  const message = $('live-video-message');
  const ctx = canvas.getContext('2d', {alpha: false});
  let active = null;
  let frameRequest = null;

  function currentKey() {
    return state.target?.kind === 'video' && state.mapping
      ? JSON.stringify([state.target.id, state.mapping, state.videoCutFrames ?? []])
      : null;
  }

  function draw() {
    if (!active?.ready || video.readyState < 2) return;
    const {width, height} = canvas;
    ctx.globalAlpha = 1;
    ctx.drawImage(video, 0, 0, width, height, 0, 0, width, height);
    ctx.globalAlpha = effectiveStrength();
    ctx.drawImage(video, width, 0, width, height, 0, 0, width, height);
    ctx.globalAlpha = 1;
    timeline.value = video.currentTime;
  }

  function stopFrame() {
    if (frameRequest === null) return;
    if (video.cancelVideoFrameCallback) video.cancelVideoFrameCallback(frameRequest);
    else cancelAnimationFrame(frameRequest);
    frameRequest = null;
  }

  function scheduleFrame() {
    if (frameRequest !== null || video.paused || !active?.ready) return;
    const next = () => {
      frameRequest = null;
      draw();
      scheduleFrame();
    };
    frameRequest = video.requestVideoFrameCallback
      ? video.requestVideoFrameCallback(next) : requestAnimationFrame(next);
  }

  function cancel(jobId) {
    if (jobId) api('/api/jobs/' + jobId + '/cancel', {}).catch(() => {});
  }

  function clear() {
    const previous = active;
    active = null;
    stopFrame();
    video.pause();
    if (video.hasAttribute('src')) {
      video.removeAttribute('src');
      video.load();
    }
    $('live-video-player').hidden = true;
    message.textContent = '';
    if (previous && !previous.href) cancel(previous.jobId);
  }

  function sync() {
    panel.hidden = state.target?.kind !== 'video';
    const key = currentKey();
    if (active && active.key !== key) clear();
    prepare.disabled = !key || Boolean(active?.href);
    prepare.textContent = active && !active.href ? '取消准备' : '准备播放预览';
    draw();
  }

  async function poll(record) {
    try {
      const output = await api('/api/jobs/' + record.jobId);
      if (record !== active) return;
      if (output.status === 'done') {
        record.href = '/api/jobs/' + record.jobId + '/play';
        record.width = output.settings.preview_panel_width;
        video.src = record.href;
        message.textContent = '正在载入播放预览…';
        sync();
      } else if (output.status === 'error' || output.status === 'cancelled') {
        clear();
        message.textContent = output.error || '已取消播放预览。';
        sync();
      } else {
        message.textContent = '准备播放预览 · ' + Math.round(output.progress * 100) + '%';
        setTimeout(() => { if (record === active) poll(record); }, 450);
      }
    } catch (error) {
      if (record !== active) return;
      clear();
      message.textContent = error.message;
      sync();
    }
  }

  prepare.addEventListener('click', async () => {
    if (active) {
      clear();
      message.textContent = '已取消播放预览。';
      sync();
      return;
    }
    const key = currentKey();
    if (!key) return;
    const record = {key};
    active = record;
    sync();
    message.textContent = '正在准备播放预览…';
    try {
      const job = await api('/api/video-strength-preview', {
        mapping_id: state.mapping, media_id: state.target.id, ...videoCutSettings('mp4')
      });
      if (record !== active) {
        cancel(job.id);
        return;
      }
      record.jobId = job.id;
      poll(record);
    } catch (error) {
      if (record !== active) return;
      clear();
      message.textContent = error.message;
      sync();
    }
  });

  video.addEventListener('loadeddata', () => {
    if (!active?.href || video.getAttribute('src') !== active.href) return;
    if (video.videoWidth !== active.width * 2) {
      clear();
      message.textContent = '播放预览的画面尺寸不匹配。';
      sync();
      return;
    }
    canvas.width = active.width;
    canvas.height = video.videoHeight;
    timeline.max = video.duration;
    active.ready = true;
    $('live-video-player').hidden = false;
    message.textContent = '';
    draw();
  });
  video.addEventListener('error', () => {
    if (!active?.href) return;
    clear();
    message.textContent = '无法播放预览。请重试或查看导出成片。';
    sync();
  });
  video.addEventListener('seeked', draw);
  video.addEventListener('play', () => {
    play.textContent = '暂停';
    scheduleFrame();
  });
  video.addEventListener('pause', () => {
    play.textContent = '播放';
    stopFrame();
    draw();
  });
  timeline.addEventListener('input', () => { video.currentTime = timeline.valueAsNumber; });
  play.addEventListener('click', async () => {
    if (video.paused) {
      try { await video.play(); }
      catch (error) { message.textContent = '播放未开始：' + error.message; }
    } else {
      video.pause();
    }
  });
  sync();
  return {sync};
})();
