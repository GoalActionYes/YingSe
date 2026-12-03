# 补充暖灯人像颜色改善了脸颊，但整图暖调仍不足

在同样 8,192 个拟合点和同一个三次查表映射下，补充暖灯照片比补充等量冷灯照片更有效。暖灯目标右脸颊误差由 **3.80 降至 3.27 RGB8**，左右白幕分别降至 **2.81 和 2.23**。两侧白幕通过，右脸颊仍高于 3，整图风格幅度也不足。室内目标三臂都通过。[事前协议](../../experimental/adaptive-reference-20261113/paired-warm-color-support-protocol.md) · [人像实际成片](../../outputs/adaptive-reference-20261113/paired-warm-color-support-a/gros/compare.png) · [室内实际成片](../../outputs/adaptive-reference-20261113/paired-warm-color-support-a/mit/compare.png)

## 实际补充了什么

主参考与目标沿用 MIT 和 Gros 各两档实拍。额外配对取 Gros 第 1 包的 01 冷暖原片。先按原文件哈希核验，复用 ICC 转 sRGB 和 1024 × 683 的 Lanczos 解码，再给每张照片施加同一个已经冻结的 golden-hour 色表。两条补充臂各保留同一主参考的 4,096 点，分别加入同一补充人物冷灯或暖灯下的 4,096 个不同 RGB。以同一参考凑满 8,192 点作为对照。参考留出与原强度 80% 一致。端点过滤导致各通道有效点略有差异，三个臂的总点数都相同。目标原图仅用于渲染，标准目标和区域在预测保存后用于评分。[供体原片和许可](2026-11-20-gros-portrait-light-intake.md) · [固定目标和参考](2026-12-03-target-lamp-crossed-look.md)

| 暖灯目标，冷灯主参考 | 单参考 | 补冷灯样本 | 补暖灯样本 |
| --- | ---: | ---: | ---: |
| 右颊距最近训练色超过 12 RGB8 | 100.00% | 100.00% | 79.95% |
| 右颊开态误差 RGB8 | 4.67 | 3.80 | 3.27 |
| 左白幕开态误差 RGB8 | 2.51 | 3.81 | 2.81 |
| 右白幕开态误差 RGB8 | 2.26 | 3.80 | 2.23 |
| 整图风格幅度 | 64.7% | 50.2% | 58.5% |

暖样本使右颊缺覆盖比例下降 **20.05 个百分点**，最近颜色距离的中位数由 **63.05 降至 32.70 RGB8**。右颊误差相对冷样本下降 **0.53 RGB8**。两项都达到了补样证据线，但整体暖调幅度仍低于 75%，右颊绝对误差也未过线。与原三次基线相比，暖样本没有丢掉原通过区域。暖样本臂的目标换灯最坏误差为人像 **2.86**、室内 **2.13 RGB8**，均低于 3。这个结果支持补实际缺色有局部用途；颜色覆盖、整图变化幅度和原通过部位都要继续约束。停止用这些有限样本继续调三次映射。下一版普通双图依旧缺少可用的跨内容风格学习和独立画质证据。[精简指标与回执](2026-12-03-paired-warm-color-support-evidence.json)

## 校正素材说明与复现

初次执行把第 1 包供体从仅包含第 2、3、4 包的处理缓存读取，未生成成片。改用原来指定的第 1 包 01 原片后成功。用同一套解码从第 2、3 包原片重建上轮四张参考及目标，逐像素匹配归档。第 1 包供体的 EXIF 白平衡模式为自动，主参考和人像目标来自另外两包，EXIF 模式为手动。第 3 包存在快门变化，模式字段无法证明白平衡增益如何变化。上轮报告已修正对此的描述，事前协议和已经核验的成片保留原身份。[第 2、3 包采集记录](2026-11-22-gros-remaining-archives.md)

两遍耗时 **50.45 秒和 50.62 秒**。26 张 PNG 逐项同哈希，独立从落盘图复算 240 项数值，另由供体原片用逐点距离重算右颊的覆盖。原图、标准目标、详细报告和全部成片只保留本机。稳定 1.3 仍用于课程交付。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py='./.tools/adaptive-env/Scripts/python.exe'
$p="$base/target-lamp-crossed-look-a"
$a="$base/paired-warm-color-support-repro-a"
$b="$base/paired-warm-color-support-repro-b"
& $py "$root/probe_paired_warm_color_support.py" $base $p $a
& $py "$root/probe_paired_warm_color_support.py" $base $p $b --reverse
& $py "$root/verify_paired_warm_color_support.py" $base $p $a $b
~~~
