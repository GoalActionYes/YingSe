'use strict';
// UI acceptance against our own isolated app, not automation of a user's desktop.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const [url, fixtures, out, executablePath, modulePath, mode, paddedReference] = process.argv.slice(2);
const requireMOV = mode==='aligned-cube-mov';
const requireCube = mode==='aligned-cube' || requireMOV;
const cuts = mode==='cuts' || mode==='live';
const playback = mode==='playback' || cuts;
const {chromium} = require(modulePath);

async function main() {
  const browser = await chromium.launch({executablePath, headless:true});
  let context,page;
  const report = {browser:browser.version(), page_errors:[], failed_requests:[]};
  const replacedVideoSources=new Set();
  let liveRequests = 0;
  const settled = () => page.waitForFunction(() => state.mapping && !state.previewRunning && !state.previewNext && fastStrength.basis && !fastStrength.pending && !document.getElementById('after').hidden, null, {timeout:30000});
  const decoded = () => page.evaluate(async () => {await document.getElementById('after').decode();});
  async function authoritativePreview() {
    const expected = await page.evaluate(async () => (await api('/api/preview',{
      mapping_id:state.mapping,strength:effectiveStrength(),adjustments:controls.snapshot(),interactive:true
    })).after);
    await page.waitForFunction(src => document.getElementById('after').src === src, expected);
    await decoded();
    return expected;
  }
  async function exportFile(kind, name = "browser-export."+kind, encoding) {
    await page.selectOption('#format',kind);
    if (encoding) await page.selectOption('#cube-encoding',encoding);
    const settings=await page.evaluate(()=>({mapping_id:state.mapping,media_id:state.target.id,strength:effectiveStrength(),adjustments:controls.snapshot()}));
    const started = Date.now();
    await page.click('#export');
    await page.locator('#result-links').waitFor({state:'visible',timeout:60000});
    const throughReadyMs = Date.now() - started;
    const href = await page.locator('#result-link').getAttribute('href');
    const response = await context.request.get(url+href);
    assert.equal(response.status(),200);
    if (encoding === 'rec709-gamma24') {
      assert.match(response.headers()['content-disposition'], /rec709-gamma24\.cube/);
      const receipt = await context.request.get(url+await page.locator('#report-link').getAttribute('href'));
      assert.equal((await receipt.json()).settings.color_space,'Rec.709 Gamma 2.4 SDR');
    }
    const bytes = await response.body();
    assert(bytes.length>100);
    fs.writeFileSync(path.join(out,name),bytes);
    return {bytes:bytes.length,download_link_visible:true,settings,through_ready_ms:throughReadyMs};
  }
  try {
    context = await browser.newContext({viewport:{width:1440,height:1000},deviceScaleFactor:1});
    page = await context.newPage();
    page.on('request', request => {
      if(request.method()==='POST' && new URL(request.url()).pathname==='/api/video-strength-preview')liveRequests++;
    });
    page.on('pageerror', error => report.page_errors.push(error.message));
    page.on('requestfailed', request => {
      const pathname=new URL(request.url()).pathname;
      const error=request.failure()?.errorText;
      if(error==='net::ERR_ABORTED' && replacedVideoSources.has(pathname))return;
      report.failed_requests.push({path:pathname,error});
    });
    await page.goto(url,{waitUntil:'networkidle'});
    assert.match(await page.title(),/自适应/);
    await page.setInputFiles('#target-file',path.join(fixtures,'target.png'));
    await page.waitForFunction(() => state.target && state.uploading===0);
    await page.setInputFiles('#reference-file',path.join(fixtures,'reference.png'));
    await settled(); await decoded();
    report.photo_import={width:await page.locator('#after').evaluate(im=>im.naturalWidth),height:await page.locator('#after').evaluate(im=>im.naturalHeight)};
    await page.screenshot({path:path.join(out,'photo.png'),fullPage:true});

    if(requireCube){
      const cube = page.locator('#format option[value=cube]');
      assert(await cube.evaluate(o => !o.hidden && !o.disabled));
      assert.match(await page.locator('#fixed-cube-status').textContent(), /同画面校验通过，可导出 CUBE/);
      await page.locator('#strength-number').fill('50');
      await page.locator('#strength-number').blur();
      await page.locator('#adjust-brightness-number').fill('10');
      await page.locator('#adjust-brightness-number').blur();
      await settled();
      report.cube_photo = await exportFile('cube','browser-photo.cube');
      await page.waitForFunction(() => document.getElementById('save-state').textContent.includes('已保存'));
      await page.reload({waitUntil:'networkidle'});
      await settled();
      assert.equal(await page.inputValue('#format'),'cube');
      assert.match(await page.locator('#fixed-cube-status').textContent(), /可导出 CUBE/);
      assert.equal(await page.inputValue('#cube-encoding'),'srgb');
      assert.equal(await page.inputValue('#strength'),'50');
      assert.equal(await page.inputValue('#adjust-brightness-number'),'10');
      report.cube_photo_gamma24 = await exportFile('cube','browser-photo-gamma24.cube','rec709-gamma24');
      await page.waitForFunction(() => document.getElementById('save-state').textContent.includes('已保存'));
      await page.reload({waitUntil:'networkidle'});
      await settled();
      assert.equal(await page.inputValue('#format'),'cube');
      assert.equal(await page.inputValue('#cube-encoding'),'rec709-gamma24');
      assert.equal(await page.inputValue('#adjust-brightness-number'),'10');
      report.cube_gamma24_restore=true;
      await page.click('#manual-reset');
      await page.locator('#strength-number').fill('0');
      await page.locator('#strength-number').blur();
      assert(await cube.evaluate(o => o.disabled));
      assert.equal(await page.inputValue('#format'),'png');
      assert(!await page.locator('#cube-encoding').isVisible());
      await page.locator('#strength-number').fill('100');
      await page.locator('#strength-number').blur();
      await settled();
      report.cube_restore_and_zero_bypass=true;
    }

    // Deliberately hold preview HTTP responses: a successful local paint must precede them.
    await page.route('**/api/preview',async route=>{await new Promise(resolve=>setTimeout(resolve,1200));await route.continue();});
    async function changeAndMeasure(id,value) {
      return page.evaluate(async ({id,value}) => {
        const image=document.getElementById('after'),old=image.src,start=performance.now();
        const painted=new Promise((resolve,reject)=>{
          const timeout=setTimeout(()=>{observer.disconnect();reject(Error('No decoded preview within 1000ms: '+JSON.stringify({id,value,eligible:fastStrength.eligible(),basis:!!fastStrength.basis,current:fastStrength.current(),key:fastStrength.key,serverSignature:fastStrength.serverSignature,pending:!!fastStrength.pending,frame:fastStrength.frame})));},1000);
          const observer=new MutationObserver(async()=>{
            if(image.src===old)return;
            observer.disconnect();
            try {await image.decode();await new Promise(requestAnimationFrame);clearTimeout(timeout);resolve(performance.now()-start);}
            catch(error){clearTimeout(timeout);reject(error);}
          });observer.observe(image,{attributes:true,attributeFilter:['src']});
        });
        const input=document.getElementById(id);input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));
        return painted;
      },{id,value});
    }
    const strength=report.strength_local_decoded_ms=[];
    for(const value of [0,10,20,30,40,50,60,70,80,90,100,70,40,10]) strength.push(await changeAndMeasure('strength',value));
    await settled();
    report.strength_local_decoded_ms=strength;
    const manual=report.manual_local_decoded_ms=[];
    for(const value of [5,10,15,20,25,30,20,10,0]) manual.push(await changeAndMeasure('adjust-temperature',value));
    await settled();
    report.manual_local_decoded_ms=manual;
    report.preview_http_delay_ms=1200;
    await page.unroute('**/api/preview');
    const matches=await page.evaluate(async()=>{
      const result=await api('/api/preview',{mapping_id:state.mapping,strength:effectiveStrength(),adjustments:controls.snapshot(),interactive:true});
      return result.after===document.getElementById('after').src;
    });
    assert(matches,'Latest UI preview does not match the final server render');
    report.latest_preview_matches_server=true;

    let paddedPreview;
    if(paddedReference){
      const normalPreview = await authoritativePreview();
      await page.setInputFiles('#reference-file', paddedReference);
      await settled(); await decoded();
      paddedPreview = await authoritativePreview();
      assert(paddedPreview!==normalPreview,'The padded input must expose a real regression');
      await page.locator('#adjust-brightness-number').fill('16');
      await page.locator('#adjust-brightness-number').blur();
      await settled();
      await page.click('#reference-black-padding');
      await page.waitForFunction(() => state.reference?.metadata?.uncropped_reference_id && state.mapping);
      await settled(); await decoded();
      assert.equal(await page.inputValue('#adjust-brightness-number'),'16');
      await page.click('#manual-undo');
      assert.equal(await page.inputValue('#adjust-brightness-number'),'0');
      await settled();
      assert(await authoritativePreview()===normalPreview,'Crop must restore the unpadded preview');
      await page.click('#manual-redo');
      assert.equal(await page.inputValue('#adjust-brightness-number'),'16');
      await page.click('#manual-undo');
      await settled();
      report.reference_padding={restored_unpadded_preview:true,manual_history_retained:true};
    }
    await page.locator('#adjust-brightness-number').fill('18');
    await page.locator('#adjust-brightness-number').blur();
    await settled();
    await page.click('#manual-undo');
    assert.equal(await page.inputValue('#adjust-brightness-number'),'0');
    await page.click('#manual-redo');
    assert.equal(await page.inputValue('#adjust-brightness-number'),'18');
    await settled();
    report.undo_redo=true;
    await page.click('#view-compare');
    assert.equal(await page.locator('#comparison').getAttribute('data-view'),'compare');
    await page.click('#tab-curves');
    const curvesBefore=await page.evaluate(()=>JSON.stringify(controls.snapshot().curves));
    await page.click('#curve-pick');
    await page.locator('#after').click();
    await page.waitForFunction(()=>document.getElementById('curve-sample-info').textContent.includes('原图像素'));
    assert.equal(await page.evaluate(()=>JSON.stringify(controls.snapshot().curves)),curvesBefore);
    report.curve_sample={text:await page.textContent('#curve-sample-info'),does_not_edit_curve:true};
    await page.screenshot({path:path.join(out,'curve-sample.png'),fullPage:true});
    report.png_export=await exportFile('png');
    await page.waitForFunction(()=>document.getElementById('save-state').textContent.includes('已保存'));
    await page.reload({waitUntil:'networkidle'});
    await settled();
    assert.equal(await page.inputValue('#adjust-brightness-number'),'18');
    assert.equal(await page.inputValue('#strength'),'10');
    report.project_restore=true;
    if(paddedReference){
      assert.equal(await page.locator('#reference-black-padding').textContent(),'恢复参考原图');
      await page.locator('#adjust-brightness-number').fill('0');
      await page.locator('#adjust-brightness-number').blur();
      await settled();
      await page.click('#reference-black-padding');
      await page.waitForFunction(() => !state.reference?.metadata?.uncropped_reference_id && state.mapping);
      await settled(); await decoded();
      assert(await authoritativePreview()===paddedPreview,'Restoring must return the padded preview');
      await page.click('#reference-black-padding');
      await page.waitForFunction(() => state.reference?.metadata?.uncropped_reference_id && state.mapping);
      await settled();
      report.reference_padding.reversible_after_restore=true;
    }

    await page.setInputFiles('#target-file',path.join(fixtures,'input-audio.mp4'));
    await settled(); await decoded();
    assert.equal(await page.inputValue('#format'),'mp4');
    await page.locator('#frame-time').fill('1');
    await page.click('#frame-load');
    await settled(); await decoded();
    if(requireCube){
      assert(await page.locator('#format option[value=cube]').evaluate(o => o.hidden && o.disabled));
      assert.match(await page.locator('#fixed-cube-status').textContent(), /可导出 MP4 或 MOV。.*应用此帧/);
      report.cube_hidden_for_different_content=true;
    }
    if(mode==='aligned' || requireCube){
      await page.setInputFiles('#reference-file',path.join(fixtures,'video-reference.png'));
      await settled(); await decoded();
    }
    if(requireCube){
      assert(await page.locator('#format option[value=cube]').evaluate(o => !o.hidden && !o.disabled));
      assert.match(await page.locator('#fixed-cube-status').textContent(), /同画面校验通过，可导出 CUBE/);
      assert.match(await page.locator('#fixed-cube-status').textContent(), /整段视频使用同一套固定颜色映射/);
      assert.doesNotMatch(await page.locator('#status').textContent(), /视频逐帧自适应处理/);
      report.cube_from_video_frame = await exportFile('cube','browser-video.cube','srgb');
      report.cube_video_gamma24 = await exportFile('cube','browser-video-gamma24.cube','rec709-gamma24');
    }
    report.video_import_and_frame_select=true;
    await page.screenshot({path:path.join(out,'video.png'),fullPage:true});
    if(playback){
      await page.click('#tab-basic');
      await page.click('#manual-reset');
      await page.locator('#strength-number').fill('80');
      await page.locator('#strength-number').blur();
      await settled();
      const initial = await exportFile('mp4','browser-video-auto.mp4');
      assert.equal(initial.settings.strength,.8);
      assert.equal(initial.settings.adjustments.basic.brightness,0);
      await page.locator('#export-video-playback').waitFor({state:'visible'});
      await page.waitForFunction(()=>document.getElementById('export-video-playback').readyState>=2);
      replacedVideoSources.add(await page.locator('#export-video-playback').getAttribute('src'));
      if(cuts){
        await page.locator('#video-cut-tools summary').click();
        await page.click('#cut-use-preview');
        assert.equal(await page.inputValue('#cut-time'),'1');
        await page.click('#cut-add');
        await page.locator('#export-video-playback').waitFor({state:'hidden'});
        await page.click('#cut-add');
        assert.equal(await page.locator('#cut-list li').count(),1);
        await page.locator('#cut-time').fill('1.5');
        await page.click('#cut-add');
        await page.getByRole('button',{name:/移除切镜 1\.500/}).click();
        if(paddedReference){
          await page.click('#reference-black-padding');
          await page.waitForFunction(() => !state.reference?.metadata?.uncropped_reference_id && state.mapping);
          await settled();
          assert.match(await page.locator('#cut-list li').textContent(),/帧 30/);
          await page.click('#reference-black-padding');
          await page.waitForFunction(() => state.reference?.metadata?.uncropped_reference_id && state.mapping);
          await settled();
          assert.match(await page.locator('#cut-list li').textContent(),/帧 30/);
          report.reference_padding.retained_video_cuts=true;
        }
        await page.waitForFunction(()=>document.getElementById('save-state').textContent.includes('已保存'));
        await page.reload({waitUntil:'networkidle'});
        await settled();
        await page.locator('#video-cut-tools summary').click();
        assert.match(await page.locator('#cut-list li').textContent(),/帧 30/);
        await page.locator('#video-cut-tools').screenshot({path:path.join(out,'video-cut-tools.png')});
      }
      await page.locator('#adjust-brightness-number').fill('18');
      await page.locator('#adjust-brightness-number').blur();
      await page.locator('#export-video-playback').waitFor({state:'hidden'});
      assert.equal(await page.locator('#export-video-playback').getAttribute('src'),null);
      await page.locator('#adjust-temperature-number').fill('12');
      await page.locator('#adjust-temperature-number').blur();
      await settled();
      report.playback={ordinary_mp4_playable:true,old_result_hidden_after_edit:true};
    }
    if(mode==='live'){
      const prepareAt = Date.now();
      await page.click('#live-video-prepare');
      await page.locator('#live-video-canvas').waitFor({state:'visible',timeout:60000});
      const preparedMs = Date.now() - prepareAt;
      const liveSource = await page.locator('#live-video-source').getAttribute('src');
      const packed = await context.request.get(url+liveSource);
      assert.equal(packed.status(),200);
      fs.writeFileSync(path.join(out,'browser-live-source.mp4'),await packed.body());
      await page.click('#live-video-play');
      await page.waitForFunction(() => document.getElementById('live-video-source').currentTime > .25);
      const measured = await page.evaluate(() => {
        const video=document.getElementById('live-video-source');
        const canvas=document.getElementById('live-video-canvas');
        const ctx=canvas.getContext('2d');
        const {width,height}=canvas;
        const change=strength=>{
          const control=document.getElementById('strength');
          control.value=strength;
          control.dispatchEvent(new Event('input',{bubbles:true}));
          return ctx.getImageData(width/4,height/4,width/2,height/2).data;
        };
        const time=video.currentTime;
        const before=change(0), full=change(100), half=change(50);
        change(80);
        let sum=0,error=0;
        for(let i=0;i<before.length;i++){
          if(i%4===3)continue;
          sum+=Math.abs(before[i]-full[i]);
          error=Math.max(error,Math.abs(half[i]-(before[i]+full[i])/2));
        }
        return {time, active:!video.paused, width, height,
                exampleDifference:sum/(before.length*.75), maxMixError:error};
      });
      assert(measured.active && measured.exampleDifference>2 && measured.maxMixError<=2,JSON.stringify(measured));
      await page.waitForFunction(time=>document.getElementById('live-video-source').currentTime>time+.15,measured.time);
      assert.equal(liveRequests,1);
      await page.click('#live-video-play');
      replacedVideoSources.add(liveSource);
      report.live_strength={...measured,preparedMs,preparations:liveRequests,continuousPlayback:true};
    }
    report.mp4_export=await exportFile('mp4');
    if(playback){
      const player=page.locator('#export-video-playback');
      await player.waitFor({state:'visible'});
      await page.waitForFunction(()=>document.getElementById('export-video-playback').readyState>=2);
      assert.equal(report.mp4_export.settings.adjustments.basic.brightness,18);
      assert.equal(report.mp4_export.settings.adjustments.basic.temperature,12);
      const track=await player.evaluate(async video=>{
        await new Promise((resolve,reject)=>{
          video.addEventListener('seeked',resolve,{once:true});
          video.addEventListener('error',()=>reject(Error('Media error while seeking')),{once:true});
          video.currentTime=1.25;
        });
        video.muted=true;
        await video.play();
        await new Promise(resolve=>setTimeout(resolve,260));
        video.pause();
        return {width:video.videoWidth,height:video.videoHeight,duration:video.duration,played_to:video.currentTime};
      });
      assert(track.played_to>1.35 && track.width===640 && track.height===360);
      Object.assign(report.playback,track);
      await player.screenshot({path:path.join(out,'video-playback.png')});
      if(cuts){
        const href=await page.locator('#report-link').getAttribute('href');
        const response=await context.request.get(url+href);
        assert.equal(response.status(),200);
        const job=await response.json();
        assert.deepEqual(job.settings.video_cut_frames,[30]);
        assert.deepEqual(job.settings.video_cut_frames_applied,[30]);
        report.video_cut_roundtrip={frames:job.settings.video_cut_frames_applied,retained_after_reload:true};
        replacedVideoSources.add(await player.getAttribute('src'));
        await page.setInputFiles('#target-file',path.join(fixtures,'target.png'));
        await settled();
        assert.equal(await page.locator('#video-cut-tools').isVisible(),false);
        assert.equal(await page.locator('#cut-list li').count(),0);
        if(mode==='live')assert.equal(await page.locator('#live-video-source').getAttribute('src'),null);
        report.video_cut_roundtrip.cleared_on_target_replacement=true;
      }
    }
    if(requireMOV){
      const previousPlayback = await page.locator('#export-video-playback').getAttribute('src');
      if(previousPlayback)replacedVideoSources.add(previousPlayback);
      await page.setInputFiles('#reference-file',path.join(fixtures,'reference.png'));
      await settled();
      assert(await page.locator('#format option[value=cube]').evaluate(o => o.hidden && o.disabled));
      assert(!await page.locator('#cube-encoding').isVisible());
      await page.click('#tab-basic');
      await page.click('#manual-reset');
      await page.locator('#strength-number').fill('80');
      await page.locator('#strength-number').blur();
      await page.locator('#video-cut-tools summary').click();
      await page.locator('#cut-time').fill('1.2');
      await page.click('#cut-add');
      await settled();
      report.editing_mov = await exportFile('mov','browser-editing.mov');
      const receipt = await context.request.get(url+await page.locator('#report-link').getAttribute('href'));
      const job = await receipt.json();
      assert.equal(job.kind,'mov');
      assert.equal(job.settings.fps_rational,'25');
      assert.equal(job.settings.frames,75);
      assert.deepEqual(job.settings.video_cut_frames,[36]);
      assert.deepEqual(job.settings.video_cut_frames_applied,[30]);
      await page.locator('#export-video-review').waitFor({state:'hidden'});
      await page.waitForFunction(() => document.getElementById('save-state').textContent.includes('已保存'));
      await page.reload({waitUntil:'networkidle'});
      await settled();
      assert.equal(await page.inputValue('#format'),'mov');
      assert.match(await page.locator('#cut-list').textContent(),/帧 36/);
      report.editing_mov.restore_and_cut_mapping=true;
      report.editing_mov.output=job.settings;
    }
    assert.deepEqual(report.page_errors,[]);
    assert.deepEqual(report.failed_requests,[]);
    report.passed=true;
  } catch(error) {
    report.failure=error.stack;
    report.status=page?await page.locator('#status').textContent().catch(()=>null):null;
    if(page)await page.screenshot({path:path.join(out,'failure.png'),fullPage:true}).catch(()=>{});
    throw error;
  } finally {
    try {fs.writeFileSync(path.join(out,'browser-results.json'),JSON.stringify(report,null,2));}
    finally {try {if(context)await context.close();}finally {await browser.close();}}
  }
}
process.stdin.once('data',()=>{
  process.stdin.pause();
  main().catch(error=>{console.error(error.stack);process.exitCode=1;});
});
