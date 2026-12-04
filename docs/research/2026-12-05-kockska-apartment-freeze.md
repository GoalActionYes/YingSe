# 冻结色彩反差参考与无人公寓白墙

原登记的空置公寓 JPEG 已取得。固定瑞典建筑 Joergenkock3 的原始版和增加饱和度、反差的修订版为这张公寓的参考。现有第五组技术预配，用于日后检查同一目标能否保住现场墙色，同时对参考中的色彩和反差变化作出响应。摄影署名与场景分开。本轮没有运行候选。 [事前范围](../../experimental/adaptive-reference-20261113/kockska-apartment-freeze-protocol.md) · [原件身份和测区证据](2026-12-05-kockska-apartment-freeze-evidence.json)

| 核验项 | 结果 |
| --- | --- |
| 空置公寓 | Punker1999 的 3264 × 2448 JPEG，2,168,822 字节，大小与公开 SHA-1 匹配。右侧白墙 41,400 个可测像素，中位 RGB 为 128／124／121。墙面可测区域避开窗框、插座和踢脚线。 [原件、说明与许可](https://commons.wikimedia.org/w/index.php?title=File:Empty_Apartment_Room_Window.jpg&oldid=1228962170) |
| 建筑参考 | Lars A 的同一张建筑照片、两个固定版本。复核长度、SHA-1、SHA-256 与解码像素指纹。原资格记录的色度代理 +14、反差代理 +19.04、暖色代理 +12，属于综合色彩变化。 [文件修订历史与许可](https://commons.wikimedia.org/wiki/File:Joergenkock3.jpg) · [已有轴验证](2026-12-05-point-wolfe-neutral-pair.md) |
| 排重 | 公寓与参考两版的最小指纹距离均为 24。与已登记开发数据、完整封存索引及前四组资料共 9,954 条记录比较，最小距离 14，超过预警线 6，未发现完全相同的字节或解码像素。此结论覆盖登记索引及当前指纹变换。 |

两张建筑参考来自同次拍摄，只计一组。公寓没有作者目标成片，不能据此定义精确的目标颜色或风格变化量。候选过开发门槛后，这组用于检查同图保持、未编辑参考额外墙色变化，以及换参考后窗外有色内容与整图反差的响应。资格预览只用于登记，没有对成片评分或依据模型选图。

技术预配现有 **5 组**，本次正式独立画质验收仍为 **0 组**。既有 30 对受控原件保持分组，原计划另一张走廊原件仍缺。两遍资格回执分别约 17.18 秒、16.65 秒，文件逐字节一致。用独立读取复核了三份图像哈希、矩形可测像素数与中位 RGB。编译检查通过。原件与资格预览留本机。 [30 对原件与分组](2026-12-05-sealed-global-control-plan.md)

## 复验

沿用[已有研究环境](2026-12-05-colour-density-ratio.md#复现与验证)。公寓路径下保留经 SHA-1 验证的原件。建筑参考及旧封存索引使用已固定的版本。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$p = "$b/kockska-apartment-freeze-20261205"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/verify_kockska_apartment_freeze.py" $b "$p/apartment.jpg" "$p/recheck-a.json"
& $py -X utf8 "$r/verify_kockska_apartment_freeze.py" $b "$p/apartment.jpg" "$p/recheck-b.json" --reverse
~~~
