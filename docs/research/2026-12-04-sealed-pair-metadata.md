# 独立照片的来源与风格覆盖复核

2026-12-04。原来的 32 个预排配对具备可查的文件和许可。逐项补查后，仍有两类缺口影响正式验收。11 对涉及与其他配对共用的摄影署名。32 张参考的来源文字中，按事前登记的线索没有找到同时说明编辑和具体调色方向的样例。正式合格仍为 0 对。 [事前记录](../../experimental/adaptive-reference-20261113/sealed-pair-metadata-protocol.md) · [数值与指纹](2026-12-04-sealed-pair-metadata-evidence.json)

## 实际查到什么

| 项目 | 检查结果 | 对后续的影响 |
| --- | --- | --- |
| 拍摄来源 | 65 张共 55 个归一署名，64 张用于预排。已使用照片之间有 14 条同署名联系，涉及 11 个配对，均在 Commons 内。14 条登记拍摄日期分别不同，没有一对的参考和目标触发同源线索。 | 同署名只标为待核。不同日期提供了分辨线索，仍需确认是否为同一项目、场地和内容家族。 |
| 目标场景 | 22 个人像目标中，15 张的原页文字、标题或分类命中人像词。10 个室内目标均未命中所查的浅色表面或无人词。 | 室内分类只用于预排。白墙可测、无人、无需局部调整三个条件需要明确证据。 |
| 参考风格 | Flickr 24 张有标题或说明。Commons 41 张补得原页说明，SHA-1 全部与本机封存记录对应。32 张参考均未命中事前所查的明暗、冷暖、饱和度或编辑词。 | 继续用这批检验自然场景的计划需待独立资格环节。下一批优先补作者明确描述的明暗、饱和度、冷暖和全图调色参考，及明确描述无人和浅色区域的目标。 |

首轮 Flickr 的结构化图片节点只有媒体和许可，标题与说明保存在同一原页的展示字段。改用展示字段前，仍先确认结构化记录恰好指向一张所收 JPEG。Commons 旧收件只抓取了来源及许可字段，补查用 41 个公开页号只发一次查询，收到 20,508 字节，未请求图片。词表用于定位证据，主要覆盖英文词，可能漏掉同义词和其他语种。自然参考可以呈现有效风格，来源文字本身无法确认这点。 [Commons 文件元数据接口](https://www.mediawiki.org/wiki/API:Imageinfo)

## 继续使用的条件

原封存素材继续保留。正式独立验收待一个固定版本先通过开发门槛，再按原计划确认输入来源、测区和风格，并用真实评价核对。准备新增资料时，优先拿到明确的摄影或调色说明和可看见的目标测区，再去取图片。自动模型研究仍用已登记的开发照片，避免把本批材料用于判断训练方向。此次只有来源和覆盖核验，未进行调色、训练或自然评价。 [原验收标准](2026-11-13-adaptive-reference-start.md#验收与推进门槛) · [研发方向与现有开发材料](2026-12-02-cross-scene-portrait-direction.md)

## 复验

保留原 Commons 和 Flickr 封存清单、Flickr 原页、Commons 的新增 `sealed-pair-commons-descriptions-20261204/{snapshot,summary}.json` 和各自的文件校验回执。Commons 新回执来自 `action=query`、`prop=imageinfo`、`iiprop=sha1|extmetadata`、`iiextmetadatafilter=ImageDescription|DateTimeOriginal` 的单次请求。复验完全离线，从仓库根目录执行。两遍的公开摘要和本机逐项记录逐字节一致。逐项记录、原页和照片留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/audit_sealed_pair_metadata.py'
$seed = 'docs/research/2026-12-04-flickr-sealed-source-evidence.json'
& .tools/adaptive-env/Scripts/python.exe $driver $base $seed "$base/sealed-pair-metadata-recheck-a"
& .tools/adaptive-env/Scripts/python.exe $driver $base $seed "$base/sealed-pair-metadata-recheck-b" --reverse
~~~
