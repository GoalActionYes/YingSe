// Offline DOM checks only. No browser, remote fetch or stored responses.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {pathToFileURL,fileURLToPath}=require('node:url');
const {JSDOM}=require('jsdom');
const root=process.argv[2];
function checkLinks(w){
  for(const a of w.document.querySelectorAll("a[href],img[src]")){
    const url=a.href||a.src;
    if(url.startsWith('file:'))assert.ok(fs.statSync(fileURLToPath(url)).isFile(),url);
  }
}
function open(p){
  const f=path.resolve(root,p);
  const w=new JSDOM(fs.readFileSync(f,'utf8'),{url:pathToFileURL(f).href,runScripts:'dangerously',
    beforeParse(w){
      w.scrollTo=()=>{};
      w.HTMLDialogElement.prototype.showModal=function(){this.open=true};
      w.HTMLDialogElement.prototype.close=function(){this.open=false};
    }}).window;
  checkLinks(w);
  return w;
}
for(const f of ['结论.html','匿名评审/开始评审.html','匿名评审/来源.html'])open(f).close();
const w=open('打开对照.html');
assert.equal(w.eval('cases.length'),35);
for(let i=0;i<35;i++){
  w.show(i);
  const tiles=w.document.querySelectorAll('.tile');
  assert.equal(tiles.length,8);
  assert.equal(tiles[6].disabled,i>=15&&i<25);
  assert.equal(tiles[7].disabled,i>=15);
  for(const t of tiles)if(!t.disabled){
    t.click();
    assert.equal(w.document.getElementById('big').src,t.querySelector('img').src);
  }
  checkLinks(w);
  if(i>=25){
    w.openAt(4);
    w.document.querySelector('#toolbar button:last-child').click();
    assert.equal(w.eval('idx'),i<30?i+5:i-5);
    assert.equal(w.eval('pos'),4);
  }
}
w.close();
for(const p of ['全部','小组1','小组2','小组3','小组4','小组5']){
  const t=open('匿名评审/'+p+'.html'),list=t.eval('list');
  assert.equal(list.length,p==='全部'?85:17);
  for(let i=0;i<list.length;i++){
    t.show(i);checkLinks(t);
    assert.equal(t.document.querySelectorAll('fieldset').length,10);
    assert.equal(t.document.querySelector('#a').getAttribute('src'),list[i].a);
    assert.equal(t.document.querySelector('#b').getAttribute('src'),list[i].b);
  }
  t.show(0);
  t.document.querySelector('input').click();
  t.show(1);t.show(0);
  assert.equal(t.document.querySelector('input').checked,true);
  t.close();
}
console.log('35 boards, 10 wall switches, 6 forms and links OK');
