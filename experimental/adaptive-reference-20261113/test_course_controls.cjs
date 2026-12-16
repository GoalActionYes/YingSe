// In-memory event integration. Requires a throw-away course server, jsdom and the local teaching examples.
// No installed browsers, mouse drivers, GUI automation, or external web services.
const {JSDOM} = require('jsdom');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const origin = process.env.YINGSE_TEST_SERVER;
const tick = ms => new Promise(resolve=>setTimeout(resolve, ms));

async function page() {
  assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  const read = async path => {
    const res = await fetch(new URL(path, origin));
    assert.equal(res.status, 200, path);
    return res.text();
  };
  const dom = new JSDOM(await read('/'), {runScripts:'outside-only',url:origin,pretendToBeVisual:true});
  const w = dom.window;
  const id = key => w.document.getElementById(key);
  const problems = [], layers = [];
  w.addEventListener('error', e => {problems.push(e.message);});
  const PixelArray=w.Uint8ClampedArray;
  w.HTMLCanvasElement.prototype.getContext = () => ({
    globalAlpha:1, putImageData(){}, clearRect(){}, drawImage(){layers.push(this.globalAlpha);},
    getImageData(x,y,w,h) {
      return {data:PixelArray.from({length:w*h*4},(_,i)=>[20,90,150,255][i%4])};
    }
  });
  w.HTMLMediaElement.prototype.load = function(){};
  w.HTMLMediaElement.prototype.pause = function(){};
  w.HTMLDialogElement.prototype.showModal = function(){this.open=true;};
  w.HTMLDialogElement.prototype.close = function(){this.open=false;};
  // Headers can arrive long before a large PNG body has finished. Track both
  // phases so that closing jsdom cannot race the last autosave or a preview.
  let pending=0,activity=Date.now();
  const track=async fn=>{
    pending++;
    try {return await fn();}
    finally {pending--;activity=Date.now();}
  };
  w.fetch = (path, init) => track(async ()=>{
    const res = await fetch(new URL(path, origin), init);
    if (!res.ok && path !== '/api/projects/latest') problems.push([path,res.status,await res.clone().text()]);
    const json=res.json.bind(res);
    res.json=()=>track(json);
    return res;
  });
  for (const script of w.document.querySelectorAll('script[src]')) {
    const src=script.getAttribute('src');
    require('node:vm').runInContext(await read(src), dom.getInternalVMContext(), {filename:src});
  }
  const wait = async (fn, label) => {
    const started = Date.now();
    while (!fn()) {
      if (problems.length || Date.now()-started>120000) {
        throw Error(JSON.stringify([label,problems,id('status').textContent,id('job-status').textContent,
          id('course-summary').textContent,id('live-video-message').textContent]));
      }
      await tick(70);
    }
  };
  const input = (key,value,event='input') => {
    id(key).value = value;
    id(key).dispatchEvent(new w.Event(event, {bubbles:true}));
  };
  const click = key => {assert.ok(!id(key).disabled, key+' disabled');id(key).click();};
  const settle=async ()=>{
    // Include the 350 ms save debounce and 500 ms export poll.
    await wait(()=>pending===0 && Date.now()-activity>650,'API response bodies and delayed saves');
    assert.deepEqual(problems,[]);
  };
  return {dom,w,id,click,wait,input,layers,problems,settle};
}

