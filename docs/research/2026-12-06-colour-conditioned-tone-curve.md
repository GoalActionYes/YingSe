# 用原色估计明暗改善了部分肤色，浅色区域仍未过线

上一轮的一条全图明暗曲线在 Gold 200 室内右脸颊偏差明显。这轮给两种映射同样的七个拟合系数。一种只看原来的亮度，另一种用其中两个系数读原图的红减绿和蓝减绿。第二种确实能让相同亮度、不同颜色的像素得到不同的明暗调整，但在四个实际作者方向上，两种映射都只完整通过 REPID 的两组。 [事前协议](../../experimental/adaptive-reference-20261113/colour-conditioned-tone-curve-protocol.md) · [本机全部对照](../../outputs/adaptive-reference-20261113/colour-conditioned-tone-20261206-a/compare.png)

| 测试和区域 | 只看亮度 | 同时看原色 |
| --- | ---: | ---: |
| 目标留出图块，Gold 200 室内右脸颊 | 6.15 | 3.04 |
| 目标留出图块，Gold 200 室内左脸颊 | 1.23 | 2.50 |
| 从另一场景配对获得曲线，Gold 200 室内右脸颊 | 5.22 | 3.89 |
| 从另一场景配对获得曲线，Gold 200 室外右脸颊 | 3.41 | 1.93 |
| 从另一场景配对获得曲线，Gold 200 室外浅色材质 | 5.91 | 5.90 |
| 从另一场景配对获得曲线，REPID 0804 浅色区域 | 2.06 | 0.95 |

表中为 RGB8 平均绝对误差。现有每区上限为 3，另外保留有效编辑响应门槛。同一张目标图内，两组 Gold 200 都未在两个留出折上完整通过。跨场景转用后，室外右脸颊达到误差门槛，左脸颊仍为 3.04，浅色材质仍为 5.90。两组 REPID 在相同门槛下原已通过。保留原色对脸颊亮度的局部收益，结束这套固定双色系数映射作为完整候选的路线。[数值与哈希](2026-12-06-colour-conditioned-tone-curve-evidence.json)

两臂都直接使用作者成片的色度重建，只改变待测的明暗估计，并以实际导出的 RGB 成片评分。跨场景测试还给出了真实参考的编辑前后图。编辑关闭态直接使用目标原图。已知参考前后图时，现有配对 RGB 拟合仍通过 4／4，说明这些案例可表达的调色比这套简单明暗映射更丰富。普通一张参考加一张目标的算法仍需证明能估出正确的颜色和明暗。两种映射均未接入软件，独立验收未启用。[前次单曲线结果](2026-12-06-target-tone-capacity.md) · [普通双图及已知配对结果](2026-12-06-authored-output-envelope.md)

## 复验

两遍按正序和反序运行，分别用时 17.45 秒和 16.78 秒。18 件输出逐字节相同。独立用明暗结点插值重建 16 张落盘成片，全部逐像素一致，复算 80 组区域误差和投影。合成测试验证了同图保持和同亮度异色的明暗差异。4 项既有工作台回归通过。复用现有环境和作者归档，成片留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe -X utf8 experimental/adaptive-reference-20261113/probe_colour_conditioned_tone_curve.py `
    $base "$base/colour-conditioned-tone-repro"
~~~

反序复验使用新目录并加 `--reverse`。[执行脚本](../../experimental/adaptive-reference-20261113/probe_colour_conditioned_tone_curve.py)
