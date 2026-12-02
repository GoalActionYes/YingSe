# 缩放顺序能改变高光边缘，未复现上一轮的浅色区退化

三张全尺寸实拍人像使用相同颜色表，只交换调色与缩放的顺序。两条路线的浅色区最大平均差为 **1.36 RGB8**，没有任何一款配方、缩放器和分辨率达到上一轮 **3.53 RGB8** 的差异量级。变化最大的个别边缘像素仍有 14 码值的单通道差。对这批流程，优先排查亮部输入转换和拟合响应。LUTBench 的 S024 原始 LUT 与原尺寸目标导出未取得，仍无法具体归因该图的高光退化。[事前协议](../../experimental/adaptive-reference-20261113/highlight-resize-order-protocol.md) · [上一次同款暖调结果](2026-12-02-lutbench-shared-look-coverage.md)

## 两条顺序的实际成片

使用首映、赛场、会展三个不同拍摄来源的编辑前 JPEG，原始长边分别为 1,492、4,000、3,109 像素。源文件和 sRGB 解码均按先前登记版本。一份源文件没有嵌入 ICC，继续按 sRGB 解释。用 OpenStill 的固定暖调 `golden-hour` 和提亮暗部 `lift-shadows` 作为已知编辑。各输入在 16 位整数 sRGB 编码值上应用颜色表和缩放，最后统一用 80% 合成并转为 RGB8。图板从左到右是原图、先调再缩、先缩再调和绝对差。绝对差放大 16 倍以显示边缘范围。[本机顺序成片](../../outputs/adaptive-reference-20261113/highlight-resize-order-a/compare.png) · [配方及许可来源](2026-11-30-openstill-look-supervision-intake.md) · [来源照片修订](2026-12-02-commons-authored-portrait-replay.md)

| 缩放方式与长边 | 暖调浅色区，最差均值 | 提亮暗部浅色区，最差均值 | 暖调浅色区，最大通道差 |
| --- | ---: | ---: | ---: |
| 面积插值，236 | 1.360 | 0.127 | 14 |
| 面积插值，768 | 0.470 | 0.054 | 13 |
| Lanczos4，236 | 0.183 | 0.040 | 8 |
| Lanczos4，768 | 0.199 | 0.064 | 8 |

数值单位为 RGB8。暖调浅色区的编辑响应为 92.2%–100.1%，在既有 75%–125% 幅度参照内。最坏平均差出现在首映人像有高反差灯点的浅色区域。该组 687 个浅色区像素中，第 95 百分位的像素平均通道差为 5.33。选择相同的缩放顺序有助于避免带边缘的问题。此次对照采用的是已知全局表与固定解码。它衡量两种顺序产生的差异，而 3.53 来自上一轮两个拟合版本相对同一目标的误差增量，该数字只作为量级参照。

## 可确认的发表图来源

从 1,158 个已用开发内容编号中定位了发表图 1 的织物和山水。织物缓存覆盖了整个发表格，配准后的梯度余弦为 0.964。山水缓存只覆盖发表格的中下部，约 55.7% 像素可对齐，梯度余弦为 0.867。原查询与同照片的暖调五组全部达到定位条件，20 个不同内容交叉检查均未误入。花、街景和双人照未在本次五个开发目录中定位。[原图匹配检查](../../outputs/adaptive-reference-20261113/lutbench-local-originals-a/matches-aligned.png) · [LUTBench 发表图与解码说明](https://arxiv.org/html/2611.23113v1)

两张缓存均为 1024×683 的既有渲染副本。配准后可见，织物与山水的缓存相对发表图在重叠范围的编码亮度中位分别高 **35.29、101.83** 个码值。山水只在局部重叠范围测量。这两个数值无法区分上游显影和其他转换，但说明不能把缓存副本直接当作 LUTBench 输入，用来复原精确的 S024 调色。正式开发验证优先寻找保留相同输入转换、亮部与原尺寸目标成片的跨拍摄材料。下一轮先检查以同一底图为原点时，亮中性区域的目标颜色能否被已知参考可靠约束，并同时核对两处肤色，避免仅把整体效果调淡。

## 复现与复核

两次原片定位分别耗时 90.61、76.23 秒，核对去重后缓存指纹与候选记录一致。两次出片用时 25.80、25.66 秒，145 张 PNG 一致。独立从落盘结果复算 108 项区域指标，12 个恒等对照逐像素无差。原片复核采用先缩 RGB 再转灰度，织物候选的内点为 204，定位脚本先转灰度再缩得 203。首遍复核误要求两种预处理的内点数完全相同，随后改为核对事前要求的最少内点与重叠范围，再复核同一图。生产判定与出片未改。EGM 复核细化了量级解释、16 位中间精度和原片定位的适用范围。[小型数值摘要](2026-12-02-highlight-resize-order-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$root='experimental/adaptive-reference-20261113'
$figure="$base/lutbench-published-portrait-source-a/teaser.png"
$cache="$base/tst100k"
& $python "$root/audit_lutbench_local_originals.py" $figure $cache "$base/lutbench-local-originals-new-a"
& $python "$root/audit_lutbench_local_originals.py" $figure $cache "$base/lutbench-local-originals-new-b"
& $python "$root/probe_highlight_resize_order.py" "$base/commons-authored-portrait-source-a" "$base/openstill-look-intake-source" "$base/highlight-resize-order-new-a"
& $python "$root/probe_highlight_resize_order.py" "$base/commons-authored-portrait-source-a" "$base/openstill-look-intake-source" "$base/highlight-resize-order-new-b"
& $python "$root/verify_highlight_resize_order.py" "$base/highlight-resize-order-new-a" "$base/highlight-resize-order-new-b" "$base/lutbench-local-originals-new-a" "$base/lutbench-local-originals-new-b" $cache
~~~

地点、完整照片、颜色表和成片留本机。本轮无产品功能或模型改动，无训练和新增运行依赖。
