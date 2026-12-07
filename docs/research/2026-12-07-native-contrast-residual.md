# 对比度重放失败的亮度与颜色归因

近景脸部主要卡在颜色，逆光合照的脸和白礼服主要卡在亮度。两组没有共同的单项修复，所以停止在这条固定曲线上只补亮度或只补颜色。 [原片、原生答案和两种诊断成片](../../outputs/adaptive-reference-20261113/native-contrast-residual-20261207-123131-a/comparison.png)

## 对照方法

沿用上一轮两张照片的目标原片、按目标均值移动曲线的成片，以及 RawTherapee 对比度 +30 的原生答案。三者保留同一尺寸、测区和 80% 合成。一个诊断只用原生亮度并保留映色成片的线性 RGB 比例，另一个诊断只换成原生线性 RGB 比例并保留映色亮度。两项都重新编码为 sRGB，使用相同的色域限制。真实答案在这里用于找误差来源，普通产品推理无法使用这两项替换。 [事前协议](../../experimental/adaptive-reference-20261113/native-contrast-residual-protocol.md) · [上轮实际成片](2026-12-07-native-contrast-pivot.md)

## 测量结果

| 目标和测区 | 上轮成片 | 只替换亮度 | 只替换颜色比例 |
| --- | ---: | ---: | ---: |
| 近景人像，脸部 | 3.38 | 3.08 | 1.90 |
| 近景人像，灰发 | 1.74 | 0.92 | 1.91 |
| 婚礼合照，脸部 | 3.52 | 0.87 | 3.61 |
| 婚礼合照，浅墙 | 1.89 | 0.26 | 1.84 |
| 婚礼合照，白礼服 | 3.98 | 1.03 | 4.63 |

表内为相对原生答案的 RGB8 平均绝对差。近景脸部只替换亮度后，亮度误差降至 0.49 RGB8，三通道误差仍超过每区 3 的上限。只替换颜色比例时，近景整张通过了完整测区和变化幅度门槛。逆光合照刚好相反。只替换颜色比例，白礼服仍只达到原生颜色变化幅度的 50.5%，低于 75% 下限。只替换亮度，合照各测区才一起通过。 [全部测区和哈希](2026-12-07-native-contrast-residual-evidence.json)

两臂各只通过一张照片，所以都未满足继续尝试单项修复的条件。受限制最多的是合照亮度替换，1.03% 的像素需要限制亮度以留在色域内，仍只有 0.345% 新增端点，没有冻结测区比旧成片退化超过 1 RGB8。上述对照支持两张照片的主要误差来源不同。要把它用于正常参考调色，需要能从普通输入独立估计亮度和颜色改变，并重新检查用户能看到的风格与偏色。现有课程版仍用原渲染。 [剪映与映色的两组跨景人像基线](2026-12-07-current-course-vs-jianying.md)

## 复现

沿用[上轮的本机环境](2026-12-07-native-contrast-pivot.md#复现)，输入为已核对的上轮输出目录，输出使用新目录。正序和反序从加载到生成回执分别为 4.08 秒和 3.94 秒，5 个 PNG 和回执逐字节一致。另从文件重建四份诊断成片并复算 88 项测区数据。原片和成片留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$inputPath = "$b/native-contrast-pivot-20261207-122702-a"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_native_contrast_residual.py" $inputPath "$b/native-contrast-residual-$stamp-a"
& $py -X utf8 "$r/probe_native_contrast_residual.py" $inputPath "$b/native-contrast-residual-$stamp-b" --reverse
~~~
