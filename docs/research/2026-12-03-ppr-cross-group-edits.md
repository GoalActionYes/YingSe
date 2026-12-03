# PPR10K 专家 A 的逐张修图不能直接作为跨场景同款标签

2026-12-03。核对 11,161 份原始设置与专家 A 设置，覆盖数据集发布的 1,681 个拍摄组。主目标仍是普通双图迁移时减少肤色与白墙偏色，并保留参考风格。这次确认训练数据的标签资格，未启动训练或修改软件。

## 为什么核对编辑记录

此前把“同一位修图师”当作“同一种调色”，在四个互换方向均没有通过。已知编辑前后图时，部分跨场景开发案例可以重放参考暖色，但仍有肤色、浅色和暗部退化。为了避免把逐张校色当作共同风格，本轮按完整的编辑前后记录分组，原相机光色和后期操作不再由专家身份代替。[同一专家的实际迁移](2026-11-18-ppr-expert-transfer.md) · [已知编辑对照](2026-12-03-repid-held-targets.md) · [运行前协议](../../experimental/adaptive-reference-20261113/ppr-cross-group-edit-protocol.md)

## 全量结果

| 比较条件 | 跨发布组的重复变更 | 涉及照片 |
| --- | ---: | ---: |
| 改动字段名一致 | 310 | 9,360 |
| 完整前后值一致，包含至少一项色调改动 | 2 | 6 |
| 仅含全局色调改动，且使用相同处理配置 | 0 | 0 |
| 变更前后各自全部设置也一致 | 0 | 0 |

两次完整重复分别来自两个组，每次各三张。第一种除了曝光、饱和度、白平衡和曲线，还换了相机配置和外观设置，改变了降噪及锐化半径。第二种另外改变了外观设置、清晰度和锐化。两种均改变了软件版本。故两种都包含实际处理差异，无法仅靠排除版本号让它们成为纯全局调色对照。另有 17 对设置变化未包含本轮识别的全局色调字段。

这是对两份已用 XMP 的核对。不同设置仍可能表达相似审美意图。完整记录也不能证明 RAW 的默认渲染、光照和实际成片相同。两组重复可保留为混合编辑线索，本轮不把它们用作同款训练标签或独立验收。[Camera Raw 字段定义](https://developer.adobe.com/xmp/docs/xmp-namespaces/crs/) · [作者的实际渲染说明](https://github.com/csjliang/PPR10K/blob/239490b8a8e917f2c29e3016ee2f6543c3c1bfba/docs/dataset_usage.md)

## 决策和复现

停止从 PPR10K 专家身份或这两份 XMP 自动生成共同调色标签，已有逐图监督资料仍可按原范围研究。能支持下一版算法判断的是明确记录同一调色意图的跨人物、跨环境实际成片，并有独立的真实换灯对照。可用现有 Gros 换灯样本作开发回归，新增材质、拍摄家族和不同来源必须另外审核。候选仍须在普通双图输入下产生可对比的成片。

作为资料入口检查，WIFS 的作者文档明确列出同一批 Lightroom 预设在不同内容上的公开实验。固定发布页所链接的完整数据目录在本机匿名 HEAD 请求返回 403，未确认能取得成对图像。此处只判断当前访问，不推断其全部授权状态。GitHub 上已核验的小样只覆盖一张基础照片的分享版本，不能承担跨拍摄组监督。[作者实验](https://arxiv.org/html/2610.38639v1#S5) · [固定发布入口](https://github.com/stfbk/WIFS2026_C2PA/blob/1b8fd5fef32969a7ba4d5b593afb6a1e78d0d10e/README.md) · [小样范围](2026-12-03-social-reference-preset.md)

顺序、反序各全量读取一次，分别用时 30.21 秒和 30.54 秒，两份证据及本机候选清单分别逐字节一致。另做只输出字段名的复查，解释两种重复的排除原因。原始 XMP、照片和候选编号留在本机。[数值摘要与文件哈希](2026-12-03-ppr-cross-group-edits-evidence.json)

~~~powershell
$py = './.tools/adaptive-env/Scripts/python.exe'
$probe = 'experimental/adaptive-reference-20261113/audit_ppr_cross_group_edits.py'
$out = 'outputs/adaptive-reference-20261113/ppr-cross-group-edit-reproduce'
& $py $probe "$out/forward"
& $py $probe "$out/reverse" --reverse
Get-FileHash "$out/forward/evidence.json", "$out/reverse/evidence.json"
~~~

运行前按协议备齐源与专家 A 的归档，使用未占用的输出目录。此处验证的是样本标签，未获得可体验画质收益。
