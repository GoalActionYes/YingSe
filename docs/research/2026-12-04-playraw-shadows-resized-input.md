# 缩小照片后的暗部和高光重放

同一套已知设置用于两张长边 1024 的 PNG，按尺寸换算暗部和高光半径以后，两张都通过原有开发门槛，直接沿用原半径的两张均未通过。转存成 JPEG 后，换算半径仍保住了预期调整量，但两张的关闭状态都超出原保色门槛。 [事前协议](../../experimental/adaptive-reference-20261113/playraw-shadows-resized-input-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/playraw-shadows-resized-20261204-c/compare.png)

从上一轮锁定的原尺寸 8 位 sRGB 输入生成 PNG 和带同一 ICC 的 85 品质 4:2:0 JPEG。RawTherapee 5.13 全程沿用同一开关、暗部和高光强度、色彩管理及 80% 混合。婚礼和山坡人像的原半径均为 40，缩图换算为 7 和 8。预期仍是 RAW 上先调色、再缩到 1024 的冻结结果。 [原尺寸实测](2026-12-04-playraw-shadows-display-input.md) · [RawTherapee 半径说明](https://rawpedia.pixls.us/shadows--highlights/#radius)

| 开发照片 | 输入 | 关闭态最高测区误差 | 原半径最高成片测区误差 | 换算半径最高成片测区误差 | 换算半径完整通过 |
| --- | --- | ---: | ---: | ---: | --- |
| 婚礼合照 | PNG | 0.039 | 3.920 | 0.296 | 通过 |
| 山坡人像 | PNG | 0.041 | 4.616 | 0.259 | 通过 |
| 婚礼合照 | JPEG | 2.387 | 3.826 | 2.421 | 未通过关闭态 |
| 山坡人像 | JPEG | 4.617 | 5.053 | 4.541 | 未通过关闭态与成片 |

误差是各登记区域平均绝对 RGB8 误差中的最高值。婚礼 PNG 的浅墙压暗幅度由预期的 50% 回到 101%，墙面误差由 3.920 降到 0.296。山坡 PNG 的脸部提亮幅度由 64% 回到 94%，误差由 4.616 降到 0.198。换算后的两个 JPEG 若扣除各自关闭态偏差，最高测区误差分别为 0.300 和 0.277、调整幅度也过线。这说明本例的压缩底色和调色引入的变化需要分别测量。表中的完整结论仍采用原门槛。

由此保留按尺寸换算半径作为这项已知调整的低分辨率开发对照，结束对这两张图的半径试验。后续做普通双图时，识别参考有没有这项编辑、参数应该是多少，仍需用真实输入另行验证。不同尺寸、压缩质量、编辑类型和视频均未覆盖。

## 复核和复现

按正序及倒序运行。图板、数值和用于评分或显示的标准输入与输出共 26 份文件逐字节相同。重新解码成片，独立复算 110 条区域误差和幅度，核对全部通过标志。原片和成片留存本机。 [数值与哈希](2026-12-04-playraw-shadows-resized-input-evidence.json)

沿用[前序本机环境](2026-12-04-playraw-neighborhood-tone-readout.md#复核与复现)，从仓库根执行，每遍使用新的输出目录。

```powershell
$base='outputs/adaptive-reference-20261113'
$driver='experimental/adaptive-reference-20261113/probe_playraw_shadows_resized_input.py'
$rawCli=Get-ChildItem "$base/rawtherapee-sky-pair-v1/runtime" -Filter rawtherapee-cli.exe -Recurse | Select-Object -First 1 -ExpandProperty FullName
& .tools/adaptive-env/Scripts/python.exe $driver $base $rawCli "$base/playraw-shadows-resized-repro" --reverse
```
