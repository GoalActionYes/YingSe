# 正确曝光使四组人像过线，跨档案仍受高光裁切影响

只把前一轮误估的曝光替换为正确值，保留原先预测的暖度，Clemons 四组全部达到原暖调、未编辑稳定性及绝对误差门槛。只替换暖度时四组仍全部失败。另一拍摄档案 Gros 上，指定正确曝光让压暗恢复，但两项整幅暖调仍偏弱。当前证据支持优先解决曝光误判，同时检查高光处暖色响应。这是使用已知参数的成片诊断。[事前协议与 EGM 复核](../../experimental/adaptive-reference-20261113/paired-style-axis-control-protocol.md) · [前一轮的双图预测与出片](2026-12-02-paired-style-response.md)

## 哪个参数挡住了成片

冻结上一轮配对预测和 80% 渲染。每个参考状态比较原预测、只替换暖度、只替换曝光及两项同时替换。Clemons 的暖色由明确的蓝通道增益产生，关态和开态都无曝光编辑。Gros 是三位人物各两档实际拍摄，另提供已知幅度的数字暖色和压暗。固定 Linus 为 Gros 的跨档案目标。四臂全部由同一目标原图生成，未重训或重测参考特征。

| 开发范围 | 冻结原预测 | 只给正确暖度 | 只给正确曝光 | 两项都给 |
| --- | ---: | ---: | ---: | ---: |
| Clemons 完整过线 | 0／4 | 0／4 | 4／4 | 4／4 |
| Gros 完整过线 | 0／1 | 0／1 | 0／1 | 1／1 |
| Gros 压暗区项 | 0／12 | 0／12 | 12／12 | 12／12 |

在 Clemons 中，只给正确曝光把四组的最坏绝对 RGB 误差由 12.39–19.48 降至 0.60–0.97，50 个暖调响应项全部保留。这里的正确曝光恰好是保持原曝光。Gros 用非零的受控压暗验证这一判断，绝对误差由 13.79 降到 1.13，未编辑状态间最坏色度差由 5.39 降至 1.01。两项整幅暖调投影只有 0.609 和 0.631，低于 0.75。其余十项暖调均通过，包含全部脸颊。Gros 两轴均给已知参数时整组过线，末端合成和评分有可达的对照。[逐轴和分区摘要](2026-12-02-paired-style-axis-control-evidence.json)

## 为什么正确曝光仍不能保证全图暖调

这两项发生在 Gros2 和 Gros4 的冷灯参考。冻结暖度给原版错误的蓝通道增益，输出时约 20.65% 的 Linus 像素至少在开关态之一触及蓝通道上限。这批像素占预期暖调响应平方和约 54.9%。复读原尺寸文件后，裁切像素的暖调投影分别为 0.226、0.337，其余像素为 1.075、0.988。这是验收后的原因定位，整图门槛与评分范围保持原样。[Linus 原图](../../outputs/adaptive-reference-20261113/portrait-white-balance-choice-a/inputs/linus.png) · [已知曝光下的未编辑输出](../../outputs/adaptive-reference-20261113/paired-style-axis-control-full-a/linus/gros/exposure_known/gros2-cold-off.png) · [同档暖色输出](../../outputs/adaptive-reference-20261113/paired-style-axis-control-full-a/linus/gros/exposure_known/gros2-cold-on.png)

接续可先找能从普通两图中读取的曝光依据，同时把接近白色的亮部留作暖色退化门槛。保留真实作者压暗、暗部提亮、Film B 与无人负例。该结果只覆盖已用拍摄出处和数字开关，真实作者曝光与 filmic 的联合编辑并无单独的目标量，因此仍缺实际自动候选、完整产品开发回归、独立画质、真实评价和视频验收。

## 复现

首次评分调用传入了带角色的字典，旧评分器要求固定顺序的图像对。修正后两遍约 165.58、166.15 秒，193 份产物逐字节一致。独立核验约 81.24 秒，读取 192 张新图和 40 张冻结基线，从原尺寸 PNG 核对参数替换、暖调、压暗、绝对误差及高光裁切诊断。所有照片及完整回执仅保留在本机。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/paired-style-axis-control-replay-a"
$b = "$base/paired-style-axis-control-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_paired_style_axis_control.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_paired_style_axis_control.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_paired_style_axis_control.py $base $a $b
~~~
