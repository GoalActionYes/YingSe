# 参考纹理加权缩小了裁切差异，未解决脸颊压暗

在参考亮度统计里提高局部结构的权重，两个目标对参考取景的敏感性都下降。完整参考的浅幕稍亮，双颊却略暗。裁切参考原本能明显缓解浅幕压暗，加权后这项收益变小。两组人像和两组原生对比度调整均未通过旧门槛，本规则到此收尾。 [人像与裁切成片](../../outputs/adaptive-reference-20261113/reference-texture-luma-weight-20261207-cpu-a/cave-comparison.png) · [原生对比度对照图](../../outputs/adaptive-reference-20261113/reference-texture-luma-weight-20261207-cpu-a/author-comparison.png)

## 这次改变了什么

白光参考在未加暖时也会把两张目标压暗。此前只排除黑角或降低暗部色度贡献未能同时复现应有风格。本轮改用参考里的局部亮度变化幅度提高相关像素的 Y′ 统计权重，保留 13 号原有的 Cb、Cr 计数、目标输入和 80% 强度处理。完整构图及仅移去上方 216 行的构图使用同一张参考，参数和测区预先固定。胶片、生成数据和封存对照未用于调参。 [事前协议](../../experimental/adaptive-reference-20261113/reference-texture-luma-weight-protocol.md) · [CAVE 暖光和真人来源](2026-12-07-cave-face-print-matched-light.md)

## 实际结果

| 白光参考的区域或读数 | 旧 13 号 | 加权 |
| --- | ---: | ---: |
| 第一组目标左颊，亮度偏差 | 45.21 | 45.67 |
| 第一组目标左浅幕，亮度偏差 | 74.29 | 71.78 |
| 第二组目标左颊，亮度偏差 | 22.43 | 22.72 |
| 第二组目标左浅幕，亮度偏差 | 53.09 | 50.09 |
| 第一组，完整参考与裁切参考的整图差 | 7.66 | 6.05 |
| 第二组，完整参考与裁切参考的整图差 | 10.57 | 8.01 |

单位均为 RGB8。浅幕的第一组偏差仍超过 70，第二组仍超过 50。按原口径重算，裁切单独使用时，第二组左浅幕的亮度偏差由完整基线的 53.09 降至 36.11，加权后反而回到 37.34。两种构图的成片变接近，一部分是因为裁切原有的亮度收益变小。数字暖调传到四个脸颊的幅度为 38.9%–57.3%，仍低于 75%。 [逐区数据和成片身份](2026-12-07-reference-texture-luma-weight-evidence.json)

原生 RawTherapee 对比度对照中，近景目标的脸部对比度响应由 30.6% 提升至 52.0%，但开启态的绝对误差由 18.69 增至 19.36 RGB8。婚礼合照的浅墙误差由 37.57 变为 37.78。两组原生方向仍未达标，说明某个测区的响应改善不能单独决定是否接入。 [相同原生对比度与目标](2026-12-07-native-contrast-pivot.md)

## 复验

全构图的 CAVE 旧臂逐像素复现前一轮实际软件 PNG，RawTherapee 开态旧臂也逐像素复现已有成片。初次合成控制对浮点局部方差用了严格等号，发现约 0.00000010 的误差后按固定精度核对。GPU 加权累积的两次输出存在细微的浮点差异，所以最后用 CPU 以固定顺序累计同样的权重，再走原 GPU 渲染。两遍分别为 7.61 和 7.70 秒，34 张 PNG 及回执逐字节一致。另从落盘图复算脸颊、浅幕、裁切差和作者开关幅度。恒定图逐像素回到旧成片，同图保持原色。原片、权重及完整生成图留本机。

此规则没有接入课程候选。所用素材均为已使用的开发素材；这一组画面不代替正式自然评价、视频测试或最终画质验收。

沿用[同一光谱比较的本机研究依赖](2026-12-07-cave-face-print-matched-light.md#复验与范围)及两份已有冻结回执，从项目根运行，以新目录保存结果。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_reference_texture_luma_weight.py" $b "$b/reference-texture-luma-$stamp-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_reference_texture_luma_weight.py" $b "$b/reference-texture-luma-$stamp-b" --reverse
~~~
