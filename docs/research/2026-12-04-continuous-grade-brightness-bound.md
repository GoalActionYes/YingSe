# 三个全图旋钮无法复现四个作者成片

把作者成片直接提供给上一轮的冷暖、饱和度和对比度渲染器后，四张照片的整图 RGB8 误差下界仍为 6.13–15.04，均高于原门槛 3。这个下界覆盖原来允许的全部参数，因此在这里继续训练同一输出方式，无法通过完整条件。多加一个独立亮度调节可以缩小部分区域误差，数值拟合的四个方向仍未通过。 [事前方案](../../experimental/adaptive-reference-20261113/continuous-grade-brightness-bound-protocol.md) · [参数、误差及复算](2026-12-04-continuous-grade-brightness-bound-evidence.json)

## 两步分别说明了什么

四个作者方向来自 Gold 200 与 REPID。这里允许直接读取目标的实际成片，用一半棋盘块拟合，在另一半评分，并交换两折。所有渲染用相同的 80% 强度。额外亮度在编码 RGB 内部裁切前等量偏移，范围为 ±32 个码值。现有三个操作不变。两种参数拟合都只用于诊断，普通两图输入不提供成片答案。 [上次训练结果](2026-12-04-real-capture-continuous-grade.md) · [两种作者来源](2026-12-03-authored-portrait-axis-limits.md)

| 目标 | 原三项的整图误差下界 | 加亮度后两折较差的整图误差 | 已知参考前后重放的整图误差 |
| --- | ---: | ---: | ---: |
| Gold 200 室内人像 | 15.04 | 11.12 | 1.09 |
| Gold 200 室外人像 | 12.08 | 12.16 | 1.61 |
| REPID 0804 | 6.32 | 3.42 | 0.77 |
| REPID 1831 | 6.13 | 3.65 | 0.57 |

REPID 0804 加亮度后的脸部两折误差都低于 3，浅色区仍为 4.25–4.27。Gold 200 室内浅墙两折从 11.27–11.75 降到 3.27–3.30，右脸颊仍为 8.43–10.03。四项版的计算下界不足以排除参数范围内的所有解，表中的结果只说明这套固定拟合没有产出合格成片。 [可查看的五列 PNG](../../outputs/adaptive-reference-20261113/grade-bright-bound-b/compare.png)

对任意允许的参数，逐通道范围来自三个或四个操作的最大加减量。把它通过裁切、舍入和 80% 合成可得保守的最终 RGB8 范围。对整个参数范围内不裁切的部分，另用绝对值的线性下界约束所有像素共用同一组参数。两种下界都留有数值和量化余量。它们约束的是这套具体的全图操作和四张已用照片。

停止将这三个量及固定亮度偏移作为真实编辑候选的开发表达。已知参考前后时，按输入颜色变化的映射在这四个方向完整通过，已有比增加全图亮度更直接的依据。接着应先用分量或颜色相关映射保住已知编辑，继而测试如何从一张普通参考估计它。当前无新训练、工作台升级或正式独立评估结果。 [既有已知参考前后成片](../../outputs/adaptive-reference-20261113/authored-portrait-axis-limit-20261203/run-a/compare.png)

## 复现

使用与上次训练相同的研究 Python、NumPy 和 SciPy。初次的 32×32 棋盘令室内一处完全少一折，该轮在拟合阶段停止，没有获得完整方向评分。按至少 64 个离线评分像素的原要求统一换成 16×16；两折最少 108 像素。

两遍实际用时 21.81 秒和 22.62 秒，21 张 PNG 逐字节一致。独立从成片重算 160 项区域分数及通过条件，并从原图复算误差下界。另有 6,144 次参数角点像素区间检查，两种公式在上一轮 6 张已知操作对照上逐像素复现成片。原工作台与渲染测试共 8 项通过。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
$a = "$base/grade-bright-replay-a"
$b = "$base/grade-bright-replay-b"
& $py "$root/probe_continuous_grade_brightness_bound.py" $base $a
& $py "$root/probe_continuous_grade_brightness_bound.py" $base $b --reverse
& $py "$root/verify_continuous_grade_brightness_bound.py" $base $a $b
~~~
