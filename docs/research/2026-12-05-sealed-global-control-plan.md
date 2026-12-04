# 冻结 30 对全图调色的受控检查

从现有 32 个封存预排中，移出已经给 Dobson 和 Don Mills 配对的两个原目标。其余 30 对、60 个原件和许可回执已逐项核对。将已登记的拍摄来源、摄影者、账号和关联实体连在一起后，保守计数为 **23 个内容组**，其中一个涉及七对，另一个涉及两对。有关联的配对将始终留在同一分组。这样可以避免一批关联样例在评分时被当成多份独立证据。 [事前协议](../../experimental/adaptive-reference-20261113/sealed-global-control-plan-protocol.md) · [数值与哈希](2026-12-05-sealed-global-control-plan-evidence.json)

| 控制操作 | 人像目标 | 室内目标 | 涉及的保守内容组 |
| --- | ---: | ---: | ---: |
| 提亮 | 4 | 1 | 4 |
| 压暗 | 4 | 1 | 5 |
| 增饱和 | 3 | 2 | 5 |
| 降饱和 | 3 | 2 | 3 |
| 加暖 | 3 | 2 | 4 |
| 偏冷 | 3 | 2 | 5 |

每对保留三个条件。同图检查是否逐像素保持；异场景未编辑参考检查是否无故染色；异场景带已知编辑的参考检查是否传对方向及幅度。标准效果由固定的全图变换分别用于参考和目标，照片的构图和位置不参与变换。提亮与压暗对三通道使用同一单调曲线；饱和度改变保留编码亮度及色度方向，必要时限在色域内；冷暖操作仅以相反方向移动红蓝通道。使用合成色值检验了各式，包括恒等、方向、亮度与色域。

这些条件在同一拍摄组内合并计数。此次未打开封存照片的像素，未生成照片的调色变体，也未运行候选。实际目标答案只在受控评估时生成。真实作者编辑、肤色与墙面可测区域、无人分项、自然评价和视频仍须按原要求补证。室内标签只表示来源分类。 [已有作者配对](2026-12-05-point-wolfe-neutral-pair.md) · [原验收要求](2026-11-13-adaptive-reference-start.md#验收与推进门槛)

## 本机核验与复现

用不同遍历顺序生成两份清单和数值摘要，两遍逐字节一致。另用 PowerShell 核对 60 份原件 SHA-256，用集合合并独立复核 23 个内容组，用 32,768 个合成 RGB 检验操作方向和亮度。包含单张来源、许可和本地路径的清单在本机封存目录；公开结果只有计数、公式自检和哈希。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r"
$q = "$b/sealed-global-control-final-20261205"
$source = "$b/sealed-pair-metadata-release-a/records.json"
& '.tools/adaptive-env/Scripts/python.exe' "$r/freeze_sealed_global_controls.py" $b $source "$q/manifest-a.json" "$q/summary-a.json"
& '.tools/adaptive-env/Scripts/python.exe' "$r/freeze_sealed_global_controls.py" $b $source "$q/manifest-b.json" "$q/summary-b.json" --reverse
```
