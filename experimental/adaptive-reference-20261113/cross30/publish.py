"""Build offline comparison boards and separate anonymous questionnaires."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import csv
import json
import secrets
import shutil
import sys
import markdown
from measure import HERE, files, read, ensure, digest, EXPECTED

LABELS=dict(original='目标原片',reference='参考图',palette='八预设',author='作者原模型',
            tuned='映色 13 号',app8='第一阶段 App8',answer='核验图',jianying='剪映成片')
STYLE="""<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font:17px/1.8 'Microsoft YaHei',sans-serif;background:#121617;color:#e4eaeb;
max-width:1080px;margin:3vh auto;padding:0 4vw 6em}a{color:#9cdad0}h1{font-size:1.8em}
h2{margin-top:2em;font-size:1.3em}td,th{padding:6px 12px;border-bottom:1px solid #425350}
table{border-collapse:collapse;display:block;overflow:auto;white-space:nowrap}pre{overflow:auto}
blockquote{margin:0;border-left:3px solid #a6d7ca;padding:10px 20px;background:#1d2828}
p{overflow-wrap:anywhere}</style>"""


def page(file,title,body):
    file.write_text('<!doctype html><html lang="zh-CN">'+STYLE+'<title>'+title+'</title>'+
                    body+'</html>',encoding='utf8')


def fill(template,out,data):
    text=(HERE/template).read_text(encoding='utf8')
    ensure(text.count('/*DATA*/null')==1,'template')
    out.write_text(text.replace('/*DATA*/null',json.dumps(data,ensure_ascii=False)),encoding='utf8')


def board(d,i,r,p,result,guide):
    source='柯达' if i<=15 else 'FiveK'
    path=d/'对照图集'/f"{r['name']}_{source}_{r['kind']}_B01_{i:04}_跨场景对照_V1.png"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        art=Image.new('RGB',(3172,1376),'#111617')
        pen=ImageDraw.Draw(art)
        def write(x,y,t,size,c='#f0f2ef'):
            pen.text((x,y),t,font=ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',size),fill=c)
        write(32,24,f"映色   /   {r['id']}    {r['name']}   ·   {r['kind']}",48)
        write(2020,36,'跨场景照片测试     /     30 张目标     35 个条件     2026.12',32,'#a7cec7')
        for j,(arm,label) in enumerate(LABELS.items()):
            x,y=32+j%4*780,110+j//4*588
            pen.rectangle((x,y,x+767,y+575),fill='#202829')
            write(x+14,y+9,str(j+1)+'   '+label,31,'#a7e1d5' if arm=='tuned' else '#e3e8e7')
            if arm in result:
                s=result[arm]
                write(x+472,y+13,f"{s['mae']:.2f}   /   {s['de00']:.2f}",28,'#d1dbda')
            if arm in p:
                with Image.open(p[arm]) as im:
                    ensure(im.size==(768,512),arm)
                    art.paste(im,(x,y+64))
            else:
                write(x+205,y+285,'未取得调色成片' if arm=='jianying' else '电影无指定答案',39,'#95a4a7')
        write(32,1300,guide,31,'#c2d5d2')
        if 'answer' in p:
            write(2070,1300,'RGB 平均绝对误差  /  ΔE00     越低越接近核验图',30,'#bec7c9')
        art.save(path,compress_level=2)
    return path.relative_to(d).as_posix()


def blind(d,cases):
    folder=d/'匿名评审'
    folder.mkdir(exist_ok=True)
    dest=folder/'images'
    dest.mkdir(exist_ok=True)
    shutil.copytree(d/'licenses',folder/'licenses',dirs_exist_ok=True)
    f=d/'评审密钥.json'
    keys=read(f) if f.exists() else {}
    scenes=[]
    for c in cases:
        k=c['id']
        rivals=['palette','author']+(['jianying'] if c['files']['jianying'] else [])
        arms=['tuned',*rivals]
        if k not in keys:
            keys[k]={'images/'+secrets.token_hex(12)+'.png':m for m in arms}
        paths={m:t for t,m in keys[k].items()}
        ensure(set(paths)==set(arms),k)
        for m in ['original','reference']:
            paths[m]='images/'+k+'-'+m+'.png'
        for m,t in paths.items():
            if not (folder/t).exists():
                with Image.open(d/c['files'][m]) as im:
                    Image.frombytes('RGB',im.size,im.convert('RGB').tobytes()).save(folder/t,compress_level=2)
        # Pair positions in the page source should not disclose which result is ours.
        rng=secrets.SystemRandom()
        pairs=[rng.sample([paths['tuned'],paths[m]],2) for m in rivals]
        rng.shuffle(pairs)
        scenes.append(dict(id=k,kind=c['kind'],name=c['name'],original=paths['original'],
                           ref=paths['reference'],pairs=pairs))
    if not f.exists():
        f.write_text(json.dumps(keys,indent=2),encoding='utf8')
    links=[]
    for i in range(6):
        subset=scenes[i::5] if i<5 else scenes
        name=f'小组{i+1}' if i<5 else '全部'
        n=sum(len(c['pairs']) for c in subset)
        ensure(n==(17 if i<5 else 85),name)
        fill('review.html',folder/(name+'.html'),subset)
        links.append(f'<p><a href="{name}.html">{name}　·　{n} 次比较</a></p>')
    page(folder/'开始评审.html','匿名比较','''<h1>同一张原片，你更愿意交付哪一种调色？</h1>
<p>选一个小组即可，每组含七种条件。也可以一次完成全部，请勿重复填。上下两排分别为输入和候选结果。
比较时只看画面。允许跳过、平局或无法判断。答卷不记录姓名，离开页面前请下载保存。</p>'''+
         ''.join(links)+'<a href="来源.html">素材与许可</a>')
    page(folder/'来源.html','研究素材','''<h1>研究素材及改动</h1>
<p>本机课程研究用。照片经裁切、缩放、显色和调色，部分参考仅改变墙色。请保留原署名与许可。</p>
<p><a href="https://r0k.us/graphics/kodak/">Kodak PhotoCD / Rich Franzen</a></p>
<p><a href="https://data.csail.mit.edu/graphics/fivek/">MIT-Adobe FiveK</a> · Bychkovsky, Paris, Chan &amp; Durand, CVPR 2011.
© 2011 Adobe Systems Incorporated &amp; Massachusetts Institute of Technology.
<a href="licenses/LicenseAdobeMIT.txt">研究许可</a> · <a href="licenses/LicenseAdobe.txt">Adobe 许可</a></p>
<p><a href="https://mango.blender.org/">Tears of Steel</a> © Blender Foundation / mango open movie project.
<a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>，截取 25、135、195、305、475 秒。</p>
<p><a href="https://github.com/cedeber/hald-clut">RawTherapee Film Simulation Collection</a> ·
<a href="licenses/README.txt">作者及说明</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>。</p>''')

def main(d):
    rows=read(d/'inputs.json')
    e=read(d/'measured.json')
    ensure(e['audit']['inputs']==digest(d/'inputs.json')==EXPECTED and
           e['audit']['frozen']==digest(d/'m1/frozen.json'),'unverified inputs')
    cases=[]
    missing=[]
    for i,(r,result) in enumerate(zip(rows,e['rows'],strict=True),1):
        k=r['id']
        ensure(result['id']==k,k)
        p=files(d,r)
        guide='输入只有目标原片与参考图。先对照核验图看颜色，再看主体与背景是否协调。'
        note='剪映取自正式导出的片段中帧，存在编码差异。'
        pair=None
        if i>15:
            note='没有这组的剪映调色成片，未计入剪映对比。'
            missing.append([k,r['name'],f'A/{k}.png',f"C/{r['ref']}.png",r['kind'],(i-1)*5+2.5,
                            '有设置截图，待核实导出' if i<=28 else '待设置并导出'])
            guide='同一部电影的五个不同镜头各配两张目标。看色调、明暗、肤色和环境，不计算错位图像的像素差。'
        if i>=26:
            f=e['faces'][(i-26)%5]
            pair=f['pair'] if i<=30 else f['id']
            guide=f"参考人物和加暖规则相同，只换墙色。映色两次脸颊相差 {f['tuned']['delta']:.2f}，稳定上限为 5。"
        before='B/'+r['ref']+'.png'
        cases.append(dict(id=k,name=r['name'],kind=r['kind'],pair=pair,
                          before=before if (d/before).exists() else None,
                          files={m:p[m].relative_to(d).as_posix() if m in p else None for m in LABELS},
                          guide=guide,note=note,score=result if 'answer' in p else None,
                          sheet=board(d,i,r,p,result,guide)))
    with (d/'待补清单.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['编号','目标','原片','参考图','参考说明','中点秒数','剪映100档'],*missing])
    fill('gallery.html',d/'打开对照.html',dict(cases=cases,labels=LABELS))
    blind(d,cases)
    report=HERE.parents[2]/'docs/research/2026-12-13-cross30.md'
    if report.exists():
        html=markdown.markdown(report.read_text(encoding='utf8'),extensions=['tables','fenced_code'])
        html=html.replace('href="2026-', 'href="../../docs/research/2026-')
        html=html.replace('../../outputs/2026-12-12-映色跨场景30组/','')
        page(d/'结论.html','跨场景实测','<a href="打开对照.html">查看全部对照</a>　<a href="metrics.csv">逐图数据</a>　<a href="匿名评审/开始评审.html">匿名评审</a>'+html)


if __name__=='__main__':
    main(Path(sys.argv[1]))
