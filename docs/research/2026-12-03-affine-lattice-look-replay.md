# 让颜色随整体趋势延伸，改善了右脸颊但使白幕退化

2026-12-03。上一轮的冷灯参考缺少暖灯目标右脸颊所需的颜色。按全部参考训练格核对，右颊 **99.62%** 的像素距最近参考颜色超过 12 RGB8 欧氏距离。把同一配方用在暖灯参考时，这个比例为 **58.62%**。两档只改变参考原片的光照与成像状态，共用同一数字后期。结果支持参考的颜色覆盖会影响跨场景重放，不能单独证明是失败的全部原因。[事前协议](../../experimental/adaptive-reference-20261113/affine-lattice-look-replay-protocol.md) · [上一轮成片](2026-12-03-target-lamp-crossed-look.md)

## 为什么比较这两种拟合

两条新臂使用相同参考前后图、每档 4,096 个棋盘训练点、相同 9³ 色格及正则，保留旧版原尺寸渲染和 80% 强度。对照直接拟合 RGB 变化。新臂先从参考配对学一条仿射变化，再用相同色格拟合余下部分。两条臂均只用参考配对估计颜色，不读取目标的答案或人脸测区。所有出片保存后读取已登记的标准目标成片计分。另保留上轮使用完整参考训练格的旧三次映射，作为真实工程基线。两条色格臂的数据量相同，旧三次使用更多数据，不能把跨拟合器差异全部归因于模型形式。

| 暖灯人像，冷灯参考 | 旧三次映射 | 直接拟合色格 | 仿射趋势加色格 |
| --- | ---: | ---: | ---: |
| 右脸颊绝对误差 RGB8 | 4.38 | 3.13 | 3.56 |
| 右脸颊风格响应 | 89.5% | 63.7% | 90.8% |
| 左白幕绝对误差 RGB8 | 2.46 | 2.73 | 2.98 |
| 右白幕绝对误差 RGB8 | 2.26 | 2.73 | 3.23 |

明暗和色彩响应的允许范围沿用 75%–125%，区域误差沿用 ≤3 RGB8。仿射趋势比旧三次将右脸颊误差降低 0.82 RGB8，也保住了可测风格。但右脸颊仍超线，原来通过的右侧白幕也超线。只用格点的脸颊响应降到 63.7%，左侧白幕也因风格幅度不足失去通过。两条新臂都未通过人像。室内三条臂均通过；两档目标光照误差分别为 2.10、0.99、1.85 RGB8。人像对应数值为 3.10、2.72、2.54 RGB8。[本机人像对照](../../outputs/adaptive-reference-20261113/affine-lattice-look-replay-a/gros/compare.png) · [本机客厅对照](../../outputs/adaptive-reference-20261113/affine-lattice-look-replay-a/mit/compare.png)

## 暂停这一外推方案

冷灯与暖灯参考对暖灯目标右脸颊的最近颜色距离中位数分别为 **58.95** 与 **16.42**。两条色格臂在参考棋盘留出均过 3 RGB8，但这种留出仍来自同一张参考并可重复相同 RGB。仿射趋势在已知线性的合成未见颜色中误差为零，真实人像仍有退化。当前证据支持下一轮优先引入确实缺少的肤色和浅色样本作为配对监督，再比较真实人物和室内出片。保留普通两图如何取得编辑线索的缺口。色格作用在 RGB 颜色域，可以用全局映射表达，和按图像位置调色的 13 号属于不同输出。课程版和完整验收状态没有变化。[小型数值摘要](2026-12-03-affine-lattice-look-replay-evidence.json)

## 复现

两遍用时 54.56 和 53.34 秒，反序复跑，18 张 PNG 逐项一致。独立从保存图片复算 240 项指标，并用逐点距离重新核对两档参考的右脸颊覆盖。媒体、完整输出和参考原片留本机。沿用上轮固定源目录，选择未占用的新目录。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$py='./.tools/adaptive-env/Scripts/python.exe'
$parent="$base/target-lamp-crossed-look-a"
$a="$base/affine-lattice-look-replay-repro-a"
$b="$base/affine-lattice-look-replay-repro-b"
& $py "$root/probe_affine_lattice_look_replay.py" $parent $a
& $py "$root/probe_affine_lattice_look_replay.py" $parent $b --reverse
& $py "$root/verify_affine_lattice_look_replay.py" $parent $a $b
~~~
