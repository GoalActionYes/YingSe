# 目标颜色覆盖无法单独判定配对调色能否通过

上一轮有两个方向在参考留出格过线，换到目标时仍偏色。本轮保持实际映射不变，先按目标原图出现的颜色检查参考内拟合。新检查拒绝两个原来误收的出片，也拒绝了六个达标方向中的五个。停止将这一颜色覆盖规则用作自动准入。 [事前协议](../../experimental/adaptive-reference-20261113/authored-target-color-validation-protocol.md) · [上一轮实际出片](2026-12-04-authored-sparse-correspondence.md)

| 编辑成片实际情况 | 全参考留出均值检查 | 目标颜色分箱检查 |
| --- | ---: | ---: |
| 六个达标方向中接收 | 6／6 | 1／6 |
| 六个不达标方向中误接收 | 2／6 | 0／6 |
| 十二个参考无编辑状态中接收 | 12／12 | 12／12 |

在目标室内浅墙的例子中，每 100 个目标像素约有 16 个属于参考侧误差超线的颜色箱，样本不足的占比只有 0.4%。整体参考误差是 2.42 RGB8，实际的目标浅墙误差 6.44。新检查定位到了原确认遗漏的风险。

在 REPID 0804 中，32.8% 的目标像素落在参考留出样本不足的颜色箱，但没有目标像素落入样本足量且误差超线的箱。按颜色取样的实测脸部和亮近中性色误差分别是 0.59 和 0.54 RGB8，仍被新规则拒绝。Gold 200 室外人像的完整拟合也因 26.3% 的样本不足比例被拒绝，其既有实际成片通过。这些结果说明参考内测量缺口可能造成疑问，仍需目标上的实测验证。 [本机对照，第四列显示拒绝时保留目标的结果](../../outputs/adaptive-reference-20261113/authored-target-validation-20261204-a/compare.png)

这组试验读取了完整参考原片与成片。目标真值和测区只在冻结旧成片评分中用来对照判断，不参与颜色覆盖核验。拒绝预检会丢掉风格，因此没有把第四列当成新候选。后续收集资料应继续保留作者的编辑说明，并找至少两场确实使用相同处理的案例。已核查的一篇公开讨论由摄影者提供带浅色背景的逆光人像和许可，另有不同修图者说明白平衡、曝光或高光紫偏的取舍。可用于找有明确局部目标的开发反例；该讨论仅有一场拍摄，不能提供两场共用配方的证据。本轮仅阅读来源说明。 [作者与修图者的公开记录](https://discuss.pixls.us/t/wedding-group-with-a-light-background/43789)

## 复核

在每个顺序中重新拟合 24 个出片，逐像素对比原记录，同时核对参考内平均误差。两遍图板及数值报告逐字节一致。无产品功能、依赖或权重变更。素材和完整图板留存本机。 [数值与哈希](2026-12-04-authored-target-color-validation-evidence.json)

沿用[上一轮环境](2026-12-04-authored-sparse-correspondence.md#复现)及其本机产出，从仓库根执行。

```powershell
$base='outputs/adaptive-reference-20261113'
$driver='experimental/adaptive-reference-20261113/probe_authored_target_color_validation.py'
& .tools/adaptive-env/Scripts/python.exe $driver $base "$base/authored-sparse-20261204-a" "$base/authored-target-validation-repeat" --reverse
```
