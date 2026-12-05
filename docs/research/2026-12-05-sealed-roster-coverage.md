# 独立画质验收素材合并核对

按立项交付报告的执行顺序，把两批准备好的独立资料放到同一份登记中。35 对预配共用 75 个文件角色，每个角色的原件 SHA-256 均与既有回执一致，75 个哈希互异。按已登记的同源关系、归一署名和相同原件合组，得到 **28 个保守内容组**。内容组总数有助于确定后续取材优先级，正式独立画质评估仍为 0 组。 [事前协议](../../experimental/adaptive-reference-20261113/sealed-roster-coverage-protocol.md) · [数值和清单哈希](2026-12-05-sealed-roster-coverage-evidence.json)

| 资料 | 已固定的覆盖 | 何时评分 |
| --- | --- | --- |
| 30 对受控原件，23 个内容组 | 目标包括 20 个人像、10 个室内。六种全图操作覆盖提亮、压暗、增减饱和度和冷暖。每对有同图保持、未编辑异场景、已知全图编辑三种条件。 | 候选固定后，独立生成受控目标答案及测试参考。同一内容的三个条件一起报告。室内标签下的无人和测区仍待资格核对。 |
| 5 组带作者修订参考，5 个内容组 | 两组人像及三组室内白墙。参考覆盖冷暖、提亮及综合色彩调整。客厅、办公室和空置公寓都有既有白墙测区，空置公寓已有无人资格。 | 核对参考修订触发的方向和目标白墙是否意外改变。目标没有作者制作的同款成片，风格接近、自然度及人物与环境协调由独立真人评价。 |

原受控分组仍为一个七对组、一个两对组和 21 个单对组。五组作者资料在已核范围内没有与受控组连接。两份人像目标原先所在的配对已移出受控组。Vauxhall 只计客厅主配，办公室只随 Point Wolfe 计一次。作者的同图前后版本总归同组。 [受控原件及答案定义](2026-12-05-sealed-global-control-plan.md) · [两组人像之一](2026-12-04-documented-reference-don-mills.md) · [客厅预配](2026-12-05-vauxhall-brightness-pair.md) · [办公室预配](2026-12-05-point-wolfe-neutral-pair.md) · [空置公寓预配](2026-12-05-kockska-apartment-freeze.md)

现有预配多于 30 对，在保守合组后有 28 个来源组。若计划仅用本清单构成 30 个独立来源组，还需至少两个无关联来源组。优先补明确记录局部保色意图的人像和有白墙的无人场景。现有名单里的来源关系覆盖既有登记和来源署名，正式资格仍需核对照片是否属于同一拍摄内容。新算法继续使用开发图，待有可复现成片过开发门槛后才启用以上材料。 [完整验收要求](2026-11-13-adaptive-reference-start.md#验收与推进门槛)

## 复验

正反序使用同一冻结输入。两份本机清单和两份公开摘要分别逐字节一致。另用 PowerShell 复核 75 个文件 SHA-256、原 23 个受控分组和五个作者单组。无照片解码、候选推理或问卷。包含逐项文件路径的清单仅在本机保存。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/audit_sealed_roster_coverage.py" $b "$b/sealed-roster-coverage-repro-a"
& $py -X utf8 "$r/audit_sealed_roster_coverage.py" $b "$b/sealed-roster-coverage-repro-b" --reverse
~~~
