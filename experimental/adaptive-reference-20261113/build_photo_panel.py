"""Build the offline comparison and a separate nine-scene blind review folder."""
import html
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont, ImageOps
from score_photo_panel import HERE, PLAYER, WEB_BOX, load, read, sha, ensure

LABELS = dict(reference='参考图',original='原片',palette='八预设混合',author='Hist2Style 原权重',
              tuned='映色 13 号',preview='剪映 · 实机预览',answer='数据集目标效果')
GUIDE = [
    '看白船和天空。目标暖调为 +45.22，原模型传入 +28.41，13 号仅 +18.44。这里用全图红减蓝的平均变化看冷暖。',
    '剪映预览里湖面和林地更暗，山顶更暖。13 号保留了蓝色和山体层次，夕阳氛围也更弱。没有标准成片。',
    '看下巴和衬衣。原模型更接近冷调参考。13 号面色仍偏粉，衣服里的暖色也更多。',
    '看红色牌楼与白色灯牌。13 号保留红色，冷调传入不足。八预设把整条街的颜色压淡了。',
    '剪映预览的前景剪影很深。原模型最接近整图目标，13 号比第一阶段进步，但岸边仍偏暗。',
    '重点看白色石材。剪映预览明显偏青，13 号保留较暖的石材。若要求保白，可优先看 13 号。参考没有指定石材该是什么颜色。',
    '最明显的退步。白雪暖了，13 号也把亮度推高了约 7 级。八预设在这张简单统一暖调上很准。',
    '看左边黑衣和水果。原模型抬起暗部并染红，剪映预览红黑对比强，13 号较收敛。要霓虹的冲击力还是保黑，需要真人判断。',
    '原图是黑白照片。剪映预览蓝色更强，13 号较淡，原模型使黑锅变灰。这里看白衣和金属，不判断肤色。',
]
LOCAL = [
    ('film','Sparks 双人远景','同帧电影调色','远处天空和工服值得放大看。原模型的 RGB 误差更低，13 号的感知色差更低。两个指标给出的排序不同。'),
    ('green-base','浅墙人像','绿背景原参考','原模型把墙压暗约 60 级，13 号约 11 级。剪映预览里白衣和墙面更绿。所有目标图只展示上部，排除界面遮挡。'),
    ('green-warm','浅墙人像','绿背景再加暖','与上一组切换看脸颊。希望红减蓝增加 9，13 号两颊只增加 6.34、6.48，墙面增加 10.02。'),
    ('cyan1-base','青光人像一','仅换光','看脸和幕布。13 号比原模型少发灰，但剪映预览较能保留原本的肤色。'),
    ('cyan1-warm','青光人像一','再加暖','对照上一组看暖色。剪映预览的脸和白幕更暖。两边的 80 档不代表调色幅度一致。'),
    ('cyan2-base','青光人像二','仅换光','看额头、脸颊与黑衣。13 号使皮肤发粉发冷，剪映预览的黑衣更深。'),
    ('cyan2-warm','青光人像二','再加暖','与上一组比较。13 号的浅幕布明显回暖，剪映预览里的幕布仍偏冷。'),
]
LIC = {'CC BY-SA 4.0':'by-sa/4.0','CC BY 2.0':'by/2.0','CC0 1.0':'zero/1.0'}
PUBLIC = ['reference','original','palette','author','tuned','preview']


def write(f, text):
    f.write_text(text,encoding='utf-8')


def display(x, key, arm):
    if key.startswith('W'):
        return x.crop(PLAYER if arm=='preview' else WEB_BOX)
    if key.startswith('green') and arm!='reference':
        w,h = x.size
        return x.crop((round(.01*w),round(.01*h),round(.99*w),round(.75*h)))
    return x


