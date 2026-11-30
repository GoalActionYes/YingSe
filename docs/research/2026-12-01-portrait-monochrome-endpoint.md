# 黑白参考的满强度留色及修正试验

13 号在两组纯黑白参考下，满强度仍保留肤色。独立实验把满强度成片的各像素投影到相同的加权亮度，再走已有的强度混合与手动调整。两组满强度成片均为逐像素灰度，80% 成片仍按强度保留目标颜色。这个修正支持明确的黑白风格，彩色参考的暖调、冷调和提亮差距继续按原开发用例验证。[事前协议](../../experimental/adaptive-reference-20261113/portrait-monochrome-endpoint-protocol.md) · [数值与输出哈希](2026-12-01-portrait-monochrome-endpoint-evidence.json)

## 实际出片

Gros 目标使用真实发布的黑白人像作参考。另一张跨人物目标使用前一轮彩色参考按同一换算转成的灰度图。两组都是已登记开发素材，其中一组灰度参考由实验构造。比较使用 RGB8。强度为 0、80% 和 100% 的基线按正常 PNG 流程导出，实验臂用各自满强度图重新按现有流程合成。表中的通道跨度是每像素最大通道减最小通道的区域平均值，单位 RGB8。默认手动参数下的结果如下。[原始发布对照](2026-12-01-portrait-published-edits.md) · [Gros 本机成片](../../outputs/adaptive-reference-20261113/portrait-monochrome-endpoint-verified-a/gros/comparison.png) · [另一目标本机成片](../../outputs/adaptive-reference-20261113/portrait-monochrome-endpoint-verified-a/linus/comparison.png)

| 目标区域 | 13 号 80% → 实验臂 | 13 号 100% → 实验臂 |
| --- | ---: | ---: |
| Gros 左脸颊 | 29.85 → 16.43 | 16.99 → 0.00 |
| Gros 右脸颊 | 34.15 → 19.11 | 18.82 → 0.00 |
| 另一目标脸颊 | 23.50 → 13.13 | 12.97 → 0.00 |

两组的满强度 BT.709 加权码值亮度最大变动均为 0.4986，80% 相对目标跨度的 20% 的最大误差均为 0.8。强度为零时逐像素返回目标原图。Gros 左白幕在 80% 从 1.59 变为 2.10，另一张目标的衣服从 2.44 变为 2.62。当旧成片的色度变化抵消了部分原图色度时，连续强度混合可能比旧成片保留更多目标原色。稳定 1.3 的 80% 纯灰度作为历史结果保存。

门槛要求统一解码后的参考在每个位置的三个 RGB8 通道值相等。只改一处像素的一通道 1 码值后，候选按原路径返回。彩色负例及冻结的 8 张暖调、冷调、提亮和未编辑输出均保持原 13 号像素。已有彩色联合门槛在三种风格上仍为 0／3。这个条件表达参考像素的属性，低饱和或带染色的黑白风格均走彩色路径。

## EGM 复核与复现

EGM 要求补核实原始 JPEG 解码、不同编码的同图及零强度的手动项。正常上传带 ICC 的原 JPEG，经工作台统一色彩后，解码像素与研究输入的 PNG 相同。两种编码得到相同满强度出片。独立导入不同字节、同 RGB8 的目标，确认同图保持。配有基础亮度、橙色 HSL 和蓝色通道曲线时，黑白参考在零强度仍应用手动项，两个同像素文件之间也只应用手动项。把灰度投影挪到所有手动项之后，会改变 Gros 手动候选的 596,055 个像素，说明测试设置能区分执行顺序。

两遍主试验用时 48.03、57.70 秒，29 个 PNG 或 JSON 逐字节一致。独立重读满强度、80% 与零强度成片，核查亮度误差、颜色跨度和保持。旧 13 号在两张满强度成片上分别有 635,978／699,392 和 4,044,447／4,105,200 个像素留色。工作台与手动调色既有 12 项测试通过。初次研究核验用双精度的 0.8 重算顺序，12 个通道码值相差 1。对现有渲染器的强度参数进行单精度规范化后，重算和实际输出逐像素一致。

候选成片在独立研究脚本中实现，正常工作台用于输入、基线与兼容核查。暖调偏色、正式图片验收、真实人评和视频验证尚待推进。后续将此例纳入强风格回归，继续用有预期的彩色人像比较主要偏色问题。[人像阶段目标](2026-11-30-portrait-next-milestone.md)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_monochrome_endpoint.py $base "$base/portrait-monochrome-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_monochrome_endpoint.py $base "$base/portrait-monochrome-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_monochrome_endpoint.py $base "$base/portrait-monochrome-new-a" "$base/portrait-monochrome-new-b" "$base/portrait-monochrome-new-audit"
~~~
