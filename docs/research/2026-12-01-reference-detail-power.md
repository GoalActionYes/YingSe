# 参考图的高频能量读数未能稳定区分实拍状态与有意加暖

预先固定的蓝绿高频能量比在两个拍摄档案都未得到合格的区分阈值。在同一拍摄状态内，未转存的 PNG 暖调先后完全正确，JPEG 转存后有部分反向。相同平坦区域的普通蓝绿色比在这批图上更稳定，但按现有规则仍漏过部分未编辑参考，未达到全部门槛。本轮结束该高频读数，未修改软件或出新的调色成片。[事前协议及 EGM 复核](../../experimental/adaptive-reference-20261113/reference-detail-power-protocol.md)

## 转存足以令有意暖调的读数反向

Clemons 保留两位人物的十个实拍状态，同一状态开关一个固定蓝通道增益。Gros 保留两档真实拍摄及同款 `golden-hour` 开关。每张参考按原尺寸读平坦的 2×2 小块，在同一批小块上比较高频能量比与普通蓝绿色比。对照读数只使用一张参考图。校准时将整个拍摄档案留出，重新用另一档案的 PNG 定阈值。用于拟合与测试的两档案都已用于开发。另以 Mairi 的一组真实显影检查方向。 [Clemons 拍摄与编辑身份](2026-12-01-clemons-frontal-warmth.md) · [Gros 固定配方成片](2026-11-30-partial-palette-transport.md) · [Mairi 作者编辑](2026-12-01-portrait-white-balance-choice.md)

| 来源 | 高频读数在 PNG 上的开关方向 | JPEG 92／4:4:4 | JPEG 70／4:2:0 |
| --- | ---: | ---: | ---: |
| Clemons 十个实拍状态 | 10／10 | 7／10 | 7／10 |
| Gros 两个实拍状态 | 2／2 | 0／2 | 2／2 |
| Mairi 一个真实作者开关 | 1／1 | 1／1 | 1／1 |

方向只表示固定场景下暖版分数更高。Gros 两个状态的开关差在 PNG 是 +0.101、+0.022，JPEG 92 转存后变为 −0.400、−0.090。三种编码共有 78 个状态读数，全都有足够有效块和正的蓝绿高频能量。在各图上有效块约占完整小块的 7.9%–81.6%。方向失败发生在已有读数时。两档 JPEG 同时改变了质量和色度抽样，无法用这里的结果归因到单一编码参数。

## 跨档案阈值没有过线

选最平衡的高频阈值时，Clemons 校准集正确检出 7／10 暖版、正确拒绝 9／10 未编辑版。Gros 为 1／2 和 2／2。两组各有一类低于 75%，因此没有一个可带到留出档案的高频阈值。表中的配对方向可以单独复算，不是分类准确率。

普通蓝绿色比在训练档案均取得有效阈值，留出 Gros 的检出和拒绝分别为 2／2 和 2／2，留出 Clemons 为 10／10 和 7／10，三种编码计数相同。它在这批较小的开发样本上更稳定，仍错把三张 Clemons 未编辑参考判为有意暖调。这里比较的是同选块的参考单图读数，无法由此评价既有的双图整体色差算法。合成浮点块也证实，两种读数在同一理想统一通道增益下有相同的偏移。Mairi 的三档通过来自同一作者对，只能说明这一对的方向保留。[逐折计数、开关差和哈希](2026-12-01-reference-detail-power-evidence.json)

停止将这项高频能量作为产品暖调线索，保留普通蓝绿色比作低成本比较。接续若有其他普通图像线索，优先在参考蓝绿色比接近、但实拍或编辑来源已知的成组图上验证新增信息，再看是否值得出实际成片。现有留出的开发来源已使用，正式独立验收继续封存。

## 复现

两遍耗时约 4.50 和 4.37 秒，报告逐字节一致。独立核验约 4.26 秒，重读 26 张参考、复算 78 个像素和编码回执及全部留出计数。使用 NumPy 2.5.4、Pillow 13.0.0 和 JPEG 库 8.0。参考、转存与完整行记录留本机，无训练或真人评价。以下命令在原仓库根目录运行，报告路径须未存在。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$base = 'outputs/adaptive-reference-20261113'
$out = New-Item -ItemType Directory -Path "$base/reference-detail-power-replay"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_detail_power.py $base "$($out.FullName)/run-a.json"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_detail_power.py $base "$($out.FullName)/run-b.json"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_detail_power.py $base "$($out.FullName)/run-a.json" "$($out.FullName)/run-b.json"
~~~
