# 新增三组有调色记录的独立参考身份

2026-12-04。锁定了三个拍摄来源的六张 JPEG 版本，分别覆盖冷暖、饱和度和提亮。服务器在第一份原件请求返回 HTTP 429。本轮共收到 **0 张图片**，后续五份按协议暂停。现有三组可按原件哈希续取，暂未纳入独立评估。 [事前取件协议](../../experimental/adaptive-reference-20261113/documented-reference-intake-protocol.md) · [版本、许可和哈希](2026-12-04-documented-reference-intake-evidence.json)

| 确定的来源 | 编辑记录 | 后续用途 |
| --- | --- | --- |
| Dobson Stream，摄影与编辑 Podzemnik | 摄影师先把画面调回偏冷的相机设定，后恢复较暖版本。按同一文件页的 2019-07-23 10:14:50 和 2019-07-25 01:06:36 UTC 修订锁定。 [文件历史](https://commons.wikimedia.org/wiki/File:Dobson_Stream_by_Wharfedale_hut_with_the_moon,_Mt_Oxford_area,_Canterbury,_New_Zealand.jpg) · [作者说明](https://commons.wikimedia.org/wiki/Commons:Featured_picture_candidates/Log/August_2019) | 比较改变参考冷暖时的响应，保留其他处理未知的边界。 |
| Don Mills Centre，摄影 Jerome C. Skeene，编辑 Hydrargyrum | 编辑提高饱和度，同时调整亮度、对比度和天空细部。 [编辑说明](https://commons.wikimedia.org/wiki/File:Don_Mills_Centre_04a.jpg) | 检查混合风格是否保留，明暗方向及全图一致性仍待测。 |
| Vauxhall 通道，摄影与编辑 PEPSI697 | 同一摄影师在上传记录注明提亮，锁定 2024-07-07 20:12:47 与 2024-07-08 16:29:54 UTC 版本。 [文件历史](https://commons.wikimedia.org/wiki/File:Vauxhall_tube_station_subway,_July_2024.jpg) | 检查目标的亮度变化是否符合预期，同时保留中性色。 |

塔吉克山景的原件页同时列出 CC BY 2.5 和 CC BY-SA 3.0。本轮接口默认的 CC BY 2.5 没有命中现有许可校验，暂缓该组。以后若补取，可以按原页的 CC BY-SA 3.0 单独登记并保留证据。 [原件许可](https://commons.wikimedia.org/wiki/File:Tajik_mountains.jpg) · [编辑说明](https://commons.wikimedia.org/wiki/File:Tajik_mountains_edit.jpg)

## 校验和后续使用

六份待取媒体合计 28,978,757 字节。两次按相反顺序运行离线核验，输出字节相同。核验从同一个公开元数据快照重建入选清单，检查收件回执的清单哈希，并加载 9,760 条开发与 65 条旧封存指纹。没有新原件可供像素和近重复检查。等实际收件后，同一命令执行这些检查。任何前后图都属于同一拍摄来源，不能拆到两个评估组。

下一步保留旧封存原件和预排方案，按固定哈希续取这一小批。同时要补足有可核实肤色或白墙测区的目标图、无人等负例。目标还没有可用于正式完整独立评估的新配对。取得固定候选并通过开发门槛后，再使用达到资格的保留材料。 [原验收要求](2026-11-13-adaptive-reference-start.md#验收与推进门槛)

## 复现

已在本机 `outputs/adaptive-reference-20261113/documented-reference-intake-20261204-b` 保留原元数据、选择清单、首轮及绑定后的收件回执。复验可离线进行。服务器恢复时，在这两条命令之前运行相同脚本的 `fetch $pool`，复用原清单和已有文件。只有重新登记其他来源时才使用 `freeze` 创建另一个目录。公开摘要对应首次媒体请求的结果，不随本机续取自动变化。

~~~powershell
$env:PYTHONPATH = '.'
$pool = 'outputs/adaptive-reference-20261113/documented-reference-intake-20261204-b'
$driver = 'experimental/adaptive-reference-20261113/prepare_documented_references.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python -X utf8 $driver audit $pool --report "$pool/audit-recheck-a.json"
& $python -X utf8 $driver audit $pool --report "$pool/audit-recheck-b.json" --reverse
~~~
