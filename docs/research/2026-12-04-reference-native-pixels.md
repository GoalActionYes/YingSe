# 直接统计参考原像素改变了颜色分布，未改善跨场景成片

13 号先缩小参考图，再统计亮度和色度。缩小时，边缘会产生原图中没有的颜色。为判断这种变化是否是目标人物和浅色区偏色的一个可修复原因，本轮直接数原尺寸参考的像素。目标图的分析、参考的分桶规则、模型权重、80% 强度及正常工作台导出沿用。固定半强度对照把既有 80% 成片向目标原图混合一半，约为原强度的 40%，并用同一份 80% 预期效果评分。所有素材已用于开发。 [事前协议](../../experimental/adaptive-reference-20261113/reference-native-pixels-protocol.md) · [实图回归门槛](2026-12-04-real-reference-regression.md)

## 成片和取舍

| 比较项 | 13 号 | 参考原像素 | 固定减半 |
| --- | ---: | ---: | ---: |
| 完整通过的开发方向 | 0／8 | 0／8 | 0／8 |
| 通过的区域检查 | 19／187 | 19／187 | 32／187 |
| Fuji 人像未加风格时脸部偏差，RGB8 | 13.32 | 23.89 | 6.78 |
| Fuji 人像脸部实际增加的风格，占预期 | 33.1% | 28.1% | 16.7% |
| 屏幕补光第 2 段右白幕关闭态偏差，RGB8 | 76.67 | 76.53 | 38.18 |
| MIT 换目标灯残差最大值，RGB8 | 20.85 | 21.81 | 10.40 |

参考原像素的 24 张普通成片全部改变。原通过的 19 项全部保留，未增加通过项。七张同图保持原像素。人像中，无风格时的脸部偏差增加约 10.57 RGB8，加入参考风格的实际响应也进一步减弱。固定减半能降低若干偏色，但该人像的风格传入只有预期的 16.7%，仍未达到联合要求。三个实图入口可查看参考、原目标、13 号、实验输出和预期。 [Fuji 人像](../../outputs/adaptive-reference-20261113/reference-native-pixels-a/fuji-portrait.png) · [屏幕补光](../../outputs/adaptive-reference-20261113/reference-native-pixels-a/screen-zoom_video2.png) · [MIT 换灯](../../outputs/adaptive-reference-20261113/reference-native-pixels-a/mit-target-relit.png)

20 个不同参考与整张一次计数逐桶相同。与原双线性取样相比，原像素直方图的 Y′、Cb、Cr 总变差最大值分别为 0.1301、0.0521、0.0692。513×515 的黑白条纹按真实黑白列数计权，三个实色样片保持原分布。取样确实会改变模型输入和成片，这次单独更换取样没有带来联合画质收益。按协议结束该直接替换方式，13 号继续使用原分析与权重。这轮未训练新权重，也未动用独立评估或展开视频测试。

## 复验

按正序和反序各完成 24 张普通 PNG、7 张同图 PNG、8 张图板，39 件逐文件一致。两份导出清单解析后相等，区域评分、换灯残差和判定一致，逐项核对了历史 13 号区域分数。目录创建到评分文件落盘的跨度约 56.9 和 57.0 秒。两轮并行执行，本数仅记录本机图片实验的文件时间跨度。另运行工作台和区域直方图的 9 项测试，全部通过。 [数值和文件哈希](2026-12-04-reference-native-pixels-evidence.json)

从研究仓库根目录，沿用[实拍回归环境](2026-12-04-real-reference-regression.md#怎么复现)。使用未存在的结果目录执行以下两遍。固定减半的测量对已经核验的 80% 成片调用 `finish_spatial(original, rendered, .5)`，用同一回归脚本的测区和 `scores` 函数评分。计数核验通过同一作者函数，将原像素作为一块计算，然后与候选逐块累加的结果比较。

~~~powershell
$script = 'experimental/adaptive-reference-20261113/verify_real_reference_regression.py'
$factory = 'probe_reference_native_pixels:native_pixels_workbench'
& $py $script $base "$base/reference-native-pixels-new-a" --factory $factory
& $py $script $base "$base/reference-native-pixels-new-b" --factory $factory --reverse
~~~
