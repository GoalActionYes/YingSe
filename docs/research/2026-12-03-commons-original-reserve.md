# 供独立评估的 30 张原片已封存

从上一轮冻结的 Wikimedia Commons 清单取回 **21 张人像、9 张室内照片**，共 103,922,959 字节。30 个文件的版权记录、字节数、原版本 SHA-1 和 EXIF 方向均可追溯。留本机供候选固定后检验。当前还需核实人物／场景关联、可测区域和参考—目标配对，按 **29 个临时来源组、0 组正式独立配对** 记录。 [已有来源预检](2026-12-03-commons-reserve-intake.md) · [事前协议](../../experimental/adaptive-reference-20261113/commons-original-reserve-protocol.md)

## 来源与格式检查

- 30 份主图 RGB8 指纹互不相同。与项目既有的 9,760 项开发索引以及本批文件互查，未发现达到原 6 比特阈值的预警。现有索引覆盖所列已用素材，无法凭结果排除所有跨时期重拍、重新取景或转码变体。 [既有指纹规则](2026-11-18-pst50-reserve-fingerprints.md)
- 19 张带 Commons P180 对象标签。有两张室内照片虽然拍摄日期不同，署名相同且对象标签重合，先保守放在同一来源组。这个标记不足以认定两张来自同一场拍摄。 [Commons 结构化数据说明](https://commons.wikimedia.org/wiki/Commons:Structured_data/Modeling/Depiction)
- 22 张被识别为单图 JPEG，8 张为带相同 HDRGainMap 标记的多图 JPEG。项目的普通图片解码路径能读取全部 30 张的 SDR 主图。Apple 描述的增益图记录了扩展动态范围时对亮度的逐位置调整。它可以提供比主图更多的高光信息；Adobe 的编辑器也能生成这样的附件，是否能区分拍摄和后期需要在独立开发材料上验证。这里只读取格式标记。 [Apple 对增益图的说明](https://developer.apple.com/documentation/appkit/applying-apple-hdr-effect-to-your-photos) · [Adobe 对增益图的说明](https://helpx.adobe.com/camera-raw/desktop/hdr-and-advanced-output/gain-map.html)

第一次并行取件遇到 HTTP 429，放慢速度顺序重试后全部收齐，逐件哈希与既有清单相符。正反两次核对的完整本机回执与公开摘要逐字节一致。另用现有程序的输入探测复核全部 30 张的主图尺寸、原件哈希和辅助图数量。未将这批照片上传、用于训练或生成候选图。 [摘要与回执哈希](2026-12-03-commons-original-reserve-evidence.json)

## 复现

用上一轮的两份 `source-candidates.json` 取各组代表，按其 `original` 下载并在本机存为 `originals/<pageid>.jpg`。按同一批页面 ID 调用 Commons `wbgetentities`，取 `props=claims` 的结果保存为 `structured-data.json`。如果对象标签有修订，分别保存新旧快照，不替换已有封存回执。使用既有 PST50 和训练来源指纹索引。 [Wikibase 查询说明](https://www.mediawiki.org/wiki/Wikibase/API#wbgetentities)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$stage="$base/commons-original-reserve-20261203"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_commons_original_reserve.py $base $stage "$stage/recheck"
~~~
