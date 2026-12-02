# 逐像素混合能减轻偏色，仍缺足够的暖调

2026-12-03。这轮使用两组实拍参考、两个目标人像、每组五种参考光照，总共 20 个开态。允许每个像素用不同权重混合 1.3、13 号、全局增益分离和目标原图，使它在编码 RGB 内尽可能接近预期。离线计算知道哪张参考有意加暖，也直接读取目标预期。未编辑的关态固定为原图。这个设置用来判断现有成片能否提供足够的颜色变化，普通两图软件没有接入它。[事前协议](../../experimental/adaptive-reference-20261113/clemons-pixel-mixture-capacity-protocol.md) · [整张选版此前的结果](2026-12-01-clemons-render-selection-bound.md)

## 实际出片

| 20 个开态 | 全图误差范围，RGB8 | 整图误差不超过 3 |
| --- | ---: | ---: |
| 13 号原成片 | 4.920–26.057 | 0／20 |
| 13 号统一减半 | 3.212–13.818 | 0／20 |
| 逐像素最近混合 | 1.075–2.134 | 20／20 |

逐像素混合的四组完整通过数是 **0／4**，单张开态完整通过数是 **0／20**。例如参考 09-3220 的 Gros 成片中，两侧白幕都过区级线，左、右脸颊的暖调仅达到预期的 26.1% 和 14.2%。只看 RGB 均值会把接近原图、暖调不足的输出算成改善。Gros 使用双颊和两侧白幕，Linus 只使用一个已登记脸颊区。五种状态的共同有效覆盖在全部区均为 100%。误差和投影用完整裁剪区域测量，共同覆盖只作另一个门槛。13 号和减半只作误差、区域响应对照，整张选择使用原来的全组判定。[Gros 两组本机对照之一](../../outputs/adaptive-reference-20261113/clemons-pixel-mixture-capacity-a/gros/09/compare.png) · [Linus 本机对照](../../outputs/adaptive-reference-20261113/clemons-pixel-mixture-capacity-a/linus/10/compare.png)

## 混合权重还能改变多少

离线最近点失败可能是目标函数的选择，也可能是可混合的颜色不够。另按每区的有符号暖调投影求上界，把开态每个像素在四个结果间自由选择带来的最大变化全部加上，再计入量化余量。关态依旧固定为原图。在这项条件下，以下五个全裁剪测区的上界低于原有 75% 门槛。

| 目标、参考状态 | 测区 | 暖调投影上界 |
| --- | --- | ---: |
| Gros，09-3222 | 右脸颊 | 58.38% |
| Gros，10-3245 | 右脸颊 | 51.45% |
| Gros，10-3247 | 右脸颊 | 45.83% |
| Gros，10-3248 | 右脸颊 | 73.67% |
| Linus，10-3247 | 脸颊 | 74.45% |

这五个测区分布在四组中的三组。剩余一组的最近点未通过，单凭上界无法排除换一种混合目标。上界只检查固定关态下一项必要条件，超过 75% 的数值不代表可同时满足绝对误差、投影和色度误差。已有成片这条混合路线不进入训练。后续仍需能产生偏色减少、肤色暖调方向和幅度均合适的新成片，再验证正常双图是否能估出这些变化。课程 1.3 和 13 号基线沿用原版。

## 复现和 EGM 复核

两遍本机用时分别为 151.7 和 144.8 秒，各产出 20 张原尺寸 PNG、四张并排图及一份报告，25 个文件逐项哈希一致。报告 SHA-256 为 `411c1edc51be979edc1a4d41fa4eb61b425f79935cb67fc2ffa47bc869b0c66b`。独立脚本用时 21.3 秒，重读 20 张保存图，重算 50 个区域的结果和整数分数上界。用另一套约束求解在每个成片的五个固定位置独立重算，100 个位置的最大通道舍入差约 0.4954。

EGM 复核划定了上界的固定关态和完整测区范围，并指出精确半码值与浮点舍入可能相差 1。保存图按 float64 最近点的实际舍入计分，已独立确认一个合成半码值用例会向下舍入。排除结论使用整数分数复算，包含每通道最多半码值的舍入余量，5 项判定一致。协议的四分钟指每遍本机用时，脚本在每张图完成后核对墙钟。未完成运行会缺少末尾报告。使用正常 Python 解释器读取静态的已核验本机归档，保持原有归档校验。真实图、完整出片和运行环境只留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$a = "$base/clemons-pixel-mixture-capacity-check1"
$b = "$base/clemons-pixel-mixture-capacity-check2"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_pixel_mixture_capacity.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_pixel_mixture_capacity.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_clemons_pixel_mixture_capacity.py $base $a $b
~~~
