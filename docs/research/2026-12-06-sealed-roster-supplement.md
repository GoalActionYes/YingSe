# 纳入两对独立控制，登记达到 30 个内容组

合并独立画质清单后，37 对技术预配对应 **30 个保守内容组**。这次新增一对无人白墙和一对室外人像，固定沿用现有降饱和、偏冷操作。原 35 对和 28 个内容组逐项保留。正式独立评价目前为 **0 组**。 [原分组](2026-12-05-sealed-roster-coverage.md) · [事前协议和来源替换记录](../../experimental/adaptive-reference-20261113/sealed-roster-supplement-protocol.md) · [来源与复核数值](2026-12-06-sealed-roster-supplement-evidence.json)

| 固定用例 | 观察范围 | 可核对的来源 |
| --- | --- | --- |
| 空置公寓接收花园的降饱和参考 | 左右白墙共 50,275 个有效像素。未施加本次操作的花园参考用于检查背景物体色是否染到墙上，有意降饱和时按已知全图操作检验响应。 | [空置公寓](https://commons.wikimedia.org/w/index.php?title=File:Empty_apartment_room_with_corner_windows.jpg&oldid=1228966888) · [花园](https://commons.wikimedia.org/w/index.php?title=File:GardenFlowers.jpg&oldid=1267381464) |
| 室外人像接收陶器市场的偏冷参考 | 两侧脸颊共 2,208 个有效像素，避开眼镜、帽檐和唇部。检查未施加本次操作的参考是否误染肤色，以及有意偏冷时能否按固定方向和幅度变化。 | [人像](https://commons.wikimedia.org/w/index.php?title=File:Wikipedian,_Self_portrait_photography.jpg&oldid=965782047) · [陶器市场](https://commons.wikimedia.org/w/index.php?title=File:Se_Pottery_Market.jpg&oldid=1278722128) |

两项同图保持检查分别随本组。测区用于离线评分，产品推理仍使用普通目标与参考。这两对提供已知操作下的方向与幅度，真实作者编辑、自然度、人物环境协调、明显失败和视频仍分别按原要求评估。

初选商店参考为带 HDR 增益图的双帧 MPO。按单帧 SDR 的检查排除，另固定普通陶器市场 JPEG，目标和操作保持。四份原件实际下载 4,949,218 字节，高于最初只需三份时的 4 MB 预算。四份都与公开 SHA-1 和长度一致。每张对现有开发和封存索引 9,959 项排重，最小感知指纹距离为 12–16，均高于 6 的预警线。新增来源的已登记摄影署名无重叠。此结论覆盖当前索引与已核查来源。

## 复验

原合并清单脚本已修复末尾的字面转义字符。正序和逆序均恢复此前归档的清单与摘要哈希。新增登记和摘要也各跑两遍，逐字节一致。另独立核对四份原件哈希、旧组逐项不变、四处测区读数，以及两项操作在合成颜色上的方向。原图、区域资格预览及完整清单留本机。本轮没有生成封存组的目标答案、运行任一算法成片或向评审展示素材。

沿用[普通双图评分环境](2026-12-06-dgpst-self-calibrated-color.md#执行时间与复现)的 `$b`、`$r` 和 `PYTHONPATH`。新素材核验使用已有视觉研究解释器。每次指定新的输出目录。

~~~powershell
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/audit_sealed_roster_coverage.py" $b "$b/sealed-roster-repair-recheck"
& '.tools/vision-advisor-env/Scripts/python.exe' -X utf8 "$r/verify_sealed_roster_supplement.py" $b "$b/sealed-roster-supplement-recheck-a"
& '.tools/vision-advisor-env/Scripts/python.exe' -X utf8 "$r/verify_sealed_roster_supplement.py" $b "$b/sealed-roster-supplement-recheck-b" --reverse
~~~

候选通过开发门槛并冻结后，再用本机合并清单执行独立比较。 [完整验收要求](2026-11-13-adaptive-reference-start.md#验收与推进门槛)
