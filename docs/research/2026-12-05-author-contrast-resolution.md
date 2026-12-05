# 原尺寸 PNG 减少多尺度对比度重放误差

在真实作者的同一对比度均衡器设置下，对比先把目标缩到 1024 再调色，与在原尺寸 PNG 上调色后再缩小。三个目标的应改色区误差都下降，其中客厅完整过线。复印室浅色仍超线，人像左脸的变化幅度也超线，因此本轮原尺寸方案只在 1／3 个方向通过完整标准。 [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-resolution-protocol.md) · [实际成片](../../outputs/adaptive-reference-20261113/author-contrast-resolution-20261205-a/compare.png)

保持相同目标、已核验作者参数、原生渲染器、8 位 sRGB 与 80% 强度。两种输入尺寸最终都输出长边 1024。同图的原始尺寸为 6020×4024 或 4024×6026。使用从目标 RAW 关闭模块得到的 PNG 作为重放输入，目标 RAW 的开关只用于离线出片评分。这项比较能核实原尺寸处理的效果，RAW 到 RGB8 的渲染和多尺度位置差异仍可能影响极端区域。 [作者素材和原生答案](2026-12-05-author-contrast-equalizer.md)

| 目标 | 应改色区 MAE，先缩小 → 原尺寸 | 原尺寸的风格幅度 | 原尺寸完整结果 |
| --- | ---: | ---: | --- |
| 复印室 | 9.38 → 2.51 RGB8 | 118.5% | 浅色区误差 7.79 RGB8，近中性色也超线 |
| 客厅 | 4.30 → 2.22 RGB8 | 82.8% | 通过 |
| 人像 | 5.00 → 1.40 RGB8 | 100.8% | 左脸颊变化为预期的 159.9% |

在人像里，左脸颊的绝对误差由 8.60 降到 2.76，右脸颊由 8.16 降到 1.81。左脸颊仍触发原有的幅度退化判据。原尺寸 PNG 再次关闭模块导出的整图误差为 0.035–0.039 RGB8，远低于开启模块后的变化误差。因此，先缩图确实会损害已知操作的复现。保留客厅正例和另外两组真实反例。由于只通过一个方向，本轮未把已知操作路径接入软件。普通两图中如何取得可靠作者意图，以及独立自然度和视频验证，仍按原目标执行。 [分区域数值和哈希](2026-12-05-author-contrast-resolution-evidence.json)

## 本机复现

正反序分别用时 51.00 和 52.28 秒，16 张规范化 PNG 与完整数值逐件一致。另从落盘图复算 102 项区域误差和 56 项方向幅度。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$parent = "$b/author-contrast-equalizer-20261205-c"
$identity = (Get-FileHash -LiteralPath "$parent/results.json").Hash.ToLowerInvariant()
& $py -X utf8 "$r/probe_author_contrast_resolution.py" $b $cli $parent $identity "$b/author-contrast-resolution-repro-a"
& $py -X utf8 "$r/probe_author_contrast_resolution.py" $b $cli $parent $identity "$b/author-contrast-resolution-repro-b" --reverse
~~~

采用同一现成 Python 环境与上一阶段的原生出片目录。原尺寸图片和编辑配置留本机。
