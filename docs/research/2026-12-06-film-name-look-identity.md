# 两套 Gold 200 配方不能按名称互相替代

在同样的两张实拍人像 RAW 上，分别关闭和启用两位作者的 Gold 200 配方。已有的 PIXLS 社区配方在 Negs 中用原生流程渲染。新对照使用 The Grain Archive 2.1.0 的 Gold 200 样式和 darktable 5.6.2。各自以其默认显影为基线，按映色的 80% 强度测量样式引入的变化。相同名称能否代表同一种编辑是本轮的问题。两套显影器和默认显影不同，差异不能单独归因于某个作者参数，也不能据此评价真实胶片。 [事前协议](../../experimental/adaptive-reference-20261113/film-name-look-identity-protocol.md) · [旧配方与原片](2026-12-03-pixls-creator-gold200.md) · [新配方说明](https://thegrainarchive.com/styles/kodak-gold-200/) · [本机对照图](../../outputs/adaptive-reference-20261113/film-name-look-identity-20261206-a/compare.png)

两张照片的两套默认显影都通过几何核查。室内与室外的梯度余弦为 0.907、0.943，轴向位移均小于 1 像素。新显影器内部的样式开关梯度余弦为 0.982、0.997，渲染日志确认两张图均执行了五个样式模块。已登记的双颊和浅色材质继续参与计算。

| 目标测区 | PIXLS 配方的红减蓝变化 | The Grain Archive 配方的红减蓝变化 | 两种编辑增量的误差 |
| --- | ---: | ---: | ---: |
| 室内右脸颊 | −28 | +26 | 23.68 |
| 室内白墙 | +17 | +34 | 21.14 |
| 室外右脸颊 | +8 | +31 | 33.67 |
| 室外浅色材质 | +21 | +22 | 24.50 |

红减蓝是各像素变化中红通道减蓝通道的中位数。误差为逐像素、多通道 RGB8 MAE。室外浅色材质的红蓝差虽然接近，三通道完整变化仍差 24.50。两张图的整图、双颊和浅色材质共 8 个测区均满足最小编辑幅度，按 3 RGB8 误差和双向 75%–125% 风格幅度门槛，互代通过 0／8。 [逐测区数值](2026-12-06-film-name-look-identity-evidence.json)

另用新显影器的照片测试普通双图。目标是其中一张默认图，参考是另一张的默认图或样式成片。目标自身的样式成片只参与出片后测量。1.3、13 号和固定减半的四个参考状态均未完整过线。以室外参考调室内为例，13 号未编辑参考已使白墙偏离 23.36 RGB8，换成新作者的样式参考后，仅传出预期白墙变化的 37.2%，距预期成片 34.08 RGB8。两版的同图检查逐像素保持。 [本机正常出片及参考输入](../../outputs/adaptive-reference-20261113/film-name-look-identity-20261206-a/compare.png)

因此后续保留具体作者、样式包版本、显影器和实际前后图的身份。仅按胶卷名称选一个转换不足以匹配这两套风格。新成片属于开发对照，可用于检查保肤、浅色材质及真实风格响应。普通双图画质仍缺达标候选。

## 复验

正反序各生成 21 张逐字节相同的规范化 PNG，以及 4 张逐像素相同的原生 PNG。12 份任务副本以内容哈希核对一致，任务编号随运行改变。两份数值回执字段和值一致，固定 JSON 键顺序后重新写出，字节也一致。从落盘图独立复算 16 个换方视角的变动、误差和方向，以及 32 项普通工作台区域误差。旧 Leniwiec 样式通过同一共享入口复跑，其规范化成片、图板和评分均复现。4 项既有工作台回归通过。

官方免费下载包为 8,098 字节，固定为 2.1.0。作者允许直接用样式处理照片，并限制样式文件和派生色表的再分发。本次只提交脚本、数据指纹、数值和说明。映色的权重和产品规则没有修改。 [官方下载入口](https://thegrainarchive.com/packs/free/) · [许可声明](https://thegrainarchive.com/license/)

在仓库根目录启动。将本机研究输出目录映射到空闲的 ASCII 盘符，确保 darktable 能读到路径。把固定的预设归档保存为研究输出目录内的 `film-name-grain-source-20261206/preset.zip`。复用既有工作台环境及两张 RAW，输出目录须未占用。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$r/probe_film_name_look_identity.py" 'Q:/' 'Q:/film-name-look-identity-repro-a'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$r/probe_film_name_look_identity.py" 'Q:/' 'Q:/film-name-look-identity-repro-b' --reverse
~~~