def sheet(path, case, frames, credit):
    pad, w, h = 48, 1152, 768
    im = Image.new('RGB',(3*w+4*pad,1990),'#141719')
    d = ImageDraw.Draw(im)
    def label(x,y,txt,size,color='#f1f1ed',bold=False):
        font = ImageFont.truetype('C:/Windows/Fonts/msyh'+('bd' if bold else '')+'.ttc',size)
        ensure(d.textlength(txt,font=font)<im.width-x-15,txt)
        d.text((x,y),txt,fill=color,font=font)
    label(pad,25,case['id']+'   /   '+case['name']+'    ·    '+case['kind'],58,bold=True)
    label(2900,42,'映色   /   影像对照',38,'#9bd7ce')
    for i,(arm,frame) in enumerate(frames.items()):
        x,y = pad+(w+pad)*(i%3),137+(h+96)*(i//3)
        label(x,y,str(i+1).zfill(2)+'    '+LABELS[arm],38,'#dee1de',True)
        thumb = ImageOps.contain(frame,(w,h),Image.Resampling.LANCZOS)
        im.paste(thumb,(x+(w-thumb.width)//2,y+66+(h-thumb.height)//2))
    label(pad,1875,case['note'],33,'#f3e2bd')
    label(pad,1930,credit,28,'#b6c2c2')
    im.save(path,compress_level=3)


def credits(sources):
    text = ['<!doctype html><meta charset="utf-8"><title>来源和许可</title><style>body{font:18px/1.7 system-ui;max-width:960px;margin:6vh auto;padding:16px}a{color:#21615f}</style>',
            '<h1>原作与修改说明</h1><p>仅供本机研究。公开照片源自 Wikimedia Commons，按各自许可使用。转换到 sRGB，裁切、缩放、制作冷暖参考及调色对照。署名相同方式共享的作品，其改编沿用相同许可。下列链接提供原作及条款。各画面不代表作者认可本项目。</p>']
    for r in sources:
        lic = r['license']
        if lic in LIC:
            prefix = 'publicdomain/' if lic.startswith('CC0') else 'licenses/'
            lic = '<a href="https://creativecommons.org/'+prefix+LIC[lic]+'/">'+lic+'</a>'
        ref = next(s['id'] for s in sources if s['k']==r['ref'])
        text.append('<p>'+r['id']+'　<a href="https://commons.wikimedia.org/wiki/File:'+quote(r['file'])+'">'+
                    html.escape(r['name'])+'</a>　'+html.escape(r['author'])+'　'+lic+'　参考来源 '+ref+'</p>')
    return ''.join(text)


def page(out, template, payload):
    data = json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    write(out,(HERE/template).read_text(encoding='utf-8').replace('/*DATA*/null',data))


def main(root):
    sources = read(HERE/'photo-panel-sources.json')
    evidence = read(root/'evidence.json')
    out, blind = root/'看图',root/'匿名评审'
    for folder in (out,blind,root/'高清六图'):
        folder.mkdir(exist_ok=True)
    info = credits(sources)
    write(blind/'来源.html',info)
    write(out/'来源.html',info+'<p>电影 <a href="https://opencontent.netflix.com/home">Sparks · Netflix</a>，<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>，9184 帧显示转换、缩放及调色。其余本地人像、TST100K 及剪映界面仅限本机研究，不对外分发。</p>')
    cases = []
    metrics = {r['id']:r for g in evidence['groups'].values() for r in g['rows']}
    tasks, keymap = [],{}
    for n,r in enumerate(sources):
        style = {'amber':'同画面暖调','cool':'同画面冷调','source':'跨场景'}[r['style']]
        cases.append((r['id'],r['name'],style,GUIDE[n]))
    cases.extend(LOCAL)
    descriptions, cases = cases, []
    if (root/'评审解码.json').exists():
        raise FileExistsError('Preserve the existing review key. Build in a fresh output folder.')
    for n,(key,name,kind,guide) in enumerate(descriptions):
        web = n<9
        folder = root/('public-a' if web else 'run-a')/key
        strength = 100 if n<10 else 80
        note = f'强度 {strength}  ·  剪映为原生预览，仅看颜色趋势，放大不代表成片细节。'
        if key.startswith('green'):
            note += '  目标及结果统一截取上部。'
        if web:
            src = sources[n]
            ref = next(s for s in sources if s['k']==src['ref'])
            credit = 'Wikimedia Commons   /   '+src['author']+' · '+src['license']
            if ref!=src:
                credit += '     参考 '+ref['author']+' · '+ref['license']
            credit += '    /    sRGB、裁切、调色    ·    原作链接及许可见来源页'
            origin = '维基共享资源'
        elif key=='film':
            credit = 'Sparks · Netflix    /    CC BY 4.0    /    第 9184 帧   ·   显示转换及调色    /    纯模型，未启用同画面补偿'
            origin = 'Netflix'
        else:
            credit = '本地研究素材    /    只供内部复核，禁止转发    /    参考成对变化，同一个人只计一个目标'
            origin = '本机实拍' if key.startswith('green') else '历史样片'
        title = f'{name}_{origin}_{kind}_B01_{n+1:04d}_五组对照_V1.png'
        item = dict(id=key,name=name,kind=kind,guide=guide,note=note,files={},score=metrics.get(key),
                    sheet='高清六图/'+title)
        frames = {}
        for arm in PUBLIC:
            native = web and arm=='preview'
            f = root/'native'/(key+'-100.jpg') if native else folder/(arm+'.png')
            frame = display(load(f),key,arm)
            frames[arm] = frame
            if web or key.startswith('green'):
                name_out = key+'-'+arm+'.png'
                frame.save(out/name_out,compress_level=2)
                item['files'][arm] = '看图/'+name_out
            else:
                item['files'][arm] = f.relative_to(root).as_posix()
        sheet(root/'高清六图'/title,item,frames,credit)
        if web:
            item['proof'] = ['native/'+key+x+'.jpg' for x in ('-ref','-100')]
            slug = {}
            for arm,frame in frames.items():
                tok = secrets.token_hex(8)+'.png'
                slug[arm] = tok
                frame.resize((621,414),Image.Resampling.LANCZOS).save(blind/tok)
            keymap[key] = {v:k for k,v in slug.items()}
            tasks.append(dict(id=key,name=name,kind=kind,ref=slug['reference'],original=slug['original'],
                              pairs=[secrets.SystemRandom().sample([slug['tuned'],slug[m]],2) for m in ['palette','author','preview']]))
        cases.append(item)
        print(key,flush=True)
    for r in evidence['groups']['development']['rows']:
        k = r['id']
        files = {a:'run-a/'+k+'/'+a+'.png' for a in PUBLIC[:-1]+['answer']}
        cases.append(dict(id=k,name='开发复核 '+k,kind='历史样本',files=files,score=r,
                          guide='看第六格的已知目标效果。与第一格不同，目标效果只供离线评分。',
                          note='256 × 256  ·  既有开发数据，无剪映成片。禁止外发。'))
    page(root/'打开对照.html','photo_gallery.html',dict(cases=cases,labels=LABELS))
    page(blind/'开始评审.html','photo_review.html',tasks)
    write(root/'评审解码.json',json.dumps(keymap,indent=2))
    write(root/'boards.sha256',''.join(sha(f)+'  '+f.name+'\n' for f in sorted((root/'高清六图').glob('*.png'))))


if __name__=='__main__':
    main(Path(sys.argv[1]))
