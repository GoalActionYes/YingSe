# 参考颜色非常接近时，真实局部操作可能要求不同成片

在十七个真实拍摄状态上比较关闭、草叶和雪地三态。每种参考分别检查原尺寸和长边 512，再按未压缩 RGB8、JPEG 85 和 JPEG 70 解码。306 次完整比较中，没有找到两种状态本身拥有完全相同的像素。沿用先前每通道至多 2 RGB8 的误差范围后，三个参考对允许一张共同的输入，跨内容的 45 个目标检查有 18 个出现局部风格冲突。这个结果给出已知作者操作在参考里很弱时的条件边界。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-reference-identifiability-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/equalizer-reference-identifiability-20261205-a/compare.png)

本轮使用此前已有开发素材和两项真实作者的色彩均衡器设置。不同内容组之间才比较目标。两个目标答案分别忠实执行两种对应操作，保持 80% 强度。它们描述的是「沿用参考作者的实际操作」这个明确任务。用户也可能只希望借用参考里可见的感觉，在正式自然度评估中仍需单独评价。 [原生对照与来源](2026-12-05-equalizer-crossed-capture.md) · [MIT 实拍来源](https://projects.csail.mit.edu/illumination/) · [编辑模块说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/color-equalizer/)

| 输入资格 | 比较次数 | 结果 |
| --- | --- | --- |
| 原尺寸或 512 的 RGB8 完全相同 | 102 | 0 对 |
| JPEG 85 或 70 解码后完全相同 | 204 | 0 对 |
| 允许每通道至多 2 RGB8 的共同中点 | 102 个未压缩参考比较 | 3 对，均为缩到 512 后的关闭／雪地 |
| 可共用中点的参考对与异场景目标 | 45 | 18 个在风格影响区冲突。整图、近中性、脸颊或浅色等既有区域无超过 6 的冲突。 |

三个有界参考来自 MIT 客厅环境光、SyncLight 房间 35 环境光和房间 37 环境光。最强例为客厅环境光作为参考、复印室单灯作目标。两张原参考平均只差 0.108 RGB8，任一通道最大差 2。共同中点距每张参考均至多 1 RGB8。目标中有 1,628 个应改色像素，两种答案在该区平均相差 **13.23 RGB8**。根据三角不等式，共用任意一张成片，至少一侧的平均误差会达到 **6.61 RGB8**，高于预设 3 RGB8。目标的整图、近中性与浅色平均差均在 0.26 RGB8 以内。

将这张共同参考实际输入 13 号，只生成一张同目标成片。它在风格区与两个答案分别相差 30.61 和 18.33 RGB8，整图均约 28.6 RGB8。由此可见，局部编辑有输入不确定性的情况下，现有软件仍有很大的整体保色改善空间。有界中点是明确构造的压力输入。两张原参考及测试过的普通 JPEG 解码结果仍有像素差异，实验没有证明这些原输入理论上不可辨。 [数值、答案及输出哈希](2026-12-05-equalizer-reference-identifiability-evidence.json)

保留这组对照同时检查两件事。可靠得到操作时，应达到对应的局部变化；证据不足时，应避免把参考里本来不明确的局部改动扩散到墙面和其他大区域。正式目标仍需普通参考图片、独立验证与真实自然评价，在本次实验中未打开独立素材。未接入新算法。

## 本机复现

正反序分别用时 14.73 和 11.98 秒。完整参考筛选、报告和 7 张相关 PNG 逐份同哈希。另复算全部 306 项参考比较、177 项目标区域差，以及实际成片与两个答案的误差。4 项既有工作台回归通过。颜色数据、共同参考、完整成片和服务日志留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_equalizer_reference_identifiability.py" $b "$b/equalizer-reference-identifiability-repro-a"
& $py -X utf8 "$r/probe_equalizer_reference_identifiability.py" $b "$b/equalizer-reference-identifiability-repro-b" --reverse
~~~

先按[此前本机复现说明](2026-12-05-equalizer-embedded-delta.md#复现与复核)配置现有 Python 路径。运行使用既有 13 号权重，无需重新调用 darktable。
