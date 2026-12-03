# 独立评估封存库扩到 32 个待核配对

原来有 37 张 Commons 原片和 18 个待核配对。此次从 Flickr 核验 24 张发布版 JPEG，从 Commons 续取 4 张原片。复核后合计 65 张照片、64 个临时来源组，预排 32 对，其中 22 个人像目标、10 个室内目标。该规模达到原计划的候选数量，正式确认仍为 0 对。后续需逐对核清拍摄家族、实际可测的肤色或浅色表面，以及参考中可核实的风格。所有新照片继续封存。 [事前协议](../../experimental/adaptive-reference-20261113/flickr-sealed-source-protocol.md) · [原评估要求](2026-12-03-portrait-delivery-handoff.md#到产品升级还需要哪些验收)

| 来源 | 本次新增封存 | 待核配对 | 人像／室内目标 |
| --- | ---: | ---: | ---: |
| Commons | 4 张原片 | 20 | 14／6 |
| Flickr | 24 张发布 JPEG | 12 | 8／4 |
| 合计 | 28 张 | 32 | 22／10 |

## 源文件与许可核验

Openverse 的 8 个成功目录响应共有 108 条索引记录，另外两个查询未取得结果。按尺寸、摄影来源与重复署名初筛后，检查 44 个 Flickr 原页。37 个原页同时提供指向对应 JPEG 的地址与可验证的开放许可，四个没有相符的开放许可，三个返回 404。其中，索引标为 CC0 时，原页的 Public Domain Mark 不按 CC0 接收。按摄影账户和原页署名各保留最多一张，取回 26 张 JPEG 共 4,905,441 字节。两张在文件身份或解码尺寸检查中未通过，保留排除记录。通过的 24 张各有独立的署名和许可回执。 [Openverse 接口](https://api.openverse.org/v1/) · [Flickr 许可说明](https://www.flickrhelp.com/hc/en-us/articles/40048459562388-Copyright-Licenses-on-Flickr)

Commons 沿用冻结的 39 份原片清单。此前这批已取 7 张，此次增至 11 张。新增四张共 14,530,863 字节，按原文件尺寸及 SHA-1 核验，计入总计 41 张 Commons 原片。收到新的 HTTP 429 后停止继续取件，剩余 28 份仍在原清单。 [前次续取与停发逻辑](2026-12-04-commons-sealed-pairs.md#续取新增三张原片)

## 两库交叉复核

同一照片及不同裁切的重复风险沿用精确源号、解码哈希和感知指纹查验。与 9,760 项已登记开发指纹对照，本次封存照片未触发预警。Flickr 与先前 37 张 Commons 作比较，另补核与这次四张 Commons 新片的 96 项跨库指纹检查，未触发预警。按现有分组，参考与目标使用 64 个不同临时来源组。索引与局部指纹不能穷尽同次拍摄、同主体或同一地点，当前清单按待核状态保留。

两库各正反复算一次，摘要和内部配对清单均逐文件一致。另复读 Flickr 41 份原页、26 个实际媒体回执，独立核对文件与许可对应关系，复核四张 Commons 原片，以及配对角色排重。初始脚本有两处正则将版本与扩展名的点当作通配符。定稿改为字面点，用冻结目录重做筛选和原页核验，候选与判定均一致。未进行调色推理、自然评价或模型选型。 [数值和本机回执哈希](2026-12-04-flickr-sealed-source-evidence.json)

## 复现

从仓库根目录沿用[封存库环境](2026-12-04-commons-sealed-pairs.md#复现本机回执)。使用本机已冻结的索引、原页和照片，给两次复核指定新的输出目录。与最新 Commons 的交叉检查用同一指纹距离阈值，另核对署名和角色间的唯一性。素材、网页快照及逐项清单留本机。

~~~powershell
$pool="$base/flickr-sealed-source-20261204-a"
$script="$exp/prepare_flickr_sealed_source.py"
& $py $script audit $base $pool "$pool/recheck-a"
& $py $script audit $base $pool "$pool/recheck-b" --reverse
~~~
