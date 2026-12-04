# 冻结公开参考的暖色、饱和度和反差方向

本轮执行交付报告的素材准备阶段。判断公开修订能否给后续跨场景评估提供可靠、可复算的参考变化。先锁定来源和历史版本，再核对方向及近重复。本轮没有把新照片送进调色软件。

| 来源 | 核验结果 |
| --- | --- |
| Point Wolfe Bridge | 作者 The Cosmonaut 的两版原件均核验。匹配区域梯度相似度 0.9996，共同有效像素占比 99.07%。暖色代理中位数变化 +3，色度代理中位数变化 −5，均符合作者登记的方向，封存为一组参考来源。 [原始版本及条款](https://commons.wikimedia.org/wiki/File:Point_Wolfe_Bridge.jpg) |
| Joergenkock3 | 作者 Lars A 的两个指定版本尺寸相同，均早于之后的旋转裁切。首次取件遇到 HTTP 429，停止后续请求。升饱和及增反差仍待实际核对。 [原始版本及条款](https://commons.wikimedia.org/wiki/File:Joergenkock3.jpg) |
| ChuoTrainTokyo | 原件短边 418，低于 600 像素线。Commons 当前页面记录作者 Fg2 将作品释放至公共领域，早期上传记录标注 GFDL。作者字段带用户页前缀，源数据原样保留。 [原始版本及条款](https://commons.wikimedia.org/wiki/File:ChuoTrainTokyo.jpg) |
| NormanSchwarzkopf | 摄影作者 Russell Roederer，两个编辑版本上传者为 Hohum。编辑说明提到人脸压暗。美国军方摄影的美国公共领域标注与既有明确 CC 取件规则有差异。 [原始版本及条款](https://commons.wikimedia.org/wiki/File:NormanSchwarzkopf.jpg) |

桥图原件通过字节数、SHA-1、图片解码核对。与 9,760 个开发指纹、65 个既有封存指纹、前次取件的六张原件对比，未触发已登记近重复预警。两遍按正反顺序复核，数值摘要逐字节一致。未获取的两张建筑图和两个未达到取件要求的来源保留记录。照片原件留本机。

新增一组封存参考来源，后续可用来检查模型是否同时借到了偏暖和降饱和的变化，以及对目标肤色、浅墙的影响。它需要另行冻结内容无关的跨场景目标及允许变化，正式独立验收完成数仍为零。先用开发例证明候选画质有收益，再启用封存素材并组织真人评价。

## 复现

历史时刻、干预轴、测量范围及门槛见[取件规则](../../experimental/adaptive-reference-20261113/documented-edit-axes-intake-protocol.md)，原件 SHA-1、复核 SHA-256、版本及缺件结果见[数值回执](2026-12-05-documented-edit-axes-evidence.json)。需要前次取件及现有封存指纹等本机索引。留存的快照可直接做离线复核。

```powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$p = "$b/documented-edit-axes-20261205"
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_documented_edit_axes.py" freeze $p
# 首次取件时用 fetch。已有快照、原件和取件回执时，直接执行两遍 verify。
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_documented_edit_axes.py" verify $p --report "$p/evidence-forward.json"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_documented_edit_axes.py" verify $p --report "$p/evidence-reverse.json" --reverse
Get-FileHash "$p/evidence-forward.json", "$p/evidence-reverse.json"
```
