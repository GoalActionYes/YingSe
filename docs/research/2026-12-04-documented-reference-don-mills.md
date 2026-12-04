# Don Mills 调色前后原件与跨场景人像预配

收到此前缺失的 Don Mills 原片与编辑版，共 2,031,464 字节。两版均为 2272 × 1704，原件 SHA-1 与公开记录相同。按相反顺序执行两遍校验，与 9,760 条开发指纹、65 条原封存指纹及同批另一组比较，未触发近重复预警。协议登记的三组参考中，Dobson 和 Don Mills 已技术封存。另一个待取来源 Vauxhall 在首张原件请求返回 HTTP 429，第二张按原协议延后。 [先前收件与用途](2026-12-04-documented-reference-resume.md) · [本次字节和来源证据](2026-12-04-documented-reference-don-mills-evidence.json)

## 这个组合能检验什么

Don Mills 的编辑页记录了提高饱和度、调整明暗和对比度，并加强天空细节。用它来检查综合色彩变化能否传到另一场景，同时观察肤色和可测中性色是否保持自然。参考的两版来自同一拍摄来源，必须在同一评估组内使用。它包含多项编辑，单项先后和作用区域没有核实，不能按单一饱和度变化评分。 [原片说明](https://commons.wikimedia.org/wiki/File:Don_Mills_Centre_04.JPG) · [编辑说明](https://commons.wikimedia.org/wiki/File:Don_Mills_Centre_04a.jpg)

预配从现有封存清单选择。沿用头像的人像来源线索、不同摄影署名、没有已知摄影关联和既有预配顺序，并移除已给 Dobson 的头像。余下一张符合，为 `commons-16`，已核对原件、解码尺寸和原封存指纹。若这对进入最终评估，`commons-16` 的原预排组合不同时计数。目标没有作者制作的同款标准成片。待固定候选通过开发门槛后，再确认肤色和中性色测区，按原规则评估风格变化、自然度和明显退化。 [人像原件来源](https://commons.wikimedia.org/wiki/File:Headshot_of_Dr._Harriet_Harriss,_2026.jpg) · [原封存清单的资格规则](2026-12-04-sealed-pair-metadata.md)

两组技术封存现分别覆盖有记录的冷暖与综合色彩变化。正式独立验收仍为 0 组。缺少候选过线证据，也还需要明确的白墙、无人、单一明暗和无需局部调整的覆盖。原件仅用于技术核验，未查看画面或运行调色。

## 复验

原件和收件回执留在 `outputs/adaptive-reference-20261113/documented-reference-intake-20261204-b`。`downloads-before-system-proxy.json` 保留前一次 TLS 超时的回执。此次通过系统代理访问原登记地址，沿用原始许可、大小、主机和首次限流停止规则。使用[首次登记的离线复验命令](2026-12-04-documented-reference-intake.md#复现)，分别生成 `audit-system-proxy-a.json` 和 `audit-system-proxy-b.json`。两份摘要的 SHA-256 相同，哈希列在公开证据内。
