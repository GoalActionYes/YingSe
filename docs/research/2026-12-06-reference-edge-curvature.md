# 边缘颜色过渡仅能辨别这一套 Gold 200 编辑

普通参考图的物体边缘里，相邻两种颜色的混合在理想线性光下接近 RGB 直线。相机显影和非线性调色都可能改变过渡。沿用同一批真人实拍换灯和参考编辑，检查这种变化能否作为自动区分灯光与有意调色的依据。合成线性混合及逐通道线性增益的残差都接近零，非线性对照为 0.08132，测量能分辨这两种受控操作。 [事前协议](../../experimental/adaptive-reference-20261113/reference-edge-curvature-protocol.md) · [辐射响应研究](https://www.gujinwei.org/research/radiocalib/index.html)

## 实拍结果

数值是边缘到 RGB 连线的相对距离在第 75 百分位的变化。实拍冷暖组在 PNG 中最大的变化绝对值为 0.01835，在 JPEG 95 中是 0.01538。预先规定的有效信号门槛分别为 0.02294 和 0.01922，还须在两态共同边缘上保持同方向。

| 对照 | 原 PNG 变化 | JPEG 95 变化 | 判定 |
| --- | ---: | ---: | --- |
| Gold 200 室内参考到室外目标 | −0.02379 | −0.02930 | 通过 |
| Gold 200 室外参考到室内目标 | −0.02571 | −0.03395 | 通过 |
| REPID 参考 1831 | +0.00394 | +0.00615 | 未达幅度，PNG 的共同边缘反向 |
| REPID 参考 0804 | +0.00907 | +0.00985 | 未达幅度，PNG 的共同边缘反向 |
| 六个 Film B 状态 | −0.00542 至 +0.01178 | −0.00098 至 +0.01238 | 0／6 |

两张 Gold 200 来自同一创作者配方。这个局部响应复现于两个场景，暂无法说明它能识别其他暖调或相机显影。Gros 的真实换灯读数超过 Film B 两种编码各自的最大编辑读数，因此无法依预定门槛可靠区分。停止将这项固定读数用作通用准入或校正，保留同一配方上的正例。 [逐图结果、成片身份及共同边缘](2026-12-06-reference-edge-curvature-evidence.json)

本轮使用既有真实成片作线索筛查，未使用封存素材。真实灯光数据受自动白平衡影响，部分组伴随快门差。这些是软件可能遇到的实际输入变化。没有从这项筛查得到可上线的算法。若继续验证普通参考的自动迁移，优先寻找能给出编辑前后信息的来源，或者在另一组真实相机和风格上有明确可复现的独立线索。 [原片与曝光](2026-11-20-gros-portrait-light-intake.md)

## 复验

正反序两遍回执字节相同，覆盖 20 个输入状态在原 PNG 和 JPEG 95 四四四中的 40 份像素哈希。另对 Gros 同快门组的冷灯原片和 Film B 开态逐边独立复算，分别核对 740、517 条有效边缘及 447 条共同边缘，再核对两种换灯门槛和十个编辑状态的判定。4 项已有工作台评分回归通过。

从仓库根目录复用原素材和研究环境，使用事前协议所列归档和不同的输出路径。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_reference_edge_curvature.py" $b "$b/reference-edge-curvature-repro-a"
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_reference_edge_curvature.py" $b "$b/reference-edge-curvature-repro-b" --reverse
~~~
