# 亚像素配准减少画面边缘误差，未通过 CUBE 全画面重放

用剪映未调色预览和实际旁路 MP4 估计亚像素画幅后，两张图留出区域的平均差由 2.31／1.81 降至 2.04／1.67 RGB8。改善约 12%／8%，低于事前设定的 25%。最差的加暖 CUBE 重放块从 9.06／6.96 降至 6.45／4.44，两张仍未通过完整画面门槛。 [本机旁路并排](../../outputs/adaptive-reference-20261113/jianying-bypass-geometry-20261207-final-a/bypass-comparison.png) · [本机加暖重放](../../outputs/adaptive-reference-20261113/jianying-bypass-geometry-20261207-final-a/warm-comparison.png)

## 同一套配准怎样用于两个效果

先用未调色画面中互不相邻的训练块拟合两个方向的平移和缩放，参数冻结后才重放青光和加暖参考。两个镜头的估计接近，中心取样点均向右约 0.3 像素、向上约 0.5 像素，边缘缩放分量小于 0.7 像素。两张强边缘的差分别由 5.86／4.17 降到 4.45／3.39 RGB8。保留原第 1 秒取帧、样本、色表正则和留出分布。校准未使用已调色目标，随后为表达能力对照拟合共享色表时仍使用原生剪映效果。 [事前协议](../../experimental/adaptive-reference-20261113/jianying-bypass-geometry-protocol.md) · [原全画面基线](2026-12-07-jianying-full-frame-cube.md)

| 参考和目标 | 最差块原值 | 最差块配准后 | 留出块达到 3 RGB8 的比例 |
| --- | ---: | ---: | ---: |
| 青光，人像一 | 9.10 | 6.33 | 79.6% |
| 青光，人像二 | 6.83 | 4.55 | 84.9% |
| 加暖，人像一 | 9.06 | 6.45 | 79.6% |
| 加暖，人像二 | 6.96 | 4.44 | 84.9% |

最差块的门槛为 6 RGB8，另要求至少 95% 的留出块达到 3 RGB8。四个组合的平均误差都减少，留出块比例仍不足。两份配准 CUBE 由 FFmpeg 实际回读时，四张输出与映色采样器逐像素相同。剩余差异出现在取帧到剪映预览参考的比较链上，需要独立证据区分缩放滤波、边缘处理、色度取样和颜色转换。本轮结束只靠全局位移和缩放的配置。课程功能、用户素材和正式独立集均未参与更改。 [青光重放](../../outputs/adaptive-reference-20261113/jianying-bypass-geometry-20261207-final-a/cyan-comparison.png) · [逐图读数及哈希](2026-12-07-jianying-bypass-geometry-evidence.json)

## 复验

正反序分别用时 4.14 秒和 4.06 秒，13 张 PNG、两份 CUBE 与结构化回执逐字节一致。用合成恒等和已知亚像素偏移检查仪器，并从存图复算逐块误差、强边缘、两颊、浅背景和四份 FFmpeg 读回。首轮运行的视口记录以 Python 元组读取，历史 JSON 以数组保存，导致身份检查误报。统一记录表示后复跑，原始输入哈希保持一致。

沿用[上一轮的环境及本机归档](2026-12-07-jianying-full-frame-cube.md#复验)。这是两张开发静态画面的输入校准，普通双图自动调色、独立真人评价、运动视频、Premiere 和达芬奇仍需单独验证。

~~~powershell
$prior = "$b/jianying-full-frame-cube-20261207-a"
& $py -X utf8 "$r/probe_jianying_bypass_geometry.py" $b 'docs/research' $prior "$b/jianying-bypass-geometry-$stamp-a"
& $py -X utf8 "$r/probe_jianying_bypass_geometry.py" $b 'docs/research' $prior "$b/jianying-bypass-geometry-$stamp-b" --reverse
~~~
