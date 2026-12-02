# 物体颜色和光照的预测差未区分后期暖色

2026-12-03。用 MIT 复印室和 Gros 人像的真实换灯、同款 `golden-hour` 后期暖调组成两个四态对照。两组里真实换灯与后期加暖都使固定的物体色／光照色读数下降。两个来源的基础颜色也不同。两个训练方向都无法设立满足事前条件的阈值。现有数据支持停止把这项读数用于自动加暖。[事前协议](../../experimental/adaptive-reference-20261113/intrinsic-warm-edit-separation-protocol.md) · [同款与真实换灯的匹配证据](2026-11-30-global-warm-light-look-overlap.md)

## 实际比较

用已冻结的 Marigold 图像分解预测物体颜色和光照。两层只用于提取读数。候选取单图有效像素上的红蓝对数比之差的中位数。对照直接取线性 RGB 红蓝对数比。两项都逐张估计，再由另一拍摄来源校准阈值。每张参考只有自己的 RGB 像素进入模型。无需参考原片配对、目标预期图或人工区域。两个来源、每个两种编码和四个状态，共 16 个测试状态。[冻结模型及原干预结果](2026-11-18-intrinsic-intervention.md) · [相同来源的旧出片](2026-11-30-shared-warm-look-shading-bend.md)

| 来源，PNG | 实拍换灯造成的候选分数变化 | 基础灯下有意加暖 | 另一档灯下有意加暖 |
| --- | ---: | ---: | ---: |
| MIT | −0.3242 | −0.1419 | −0.0676 |
| Gros | −0.1628 | −0.1854 | −0.2004 |

表列是同来源固定基准与变化态之间的分数差，单位为自然对数。从来源内的 PNG 状态计算最低开态减最高关态，候选 MIT 为 −0.3918、Gros 为 −0.3632。直接 RGB 对照对应为 −0.0217 和 +0.0118，同样达不到 0.02。两种方法都没有可用阈值，所以 PNG 与 JPEG 各八项都弃判。没有把弃判当成保色成功或错误改色。图像分解在 16 张图的候选可用像素覆盖均超过 99.8%，这里的覆盖以各图 RGB 可用像素为分母。[本机人像的输入与两层预测](../../outputs/adaptive-reference-20261113/intrinsic-warm-edit-separation-a/gros/layers.png) · [本机室内对照](../../outputs/adaptive-reference-20261113/intrinsic-warm-edit-separation-a/mit/layers.png)

旧的空间光照路线直接依赖预测的光照层，也遇到了抗干扰和有效响应冲突。本轮加入估计的物体色，从 11 月 30 日后整理的同款开关资料直接区分拍摄与编辑。两种原因产生同向变化，说明这个固定读数仍无法给这批浅色区和肤色提供安全的自动方向。判定适用范围是两个已用开发来源、这一套冻结模型及读数。未触发后续渲染或训练，1.3 和 13 号原版继续使用。

## 验证与复现

首次启动使用了缺少模型依赖的解释器，在读任何预测前退出。切到原先用于视觉模型的本机解释器，模型与环境未修改。两遍完整运行分别约 63.2 和 48.2 秒，16 份数组、2 张预测对照和 1 份报告逐件哈希一致。前置验证通过既有的模型资产哈希、模型实现文件哈希及历史首例逐值桥接。独立重读 16 份落盘数组，用另一种对数比写法复算全部读数和 32 项判定。报告 SHA-256 为 `eeda86772496efa112512de22b06e9d0f8087651e98ee04bc7861bac4f7edd02`。输入文件、模型与分解结果只留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/vision-advisor-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_intrinsic_warm_edit_separation.py "$base/shared-warm-look-shading-bend-a" "$base/intrinsic-warm-edit-separation-check"
~~~
