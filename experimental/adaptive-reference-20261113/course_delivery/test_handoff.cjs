// Offline page behavior only. All test answers stay in memory and are discarded.
const {JSDOM} = require('jsdom');
const fs = require('node:fs');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const vm = require('node:vm');
const {test} = require('node:test');
const assert = require('node:assert/strict');
const root = process.env.YINGSE_PACK_TEST && path.resolve(process.env.YINGSE_PACK_TEST);
const check = (name, fn) => test(name, {skip:!root}, fn);
function open(t, name, hash='',backup=false){
  const p=path.join(root,name);
  const url=pathToFileURL(p).href+hash;
  let html=fs.readFileSync(p,'utf8');
  if(backup){
    const begin=html.indexOf('id="assets">')+'id="assets">'.length;
    const end=html.indexOf('</script>',begin);
    const rows=JSON.parse(html.slice(begin,end));
    const matched=new Set();
    for(const x of rows){
      const data=Buffer.from(x.bytes,'base64');
      const home=x.mime==='video/mp4'?'03-成片与色表':'04-全部对照';
      const base=path.join(root,home);
      const candidates=fs.readdirSync(base);
      if(x.mime==='image/png')candidates.push(...fs.readdirSync(path.join(base,'高清拼版')).map(f=>path.join('高清拼版',f)));
      const found=candidates.find(file=>{
        const fp=path.join(base,file);
        return fs.statSync(fp).size===data.length && fs.readFileSync(fp).equals(data);
      });
      assert.ok(found);matched.add(found);x.bytes='b2s=';
    }
    assert.equal(matched.size,8);
    html=html.slice(0,begin)+JSON.stringify(rows)+html.slice(end);
  }
  const dom=new JSDOM(html,{url,runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window, errors=[];
  const id=k=>w.document.getElementById(k);
  w.addEventListener('error',e=>errors.push(e.message));
  w.scrollTo=()=>{};
  w.HTMLMediaElement.prototype.play=async()=>{};
  w.HTMLMediaElement.prototype.pause=()=>{};
  w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
  w.HTMLDialogElement.prototype.close=function(){this.open=false;};
  w.Blob=Blob;
  const context=dom.getInternalVMContext();
  function js(raw){return vm.runInContext(raw,context);}
  for(const script of w.document.scripts){
    if(script.type==='application/json')continue;
    const x=script.src?fileURLToPath(script.src):'';
    if(x)assert.ok(x.startsWith(root+path.sep));
    js(x?fs.readFileSync(x,'utf8'):script.textContent);
  }
  t.after(()=>{w.close();assert.deepEqual(errors,[]);});
  const set=(k,v)=>{id(k).value=v;id(k).dispatchEvent(new w.Event('change',{bubbles:true}));};
  return {w,id,js,set};
}
check('all 67 conditions, 15 authentic comparison slots, failure filters, detail and keyboard',t=>{
  const {w,id,set}=open(t,'04-全部对照/逐图对照.html','#T13');
  assert.equal(id('cases').value,'T13');assert.equal(id('cases').length,67);
  for(const row of w.PANELS){
    set('cases',row.id);
    assert.equal(id('cases').value,row.id);
    assert.equal(id('grid').children.length,8);
    assert.ok(fs.existsSync(fileURLToPath(id('board').href)));
    for(const image of id('grid').querySelectorAll('img'))assert.ok(fs.existsSync(fileURLToPath(image.src)));
    assert.equal(id('grid').querySelectorAll('img').length,5+Number(!!row.files.answer)+Number(!!row.files.jianying)+1);
  }
  set('filter','剪映实测');assert.equal(id('cases').length,15);
  set('filter','jyfail');assert.equal(id('cases').length,3);
  set('filter','独立原片');assert.equal(id('cases').length,24);
  set('filter','电影参考');assert.equal(id('cases').length,10);
  set('filter','all');set('cases','T13');id('pair').click();
  assert.equal(id('grid').children.length,4);
  const left=id('left').value;id('swap').click();assert.equal(id('right').value,left);
  id('grid').querySelector('button').click();assert.ok(id('zoom').open);id('close').click();
  id('toggle').click();assert.equal(id('summary').hidden,true);
  w.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowRight'}));assert.equal(id('cases').value,'T14');
});
check('questionnaires are masked and support missing answers, duplicate rejection and preference decoding',async t=>{
  const b=open(t,'06-联合试用/匿名看图/开始看图.html');
  const v=open(t,'06-联合试用/整理答卷.html');
  assert.equal(b.id('start').disabled,true);
  const forms=b.w.PACK.groups;
  assert.doesNotMatch(JSON.stringify(forms),/candidate|jianying|tuned|palette|author|剪映|参考曲线/);
  const seen=b.w.document.querySelector('[name=seen]');
  seen.click();b.id('consent').click();assert.equal(b.id('start').disabled,false);
  let count=0;
  for(const [key,group] of Object.entries(forms)){
    b.set('pack',key);b.id('start').click();
    for(const item of group.items){
      for(const img of [item.original,item.ref,...item.slots]){
        assert.match(img,/^[a-f0-9]{24}$/);
        assert.ok(fs.existsSync(path.join(root,'06-联合试用/匿名看图/images',img+'.png')));
      }
    }
    count+=group.items.length;
    const mock=JSON.parse(b.js('JSON.stringify(ballot)'));
    assert.equal(v.w.validate(mock).rows.length,group.items.length);
    assert.ok(mock.rows.every(r=>r.picks.every(x=>x===null)));
  }
  assert.equal(count,140);
  b.set('pack','S');b.id('start').click();
  for(let j=0;j<8;j++)b.w.document.querySelector('[name=q'+j+']').click();
  b.id('advance').click();b.id('prev').click();
  assert.equal(b.w.document.querySelectorAll('#ask input:checked').length,8);
  let memory;
  b.w.FORM.save=blob=>{memory=blob;};b.id('export').click();
  const text=await memory.text();
  const mock=JSON.parse(text);
  const decoded=v.w.validate(mock);
  assert.equal(decoded.rows[0].answers[7],decoded.rows[0].left);
  assert.equal(decoded.rows[1].answers[0],'未答');
  const broken=JSON.parse(text);broken.rows[0].left=broken.rows[0].right;
  assert.throws(()=>v.w.validate(broken));
  await v.w.collect([memory]);assert.match(v.id('outcome').textContent,/1 份/);
  await v.w.collect([memory,memory]);assert.match(v.id('outcome').textContent,/0 份/);
  assert.equal(v.id('save').disabled,true);
  await v.w.collect([]);b.id('clear').click();assert.equal(b.w.document.querySelectorAll('#ask input:checked').length,0);
});
check('voluntary workflow log, no pre-filled approval, evidence and timing kept separate',async t=>{
  const b=open(t,'06-联合试用/剪辑试用.html');
  assert.equal(b.id('save').disabled,true);
  for(const id of ['mov','apply','reopen','cube','film'])assert.equal(b.id(id).value,'未做');
  assert.equal(b.id('verdict').value,'');
  b.id('start').click();b.id('stop').click();b.id('consent').click();
  let memory;b.w.FORM.save=blob=>{memory=blob;};b.id('save').click();
  const data=JSON.parse(await memory.text());
  assert.ok(data.elapsed_seconds>=0);assert.equal(data.fields.verdict,null);
  assert.notEqual(data.version,b.w.FORM.version);
});

function links(w,allowDraft=false){
  let n=0;
  for (const tag of w.document.querySelectorAll('[href],[src],[data-file],[poster]')){
    for(const k of ['href','src','data-file','poster']){
      if(!tag.hasAttribute(k))continue;
      const link=tag.getAttribute(k);
      if(!link || /^(?:https:|data:|blob:)/i.test(link))continue;
      const u=new URL(link,w.location.href);
      assert.equal(u.protocol,'file:');
      const f=fileURLToPath(u);
      assert.ok(f.startsWith(root+path.sep),link);
      if(allowDraft && link.includes('文件核对表.json'))continue;
      assert.ok(fs.existsSync(f),'Missing '+link+' on '+decodeURI(w.location.href));
      if(link.startsWith('#')){
        const target=link.slice(1);
        assert.ok(w.document.getElementById(target)||w.PANELS?.some(x=>x.id===target),link);
      }
      n++;
    }
  }
  return n;
}
check('home page, six draggable comparisons, accessible alternatives and four actual movie links',t=>{
  const {id,w,set}=open(t,'00-从这里开始.html');
  assert.equal(id('cases').children.length,6);
  for(const b of id('cases').children){
    b.click();assert.equal(b.getAttribute('aria-pressed'),'true');
    const row=w.PANELS.find(x=>x.id===b.dataset.id);
    assert.equal(id('open').hash,'#'+row.id);
    for(const item of Array.from(id('a').options)){
      set('a',item.value);
      assert.ok(fs.existsSync(fileURLToPath(id('one').src)));
      const factor=row.scores[item.value]?.mae;
      assert.ok(Number.isFinite(factor)||item.value==='answer');
      assert.equal(id('numeric').querySelector('strong').textContent,(factor??0).toFixed(2));
      id('swap').click();assert.equal(id('b').value,item.value);
    }
    id('ratio').value=71;id('ratio').dispatchEvent(new w.Event('input'));
    assert.equal(id('wipe').style.getPropertyValue('--pos'),'71%');
    assert.ok(links(w)>20);
  }
  const media=new Set();
  for(const chapter of id('chapters').children){
    chapter.click();media.add(id('movie').src);
    assert.equal(id('movie').src,id('viewfile').href);
    assert.equal(chapter.getAttribute('aria-pressed'),'true');
    assert.ok(fs.statSync(fileURLToPath(id('movie').src)).size>1000);
  }
  assert.equal(media.size,4);
});
check('report joins all figures to local originals and includes repeated trials',t=>{
  const {id,w}=open(t,'05-实验与核验/验收结论.html');
  for(const [key,n] of Object.entries({overall:7,fifteen:15,holdout:1,films:10,runtime:3,repeat:3,timing:3,preview:3})){
    const tab=id(key).querySelector('table');assert.equal(tab.tBodies[0].rows.length,n,key);
    assert.doesNotMatch(tab.textContent,/NaN|undefined/);
  }
  assert.ok(links(w)>40);
});
check('offline navigation, exports, sources and handoff cards resolve inside package',t=>{
  const inventory=['01-使用与答辩/使用说明','01-使用与答辩/答辩讲解','01-使用与答辩/资料来源',
    '03-成片与色表/成片与色表','04-全部对照/逐图对照','06-联合试用/先读我','06-联合试用/剪辑试用',
    '06-联合试用/整理答卷','06-联合试用/匿名看图/开始看图','07-回退与环境/环境与回退','08-剪辑时间线/剪辑回读'];
  for(const p of inventory){
    const {w}=open(t,p+'.html');
    assert.ok(links(w,process.env.YINGSE_BEFORE_MANIFEST==='1')>0,p);
  }
});
check('one-file presentation contains exactly four measured boards, four actual clips, and keyboard switching',t=>{
  const {w,id}=open(t,'07-回退与环境/现场备用演示.html','',true);
  const buttons=w.document.querySelectorAll('#menu [data-i]');
  assert.equal(buttons.length,8);
  let seen=0;
  for(const b of buttons){
    b.click();
    assert.equal(id('plate').hidden,!id('movie').hidden);
    assert.equal(b.getAttribute('aria-pressed'),'true');
    if(id('movie').hidden){
      seen++;id('plate').click();
      assert.equal(id('stage').classList.contains('zoom'),true);
      id('reset').click();assert.equal(id('stage').classList.contains('zoom'),false);
    }
    assert.ok(id('note').textContent.length>10);
  }
  assert.equal(seen,4);
  w.document.body.dispatchEvent(new w.KeyboardEvent('keydown',{bubbles:true,key:'ArrowRight'}));
  assert.equal(buttons[0].getAttribute('aria-pressed'),'true');
});
