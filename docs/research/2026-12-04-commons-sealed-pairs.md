# 独立画质评估的封存原片与候选配对

本轮新增核验 4 张原片。与上一批合计封存 34 张，分为 33 个临时来源组，排出 **16 对待核实的参考和目标**，含 11 个人像目标和 5 个室内目标。参考与目标两侧的 32 个临时来源组各只使用一次。正式通过来源和测区核验的配对仍为 0 组。 [上一批原件](2026-12-03-commons-original-reserve.md) · [本轮协议](../../experimental/adaptive-reference-20261113/commons-sealed-pairs-protocol.md) · [证据摘要](2026-12-04-commons-sealed-pairs-evidence.json)

## 原件与排查结果

- 冻结的 Commons 分类和标题查询共返回 707 条目录记录，含同一文件的重复记录。按日期、署名、明确的许可、尺寸和已知开发来源筛选后，有 115 个初筛文件。按原件 SHA-1、归一标题和同署名同月合组，保留代表并排除已用来源，选出 39 个待取件组，含 27 个人像、10 个带室内分类或标题线索、2 个一般来源。声明体积共 142,304,195 字节。花园分类另有 1 次查询限流。逐文件的署名、许可和来源记录留在本机冻结清单。 [MediaWiki 图像信息接口](https://www.mediawiki.org/wiki/API:Imageinfo) · [Commons 文件重用说明](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)
- 实际下载的 4 份共 4,794,422 字节。原版本 SHA-1、字节数、EXIF 显示方向和解码尺寸均通过核对。与已登记的 9,760 项开发指纹以及原封存库互查，4 张新原片未触发近重复预警。已有索引及临时分组的覆盖有限，仍需核对同一次拍摄、同一主体或场地的其他照片。
- 35 份因 Commons HTTP 429 暂缺。首轮回执已保留。取件脚本随后增加限流处理，第一次收到 429 即停发该批次的新原件请求，仍核验已有本机文件。模拟 429 检查验证了请求只发一次、未取件标为暂缓、缓存文件照常入回执。取得原件用于核验原始版本，未擅自把缩略图计入原件数量。
- 固定目录重跑一次选件，入选文件和数值逐项一致。按正序和倒序复核本机收件，完整配对清单和摘要均逐字节一致。另检查了角色间无文件或临时来源组复用。此次只有标记、解码及指纹计算，推理、训练、选型和自然评价均未开展。

## 配对的用途和剩余工作

候选清单预留给后续固定版本的独立比较。室内分类和标题只提供寻找浅色区域的线索。正式配对仍须确认参考的有效风格、目标的可测肤色或中性色、相关拍摄家族及文件适用性。继续沿用至少 30 组正式独立配对、原有画质和退化门槛、真人自然评价及视频要求。现阶段的 16 对先存本机，待原件下载服务恢复后可按原清单续取缺件。素材补齐可与开发集的下一轮真实成片验证并行，封存素材仍留给独立评价。 [交付与完整验收缺口](2026-12-03-portrait-delivery-handoff.md)

## 续取新增三张原片

2026-12-04 续取原清单。默认连接超时，同一原片地址使用本机已有代理后返回 HTTP 200。切换连接时另存原清单和回执，本次取得三张缺件，共 5,758,626 字节。服务再次返回 HTTP 429 后，余下 31 件按既有逻辑暂缓，目前共有 32 份待取。

封存原片由 34 增至 37 张，36 个临时来源组。预排配对由 16 增至 18 对，包括 12 个人像目标、6 个室内目标。所有参考和目标使用不同临时来源组。两遍核验的配对和摘要逐文件一致。另独立核对七张本批原片的清单字节数、SHA-1、SHA-256 和解码，并复算配对来源排重。与 9,760 项既有开发指纹无新增命中。正式确认的配对仍为零，需核查拍摄家族、可测区域和有效风格。该批未进入推理或选型。 [续取摘要](2026-12-04-commons-sealed-pairs-resume-evidence.json)

独立回执位于本机 `outputs/adaptive-reference-20261113/commons-sealed-pairs-extension-registry-20261204`。复核沿用下方命令替换 `$pool`，输出另建目录。续取原件时，仅当原服务允许后，用原清单和已核验原件建立新副本，将已配置的代理传入现有取件脚本的 `YINGSE_COMMONS_PROXY`。

## 复现本机回执

冻结输入在 `outputs/adaptive-reference-20261113`。第二批目录为 `commons-sealed-pairs-extended-20261204`，原件和下载回执位于 `commons-sealed-pairs-extended-pool-20261204`。公开摘要只记录合计与哈希。实时目录会随 Commons 更新，精确复核使用冻结输入。后续续取时先另存本次 `downloads.json`，避免覆盖已登记的回执。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$exp='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$exp;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$pool="$base/commons-sealed-pairs-extended-pool-20261204"
$py='.tools/adaptive-env/Scripts/python.exe'
& $py "$exp/prepare_commons_sealed_pairs.py" audit $base $pool "$base/commons-sealed-pairs-recheck-a"
& $py "$exp/prepare_commons_sealed_pairs.py" audit $base $pool "$base/commons-sealed-pairs-recheck-b" --reverse
~~~