test('course controls, real API, saved project and preview transport', {skip:!origin}, async t => {
  const first = await page();
  t.after(()=>first.dom.window.close());
  const {id,click,input,wait,w}=first;
  const ready = label => id('course-route').textContent===label && !id('course-compare').disabled;
  await wait(()=>!id('save-state').textContent.includes('将在'), 'initial');
  assert.ok(id('comparison').classList.contains('sample-mode'));
  const examples = Array.from(w.document.querySelectorAll('.course-cases [data-example]'),b=>b.dataset.example);
  assert.deepEqual(examples.slice(0,4),['piano','surf','parrots','dusk']);
  assert.ok(examples.includes('failure') && examples.includes('movie'));
  assert.equal(examples.length,11);
  assert.ok(w.document.querySelector('.demo-actions [data-example=sunset]'));
  assert.equal(w.document.querySelectorAll('.case-ref').length,11);
  assert.match(w.document.querySelector('.sample-caption').textContent,/冷蓝室内/);
  assert.equal(id('comparison').dataset.view,'wipe');
  click('layout-button');
  assert.equal(id('layout-menu').hidden,false);
  click('layout-left');
  assert.ok(w.document.body.classList.contains('show-left'));
  click('layout-film');
  assert.ok(!w.document.body.classList.contains('show-film'));
  click('layout-film');
  click('layout-left');
  click('studio-focus');
  assert.ok(w.document.body.classList.contains('focus-mode'));
  w.document.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape'}));
  assert.ok(!w.document.body.classList.contains('focus-mode'));
  w.document.querySelector('[data-example="harbor"]').click();
  await wait(()=>ready('智能分区') && !id('after').hidden,'initial analysis');
  assert.ok(!id('comparison').classList.contains('sample-mode'));
  const tools=w.document.querySelector('.reference-padding-tools');
  assert.equal(tools.hidden,false);
  assert.equal(tools.firstElementChild.disabled,false);
  assert.equal(tools.lastElementChild.disabled,true);
  for(const key of ['manual-undo','manual-redo']){
    assert.ok(id(key).querySelector('svg[aria-hidden="true"]'));
    assert.ok(id(key).getAttribute('aria-label'));
  }
  click('view-wipe');
  input('wipe-position',68);
  assert.equal(id('comparison').style.getPropertyValue('--split'),'68%');
  assert.equal(id('comparison').dataset.view,'wipe');
  click('view-result');
  assert.equal(id('comparison').dataset.view,'result');
  assert.equal(id('format').querySelector('[value="cube"]').disabled, true);
  assert.match(id('course-hint').textContent,/推荐智能分区/);
  assert.equal(id('studio-page-1').hidden,false);
  assert.ok(!w.document.body.textContent.includes('null'));
  assert.equal(w.document.querySelectorAll('.studio-page:not([hidden])').length,1);
  assert.equal(w.document.querySelector('.film-dock').hidden,true);
  assert.equal(id('studio-page-0').hidden,true);
  click('top-export');
  assert.ok(id('export-dialog').open);
  assert.match(id('course-cube').textContent,/切换/);
  click('close-export');
  assert.ok(!id('export-dialog').open);
  assert.equal(id('course-cube').disabled,false);
  input('adjust-brightness', 15);
  click('reset');
  assert.equal(id('strength').value,'0');
  assert.equal(id('adjust-brightness').value,'15');
  input('strength',73);
  click('course-compare');
  await wait(()=>!id('course-use-tone').disabled,'paired renders');
  for (const name of ['source','ref','left','right']) assert.match(id('board-'+name).src,/^data:image\/png;base64,/);
  assert.notEqual(id('board-left').src,id('board-right').src);
  for(const name of ['source','left','right']) {
    Object.defineProperties(id('board-'+name),{naturalWidth:{value:768},naturalHeight:{value:512}});
  }
  click('course-read');
  for(const name of ['source','left','right']) {
    assert.match(id('board-'+name+'-rgb').textContent,/RGB\s+20\s+\/\s+90\s+\/\s+150/);
  }
  assert.match(id('course-foot').textContent,/9 × 9/);
  click('course-zoom');
  assert.equal(id('course-grid').classList.contains('is-zoomed'),true);
  click('course-use-tone');
  await wait(()=>ready('统一风格'),'tone');
  assert.equal(id('strength').value,'73');
  assert.equal(id('adjust-brightness').value,'15');
  click('manual-undo');
  assert.equal(id('adjust-brightness').value,'0');
  click('manual-redo');
  assert.equal(id('adjust-brightness').value,'15');
  const filter=name=>Array.from(w.document.querySelectorAll('.look-filter button')).find(b=>b.textContent===name).click();
  const names=()=>Array.from(w.document.querySelectorAll('.look-name'),n=>n.textContent);
  const groups=new Set();
  for(const category of ['人像','旅行','夜景','电影']){
    filter(category);
    assert.equal(names().length,6);
    names().forEach(n=>groups.add(n));
  }
  assert.equal(groups.size,24);
  filter('全部');
  assert.equal(names().length,24);
  assert.deepEqual(new Set(names()),groups);
  w.document.querySelectorAll('.look-tile')[23].click();
  assert.equal(id('adjust-saturation').value,'-100');
  click('manual-undo');
  w.document.querySelectorAll('.look-star')[23].click();
  await wait(()=>w.document.querySelectorAll('.look-star')[23].getAttribute('aria-pressed')==='true','new look starred');
  filter('收藏');
  assert.deepEqual(names(),['雾面黑白']);
  filter('精选');
  const looks=w.document.querySelectorAll('.look-tile');
  assert.equal(looks.length,6);
  looks[5].click();
  assert.equal(id('adjust-saturation').value,'-100');
  looks[2].click();
  assert.equal(id('adjust-saturation').value,'0');
  assert.equal(id('strength').value,'73');
  assert.equal(looks[2].getAttribute('aria-pressed'),'true');
  click('manual-undo');
  assert.equal(looks[5].getAttribute('aria-pressed'),'true');
  click('manual-undo');
  assert.equal(id('adjust-brightness').value,'15');
  assert.equal(id('course-cube').textContent,'选择 CUBE 导出');
  click('top-export');
  input('format','cube','change');
  assert.equal(id('format').value,'cube');
  assert.equal(id('course-cube').hidden,true);
  input('cube-encoding','rec709-gamma24','change');
  assert.match(id('fixed-cube-status').textContent,/估计/);
  assert.doesNotMatch(id('export-note').textContent,/同画面/);
  click('export');
  await wait(()=>!id('result-links').hidden,'cube export');
  const file = await fetch(id('result-link').href);
  assert.equal(file.status,200);
  assert.match((await file.text()).slice(0,140),/Rec.709 Gamma 2.4/);
  await wait(()=>id('save-state').textContent.includes('已保存'),'saved');
  await first.settle();
  assert.deepEqual(first.problems,[]);
  const second = await page();
  t.after(()=>second.dom.window.close());
  const b=second.id;
  await second.wait(()=>b('save-state').textContent.includes('已恢复'),'restored');
  assert.equal(b('course-route').textContent,'统一风格');
  assert.equal(b('strength').value,'73');
  assert.equal(b('adjust-brightness').value,'15');
  assert.equal(b('format').value,'cube');
  assert.equal(b('cube-encoding').value,'rec709-gamma24');
  second.click('course-spatial');
  await second.wait(()=>b('course-route').textContent==='智能分区' && !b('course-compare').disabled,'back to spatial');
  assert.equal(b('format').value,'png');
  second.w.document.querySelector('[data-example="person"]').click();
  await second.wait(()=>b('course-route').textContent==='同帧还原' && !b('course-find').disabled,'matching');
  assert.equal(Number(b('frame-time').value),1);
  assert.equal(b('course-switch').hidden,true);
  assert.match(b('course-hint').textContent,/同帧还原/);
  assert.equal(b('course-match').hidden,true);
  assert.equal(second.w.document.querySelector('.video-actions .frame-label').textContent,'已匹配参考帧');
  assert.match(second.w.document.querySelector('.studio-page .frame-label').textContent,/1\.000 秒/);
  assert.equal(second.w.document.querySelector('.project-title'),null);
  assert.equal(second.w.document.title,'映色 · 参考调色');
  second.input('frame-time',0);
  second.click('frame-load');
  await second.wait(()=>b('course-route').textContent==='智能分区','manual frame');
  assert.equal(Number(b('frame-time').value),0);
  assert.match(b('course-hint').textContent,/推荐统一风格/);
  assert.equal(b('course-switch').hidden,false);
  second.click('course-find');
  await second.wait(()=>b('course-route').textContent==='同帧还原','re-find');
  second.input('format','mov','change');
  await second.wait(()=>b('course-mov-hint').textContent.includes('25 fps'),'native frame rate');
  assert.equal(b('export').disabled,false);
  second.input('format','mp4','change');
  second.input('course-quality','standard','change');
  second.click('live-video-prepare');
  const video=b('live-video-source');
  await second.wait(()=>video.hasAttribute('src'),'video stream');
  const response=await fetch(video.src, {headers:{Range:'bytes=0-31'}});
  assert.equal(response.status,206);
  assert.equal((await response.arrayBuffer()).byteLength,32);
  // The transport above is real. Only decoder events and canvas commands are simulated.
  Object.defineProperties(video, {videoWidth:{value:960},videoHeight:{value:270},readyState:{value:3},duration:{value:3}});
  video.dispatchEvent(new second.w.Event('loadeddata'));
  assert.equal(b('live-video-player').hidden,false);
  assert.ok(second.w.document.querySelector('.stage').classList.contains('playing-view'));
  second.input('course-strength',39);
  assert.equal(b('strength').value,'39');
  assert.equal(second.layers.at(-1),.39);
  b('course-hold').dispatchEvent(new second.w.Event('pointerdown'));
  assert.equal(second.layers.at(-1),0);
  b('course-hold').dispatchEvent(new second.w.Event('pointerup'));
  assert.equal(second.layers.at(-1),.39);
  video.currentTime=.48;
  second.click('course-use-time');
  await second.wait(()=>b('course-route').textContent==='智能分区', 'use playback cursor');
  assert.equal(Number(b('frame-time').value),.48);
  assert.equal(b('course-quality').value,'standard');
  await second.wait(()=>b('save-state').textContent.includes('已保存') &&
    b('status').textContent.includes('预览已更新'), 'last save and full preview');
  second.w.document.querySelector('[data-example="beach"]').click();
  await second.wait(()=>b('course-route').textContent==='智能分区' &&
    !b('course-compare').disabled && b('format').value==='png','new beach example');
  await second.wait(()=>b('save-state').textContent.includes('已保存') &&
    b('status').textContent.includes('预览已更新') && !b('after').hidden,'beach saved and rendered');
  await second.settle();
  const responseLatest=await fetch(new URL('/api/projects/latest',origin));
  assert.equal(responseLatest.status,200);
  const latest=await responseLatest.json();
  assert.equal(latest.output_settings.kind,'png');
  assert.match(JSON.stringify(latest.target),/海滩/);
  second.input('adjust-brightness',0);
  second.input('strength',0);
  await second.settle();
  assert.equal(b('course-cube').disabled,true);
  second.input('strength',69);
  second.click('top-export');
  second.click('course-cube');
  await second.wait(()=>b('course-route').textContent==='统一风格' &&
    b('format').value==='cube' && b('save-state').textContent.includes('已保存'),'prepare LUT');
  assert.equal(b('strength').value,'69');
  assert.equal(b('result-links').hidden,true);
  await second.settle();
  const doc=second.w.document;
  doc.querySelector('.source-actions .quiet').click();
  await second.wait(()=>b('course-route').textContent==='原片调色','source-only');
  assert.equal(b('course-compare').hidden,true);
  const card=doc.querySelectorAll('.look-tile')[2];
  card.click();
  const mix=doc.querySelector('.look-mix input');
  mix.value='50';
  mix.dispatchEvent(new second.w.Event('input',{bubbles:true}));
  assert.equal(b('adjust-temperature').value,'12');
  assert.equal(b('strength').value,'69');
  doc.querySelectorAll('.look-star')[2].click();
  await second.wait(()=>doc.querySelectorAll('.look-star')[2].getAttribute('aria-pressed')==='true','star');
  second.w.prompt=()=>'半暖';
  second.click('save-look');
  await second.wait(()=>doc.querySelector('.look-name').textContent==='半暖','save basic preset');
  await second.settle();
  const saved=await (await fetch(new URL('/api/projects/latest',origin))).json();
  assert.equal(saved.reference,null);
  assert.deepEqual(saved.output_settings.look,{key:'2',mix:50});
  assert.deepEqual(second.problems,[]);
});
