"""Make the tracked analysis readable beside the offline photo gallery."""
from pathlib import Path
import sys
import markdown
from score_photo_panel import HERE, read, ensure

DOC = HERE.parents[1]/'docs/research/2026-12-12-five-way-photo-panel.md'
CSS = """
body{background:#f3f3ee;color:#1c2c2e;margin:auto;width:min(94%,1020px);font:17px/1.8 'Microsoft YaHei',sans-serif}
h1{font-size:clamp(25px,4vw,46px);margin:1.2em 0 0}h2{margin:2em 0 .45em;border-top:1px solid #a4b4b2;padding-top:.5em}
a{color:#00665f;text-underline-offset:4px}li{margin-bottom:1em}strong{color:#80421c}
table{font-size:15px;display:block;overflow:auto;white-space:nowrap;font-variant-numeric:tabular-nums}
td,th{padding:9px 14px}td{background:white}th{background:#123536;color:white}
nav{position:sticky;top:0;background:#f3f3ee;padding:15px 0;border-bottom:1px solid #99a8a5}
nav a{margin-right:20px}img{width:100%;display:block;margin-top:18px;border-radius:4px}
footer{padding-bottom:60px}pre{overflow:auto;background:white;padding:16px}
"""


def main(root):
    expected = read(DOC.with_name('2026-12-12-five-way-photo-evidence.json'))
    actual = read(root/'evidence.json')
    # Run manifest digests also include platform line endings in scripts and protocols.
    for k in ('public_sha','historical_sha'):
        actual.pop(k)
        expected.pop(k)
    ensure(actual==expected,'This narrative describes the archived run only')
    ensure(read(root/'stone.json')==read(DOC.with_name('2026-12-12-five-way-stone.json')),'W06 mismatch')
    s = DOC.read_text(encoding='utf-8').replace('../../outputs/2026-12-12-映色五组实测/','')
    for f in (DOC.parent).glob('2026-*.md'):
        if ']('+f.name+')' in s:
            s = s.replace(']('+f.name+')','](../../docs/research/'+f.name+')')
    s = s.replace('2026-12-12-five-way-photo-evidence.json','evidence.json')
    s = s.replace('2026-12-12-five-way-stone.json','stone.json')
    section = '<h2>先看这两张</h2>'
    for k,label in [('0006','W06　看穹顶和天空'),('0007','W07　看雪地亮度和暖调')]:
        board = next((root/'高清六图').glob('*_B01_'+k+'_*.png'))
        section += f'<p><a href="打开对照.html#W{k[-2:]}">{label}　↗ 放大比较</a></p><a href="高清六图/{board.name}"><img src="高清六图/{board.name}" alt="{label}"></a>'
    body = markdown.markdown(s,extensions=['tables','fenced_code'])
    body = body.replace('<h2>最值得',section+'<h2>最值得')
    nav = '<nav><a href="打开对照.html">← 对照页</a><a href="scores.csv">全部读数</a><a href="匿名评审/开始评审.html">匿名评审</a><a href="看图/来源.html">原作许可</a></nav>'
    (root/'结论.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>映色 · 实测结论</title><style>'+CSS+'</style>'+nav+body+'<footer></footer></html>',encoding='utf-8')


if __name__=='__main__':
    main(Path(sys.argv[1]))
