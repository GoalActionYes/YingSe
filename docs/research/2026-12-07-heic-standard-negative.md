# 把「标准」HEIC 的缩略图当成编辑前图会误调色

上一轮 iPhone 16 Pro Max 原件的主图 EXIF 记录为「标准」。把同画面缩略图当成编辑前图，拟合它到主图的明暗差，并重放到两张真人照片，两种读法均引入明显误差。近景脸部平均改变 41.58 或 74.40 RGB8，合照浅墙则因读法不同而一亮一暗。 [实际并排图](../../outputs/adaptive-reference-20261113/heic-standard-negative-20261207-124448-a/comparison.png)

## 原件和对照

沿主图的 EXIF 关联找到 Apple MakerNote 的 `0x0054`。实际记录为索引 1、色调 0、颜色 0、强度 1，与独立实拍记录的「标准」一致。照片仍经过相机的默认显影；本轮只检查有没有把默认显影或编码差当成额外的拍摄风格。 [事前协议](../../experimental/adaptive-reference-20261113/heic-standard-negative-protocol.md) · [原件与几何核对](2026-12-07-ordinary-heic-style.md) · [Apple MakerNote 目录定义](https://github.com/exiftool/exiftool/blob/master/lib/Image/ExifTool/MakerNotes.pm) · [独立实拍风格编号](https://cassiespiral.com/reverse-engineering-apples-photographic-styles)

源图和缩略图均缩到 192 × 256。主图按原 ICC 转为 sRGB。对缺少独立颜色属性的缩略图，分别假定已编码的 Display P3 值、线性 Display P3 值，再转 sRGB。两种读法都沿用同一组 16 像素错格、明暗拟合与 80% 混合。读法是受控假设，实际缩略图显示颜色仍未知。已登记的两张目标原片和测区不变。用主图对自身拟合时，两张目标均逐像素保持。 [目标来源与测区](2026-12-07-native-contrast-pivot.md)

## 实际变化

| 目标与测区 | 假定显示编码 P3 | 假定线性 P3 |
| --- | ---: | ---: |
| 近景，脸部平均差 | 41.58 | 74.40 |
| 近景，灰发平均差 | 33.58 | 64.96 |
| 合照，脸部平均差 | 26.63 | 38.67 |
| 合照，浅墙平均差 | 52.66 | 43.24 |
| 合照，白礼服平均差 | 31.03 | 46.22 |

相对目标原片的平均差均为 RGB8。合照浅墙的亮度中位数变化分别为 +54.93、−45.93 RGB8。四份诊断成片都超过了每区 3 RGB8 的误迁移线。新增端点像素最多为 0.221%，只检查裁切会漏掉这些明显变化。 [全部测区和哈希](2026-12-07-heic-standard-negative-evidence.json)

同画面配准和风格字段齐备，仍不足以把缩略图到主图的差当成用户选择的调色。对这条输入方式停止直接拟合重放。若后续取得同一原件的苹果「标准」和有意调色两份原生成片，可用实测差验证文件参数能否解释实际编辑。现有课程版和正式画质评价未使用这份缩略图。

## 复现

沿用[原生对比度研究环境及目标输入](2026-12-07-native-contrast-pivot.md#复现)和已核对的 HEIC 解码目录。两遍分别用 2.66 和 2.62 秒，五份 PNG 和回执逐字节一致。从原始文件独立定位 109 字节风格记录，并从落盘图重算 44 项区域读数。原件与成片保留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$heic = "$b/ordinary-heic-style-20261207-source/IMG_0307.HEIC"
$decoded = "$b/ordinary-heic-style-20261207-123939-a"
$targetPath = "$b/native-contrast-pivot-20261207-122702-a"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_heic_standard_negative.py" $heic $decoded $targetPath "$b/heic-standard-repro-$stamp-a"
& $py -X utf8 "$r/probe_heic_standard_negative.py" $heic $decoded $targetPath "$b/heic-standard-repro-$stamp-b" --reverse
~~~
