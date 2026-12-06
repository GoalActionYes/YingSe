# PNG 中的橙色编辑痕迹在 JPEG 上不能复用

上一轮给出参考调色前后的图片，映色能准确重放橙色饱和度的增浓和减淡。本轮去掉前图，只看参考成片的颜色码值。完整枚举原生控件对 16,777,216 种 RGB8 颜色的作用，比较每个颜色收到多少个输入，以及只统计该色能否生成的对照。实际成片只读取目标图和一个参考状态，预期图与区域在落盘后用于评分。 [事前协议](../../experimental/adaptive-reference-20261113/hue-saturation-code-density-protocol.md) · [已知参考前后的重放](2026-12-06-paired-hue-saturation.md)

## 成片结果

| 参考编码与判定依据 | 未编辑正确回原图 | 正确识别增浓 | 正确识别减淡 | 四组明显肤色两向均通过 | 六个配对完整通过 |
| --- | ---: | ---: | ---: | ---: | ---: |
| PNG，仅看可达颜色 | 3／3 | 3／3 | 0／3 | 0／4 | 2／6 |
| PNG，统计输入数 | 3／3 | 3／3 | 1／3 | 1／4 | 3／6 |
| JPEG 95，仅看可达颜色 | 3／3 | 0／3 | 0／3 | 0／4 | 2／6 |
| JPEG 95，统计输入数 | 3／3 | 0／3 | 0／3 | 0／4 | 2／6 |

分数按每个 4×4×4 颜色块内的平均对数似然比较，准入线是 0.10。立柱旁参考的增浓 PNG 为 0.520，编码为色度不抽样的 JPEG 95 再解码后为 −0.473。暗场参考的减淡从 0.133 降到 −0.064。两种编码都来自同一组像素，调色控件的方向和力度已知。足以通过准入线的频率差异只能在部分无损参考中观察到。 [可复看 PNG 成片](../../outputs/adaptive-reference-20261113/hue-saturation-code-density-20261206-a/compare-png.png) · [JPEG 参考成片](../../outputs/adaptive-reference-20261113/hue-saturation-code-density-20261206-a/compare-jpeg95.png)

唯一两向正确且有可测脸部变化的配对，以暗场照片为参考调立柱旁人像。PNG 成片从原图正确增加或减少约 8.09 RGB8 的脸部颜色变化，JPEG 两向都保持原图。JPEG 完整通过的两组均来自白砖墙目标，预期脸部变化不到 1 RGB8。暗场目标的浅色区仍只有 22 像素，继续记缺测。作者编辑中的 Gold 200 两组和 REPID 两组均无误触，JPEG 同样无误触，正例漏判仍使本轮不合格。

停止用固定的相邻颜色码值频率判定普通参考的饱和度操作。它比仅看可达颜色多恢复一个无损参考的减淡，但高质量 JPEG 已足以移除这一可用信号。当前准确性结论覆盖固定的橙色饱和度 ±50 与这些已使用的样本。普通双图跨场景调色和正式画质验收仍需有效候选。 [精简数值与复核](2026-12-06-hue-saturation-code-density-evidence.json)

## 重跑

从项目根目录按[上一轮的环境设置](2026-12-06-paired-hue-saturation.md#复现)运行。实验参考成片和完整比较图只在本机。

两轮正序与反序用时 110.94 秒、113.97 秒。两份数值记录一致，72 张成片和两张对照图逐张哈希一致。另从落盘图复算 72 项分支像素及肤色分数，4 项既有工作台测试通过。

~~~powershell
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_hue_saturation_code_density.py" $base "$base/hue-saturation-code-density-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
