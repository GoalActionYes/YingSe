# 保留剪白像素的亮度，排除其色度后实测

把参考图里的剪白像素从色度统计移除，同时保留其亮度信息，能减轻剪映同素材组两侧浅背景的冷色迁移。该组左右脸颊的冷向仍接近旧映色，Gros 的脸颊暖调还有退化。此配置未通过开发门槛。 [事前协议](../../experimental/adaptive-reference-20261113/reference-clipped-chroma-protocol.md) · [本机人像对照图](../../outputs/adaptive-reference-20261113/reference-clipped-chroma-20261207-forward/jianying-comparison.png)

## 实际输出

采用冻结 13 号，从普通输入判断每个参考像素是否有通道达到 254 或 255。统计色度时降低这些像素的贡献，通过与参考相同的空间缩放记录可用覆盖。保留原 Y′ 统计、目标侧条件、模型及原尺寸渲染。参考无裁切、全白或色度支持不足一半时保留原统计。同图逐像素保持。

| 固定对照 | 原基线 | 剔除剪白色度 | 判断 |
| --- | ---: | ---: | --- |
| 剪映组，青光参考产生的脸颊冷向 | 35.37 | 35.03 RGB8 | 仍高于 26.41 的开发线 |
| 剪映组，两处浅背景的冷向绝对变化 | 10.21／5.54 | 8.92／3.76 RGB8 | 两处均减轻 |
| 剪映组，参考加暖时脸颊的暖向变化 | 10.40 | 10.07 RGB8 | 保住加暖幅度 |
| Gros 低档，暖调的左／右脸响应 | 64.1%／82.2% | 49.9%／60.4% | 原可测的右脸响应跌出门槛 |
| Gros 暖档，浅背景未编辑参考误差 | 18.31／14.25 | 17.43／13.60 RGB8 | 有局部改善，仍超线 |

剪映组两项暖调的对比取同工作色域的渲染 PNG。原剪映记录取窗口原生预览，既有产品对照的映色采用 MP4 同帧；上表以 PNG 对 PNG 检查这次修改的相对效果。原先的竞品胜负范围不变。 [既有竞品范围](2026-12-07-current-course-vs-jianying.md)

中档混光原样参考的有效色度支持为 47.2%，该状态触发原统计回退。加暖版本已没有达到端点的像素，继续使用原全量统计。原参考及其加暖后两张成片均保持，左颊 −7.2% 的反向仍在。这个案例的结果只说明当前候选没有触及反向现象，不能由此排除高光像素是否参与了它。Gros 暖档原样候选有 2.45% 的像素出现新通道端点，超过 1% 的限制；同档冷调的左脸绝对误差从 17.04 升到 18.29 RGB8。 [Gros 实际出片](../../outputs/adaptive-reference-20261113/reference-clipped-chroma-20261207-forward/gros-comparison.png)

五档 Gros 完整通过 0／5，四组实际作者方向 0／4。Gold 200 的基线输出逐像素保持；REPID 1831 的脸部开态误差只从 8.54 降至 8.48 RGB8。四组绝对误差及增量均保留。当前决定是结束这项固定色度加权。两侧浅背景的收益可用作后续对照，脸部风格反向与未编辑参考的误传仍需要分开处理。 [实际作者出片](../../outputs/adaptive-reference-20261113/reference-clipped-chroma-20261207-forward/authors-comparison.png) · [逐区摘要](2026-12-07-reference-clipped-chroma-evidence.json)

## 复现

首次负例的合成条纹在行翻转后保持原图，误走同图旁路，修正为列反转后重新开始。冻结输入应用原统计时，15 张 Gros PNG 和 8 张真实作者 PNG 逐像素复现已有产品导出。正反序分别 13.61 和 13.55 秒，31 份输出和回执逐字节一致。另从落盘 PNG 复算 60 组 Gros 的误差与方向响应。完整照片、成片及回执留在本机。产品源码和正式独立评估未改动。

在研究工作树沿用 [五档实拍出片的 Python 依赖](2026-12-07-gros-video-light.md#本机复验)，使用已有模型与素材。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$p = 'experimental/adaptive-reference-20261113/probe_reference_clipped_chroma.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/reference-clipped-chroma-a-$stamp"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/reference-clipped-chroma-b-$stamp" --reverse
~~~
