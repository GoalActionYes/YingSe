# 两组作者压暗对照补足 30 个素材来源组

六个公开版本均取得原件，合计 35,520,191 字节。两位摄影者都在公开文件历史中记录了降低曝光，两组主图的空间对应和实测压暗达到既定素材线。各配一张来源无关的目标后，封存清单从 35 对、28 个内容组增至 **37 对、30 个保守内容组**，81 个文件角色的原件哈希互异。正式独立画质评估仍为 0 组。 [事前协议](../../experimental/adaptive-reference-20261113/documented-darken-intake-protocol.md) · [版本、分组和读数](2026-12-05-documented-darken-intake-evidence.json)

| 组合 | 参考编辑前后的观察 | 目标可测区域 |
| --- | --- | --- |
| Baeza 建筑 → 人像 | 13 号的 sRGB 口径中，亮度中位数下降 19.21 RGB8。梯度相似度 0.9973，共同有效像素 99.81%。 | 左右脸颊分别有 992、1,404 个可测像素。灰色背景有 24,000 个。 |
| Roxbury Crossing 车站 → 无人走廊 | 采用作者最后一次降低曝光的版本。13 号的 sRGB 口径中，亮度中位数下降 31.31 RGB8。梯度相似度 0.9991，共同有效像素 91.18%。 | 白墙有 35,100 个可测像素，原图中位 RGB 为 161／147／128，保留现场颜色作为比较起点。 |

首个人像白衬衫测区只有 82 个可用像素，低于 256 的原素材门槛，保留高光缺测记录。以同图灰色背景登记中性色测区，保留两颊测区及其门槛。两组只核对希望向何方向改变、哪些可见材料可能被误染。真实目标没有作者制作的对应成片，未给出目标应压暗多少的标准答案。 [建筑前后版本](https://commons.wikimedia.org/wiki/File:Baeza_-_Ayntamiento_-_02.jpg) · [车站前后版本](https://commons.wikimedia.org/wiki/File:Roxbury_Crossing_MBTA_Orange_Line_Station,_May_2026.jpg) · [人像版本与许可](https://commons.wikimedia.org/wiki/File:Headshot_CC.jpg) · [走廊版本与许可](https://commons.wikimedia.org/wiki/File:Corridor_en_blanc.jpg)

车站两个版本都含 Display P3 主图和尺寸为 2797 × 2098 的 HDR 增益图。其增益图像素 SHA-256 相同，实测主图明显变暗。走廊附带一份缩略图。按映色现有图片导入方式使用主图，统一记录稳定版 RGB 与 13 号 sRGB 两套读数，附图单独保留身份。本轮曝光方向是 SDR 主图的测量结果。 [既有增益图与导入验证](2026-12-03-reference-hdr-aux.md)

## 复验和使用

六件均核对公开版本长度、SHA-1、SHA-256 和解码尺寸。既有排重覆盖 9,760 个开发指纹、65 个封存原件、13 个此前技术预配文件，另独立排查最近的 100 个 Synthetic50 开发输入。四个新拍摄来源与登记作者无匹配。正反两遍来源报告和资格报告逐字节一致。合并清单按既有规则保留原 28 组和新两组。没有使用这六件运行候选、选型或评分。全量原件和逐角色清单留本机。 [原 28 组及用途](2026-12-05-sealed-roster-coverage.md)

候选过开发门槛后，用这两组检查参考有意变暗时能否传对方向，以及人像和白墙在未编辑参考下会不会意外变色。场景原有暗度、相对改动和成片绝对误差分别登记，人工评价使用独立成片与真实反馈。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$p = "$b/documented-darken-intake-20261205"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
$regions = "$r/documented-darken-target-regions.json"
& $py -X utf8 "$r/audit_documented_darken.py" verify $b $p --regions $regions --report "$p/repro-a.json"
& $py -X utf8 "$r/audit_documented_darken.py" verify $b $p --regions $regions --report "$p/repro-b.json" --reverse
~~~
