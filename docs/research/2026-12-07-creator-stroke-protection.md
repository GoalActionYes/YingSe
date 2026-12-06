# 划一笔能扩大保色范围，仍未稳定覆盖多色衣服

与目标上一枚点相比，沿衣服划线后分段取样能覆盖更多颜色。滑雪夹克的保色范围从 2 个像素增到 477 个，背景冷调仍保留约 87.9%。两个夹克测区仍差 2.88、2.94 RGB8，未达到 1.5 RGB8 的预检门槛。一笔只在白球服同时达到材料保色和背景迁移要求。 [本机原图、单点、一笔及选区对照](../../outputs/adaptive-reference-20261113/creator-stroke-protection-20261207-a/creator-stroke-comparison.png)

| 区域 | 分区成片的两处色度误差 | 单点 | 一笔 | 一笔后的背景方向响应 |
| --- | --- | --- | --- | ---: |
| 滑雪夹克 | 3.03／4.90 | 3.03／4.90 | 2.88／2.94 | 87.9% |
| 观众头发 | 4.63／4.66 | 0.29／4.66 | 0.41／2.25 | 33.9% |
| 白球服 | 5.10／9.29 | 5.10／4.78 | 1.18／0.56 | 86.2% |
| 机房人物面部 | 0.39／0.41 | 0.39／0.33 | 0.14／0.32 | 74.5% |

表内色度为编码 RGB 扣除亮度后与目标原图的平均绝对差，单位为 RGB8。四组的保护权重在背景核心均为零。四条笔迹的实际成片在支持区之外逐像素保留原分区输出，亮度差最多 0.473 RGB8。观众头发与机房两例在原分区阶段就缺少足够的背景冷调，笔迹没有改善这一点。白球服用一笔后，两块测区均过线，背景方向指标保持。这是一项可展示的手动保色结果。 [事前协议](../../experimental/adaptive-reference-20261113/creator-stroke-protection-protocol.md) · [逐例测区与等量对照](2026-12-07-creator-stroke-protection-evidence.json)

两块材料区、背景方向与误差、选区外不变和亮度保持的联合结果为 1／4，低于事前要求的两例。结束把同一单点连通规则沿笔迹反复执行的方式。夹克高反差缝线和红布附近的权重依然呈细条，与白球服上连续的权重有明显差别。更换笔迹、继续加采样点或调该规则的距离阈值没有本轮过线证据。这次只输出离线开发图，使用了明确的模拟创作者位置。实际自动双图画质和完整软件验收仍待达标。 [单点结果](2026-12-06-creator-point-protection.md)

## 核对与复现

正反两遍各输出 62 张 PNG，逐张哈希一致。逐项核对两份数值记录，并直接从落盘像素独立复算八块材料区域的色度误差。四组输入的笔迹由目标原图确定，实际评分另用冻结的离线背景范围。没有笔迹的 18 个全图、无人和作者状态逐像素保留原分区图，同图检查保持原目标。图片及完整出片留在本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
& '.tools/vision-advisor-env/Scripts/python.exe' -X utf8 "$r/probe_creator_stroke_protection.py" $b "$b/creator-stroke-protection-repro" --reverse
~~~
