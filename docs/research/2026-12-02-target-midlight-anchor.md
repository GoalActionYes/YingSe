# 扣除成片整体明暗偏移后，人像更接近原亮度，有意压暗被抵消

将原 13 号成片相对目标的亮度偏移取一个中位数，再从整幅成片扣掉。Clemons 四组轻暖对照的最坏明暗误差均下降，50 个暖调分项仍只有 12 个通过，四组均未达到旧联合门槛。两张目标的作者有意压暗都变成了微幅提亮。结束这条对所有参考统一扣除整体偏移的做法。[事前协议及 EGM 复核](../../experimental/adaptive-reference-20261113/target-midlight-anchor-protocol.md) · [既有成片的亮度缺口](2026-12-01-clemons-render-selection-bound.md)

## 轻暖人像的明暗偏差减小，色度缺口仍在

在同位置中间亮度像素上用目标和正常 13 号原尺寸成片估计亮度差。整图只减一个 BT.709 Y′ 平移，复用成片自身色度及色域投影。在没有裁切时，这保留了成片内部各处的明暗差。暖调评分用 R−Y′ 和 B−Y′，等量平移在这两个值中抵消。实验另外生成了逐像素锁到目标原亮度的诊断臂，测量单凭修正亮度还能减少多少绝对误差。

| 目标／参考组 | 原 13 最坏开态明暗误差 | 整体平移 | 逐像素锁回目标 |
| --- | ---: | ---: | ---: |
| Gros／09 | 13.81 | 4.62 | 0.72 |
| Gros／10 | 21.60 | 4.37 | 0.63 |
| Linus／09 | 25.76 | 9.02 | 0.35 |
| Linus／10 | 42.50 | 10.10 | 0.36 |

单位为 RGB8 码值。逐像素锁回后，四组最坏开态 RGB 误差仍有 4.51–8.35。两种改法的暖调分项均为 12／50，四个目标与拍摄组均没有过联合门槛。原 13 已通过的暖色检查全部保留。整体平移下，Clemons 的参考换状态色度差未超原对应项 1 RGB8，部分未编辑成片相对目标的绝对偏差仍超出了允许退化。Mairi 的三处脸颊保持真实作者暖色方向，`R−B` 的中位变化与基线相同，归一线性红蓝变化幅度仍有下降。[Gros 原尺寸派生成片对照](../../outputs/adaptive-reference-20261113/target-midlight-anchor-a/clemons/gros-10.png) · [Linus 对照](../../outputs/adaptive-reference-20261113/target-midlight-anchor-a/clemons/linus-10.png)

## 有意明暗和风格的退化

- 真实作者压暗时，两张目标的整幅亮度中位开关差由 −8.43、−8.00 变为 +0.57、+1.00 RGB8。两个目标各自的校正量在参考切换后减少 8.44、9.29 RGB8。有意压暗被独立的逐图校正抵消，两张目标均无作者给定的跨图真值，以上是相对基线的风格响应。[原编辑记录](2026-12-01-portrait-author-tonal-edits.md) · [作者参考成片对照](../../outputs/adaptive-reference-20261113/target-midlight-anchor-a/author_tone/gros.png)
- 三张已知正确的 80% Film B 改后均未保持原门槛，最坏测区相对各自正确成片的误差为 12.0、11.0、11.0 RGB8。统一工作台 20 个组合无新增完整通过，新增通过 36 个分项，同时丢失 29 个已通过分项。
- 暗部提亮原 13 和候选都为 0／28 个有效明暗投影过线，候选还有 10 个测区与灯档组合的开态明暗误差增加超过 1 RGB8。合成对照中，同样有效范围内的等量 +12 RGB8 亮度编辑被完全抵消。[固定门槛与数值摘要](2026-12-02-target-midlight-anchor-evidence.json)

以上说明，轻暖参考的曝光漂移确实有一部分可以移回，但目标亮度完全已知也不能补齐缺少的暖色。下一步要验证能否在目标原图上生成正确的暖色变化，并保留合理的明暗变化。任何新的自动校正都需要能在普通两图上验证的额外依据。纯暖色和明确压暗的对照应同时保留。这轮算法只处理冻结 PNG，未接入软件、训练或进入独立图片和视频验收。

## 复现

两遍各 192 份产物逐字节一致，包含 183 张原尺寸调色或诊断 PNG、8 张并排图和一份报告。独立核验耗时约 74.69 秒，从全部 183 张 PNG 核对亮度平移、色域和登记人像的暖色、明暗读数。原工作台 4 项测试通过。完整成片和回执留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$a = "$base/target-midlight-anchor-replay-a"
$b = "$base/target-midlight-anchor-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_target_midlight_anchor.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_target_midlight_anchor.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_target_midlight_anchor.py $base $a $b
~~~
