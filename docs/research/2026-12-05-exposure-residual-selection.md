# 逐像素曝光评估改善了局部压暗响应，整组仍未通过

保留上一轮预测的暖度。让两个选择方法在同一批全尺寸成片中挑曝光。候选之一使用 P-IEANet 对局部曝光的估计，另一个只用亮度分布。两种方法在 66 个输入中的 61 个选了同一档。五个完整开发组合均未通过。六例 Gros 压暗参考中，曝光评估让两个参考条件下的脸颊相对响应过线，未调参考引起的过亮仍在。 [事前协议](../../experimental/adaptive-reference-20261113/exposure-residual-selection-protocol.md) · [数值证据](2026-12-05-exposure-residual-selection-evidence.json)

## 比较范围

使用作者论文的逐像素曝光评估 v1 固定权重。代码走作者的 RGB、双份输入和 256 像素缩放。标准亮度与曝光残差分别取五个分位点，只改变选择依据。固定的候选包括原双轴曝光预测和 −0.14 至 +0.14 的五个档位。保持原暖度及 80% 强度。暖调和压暗目标答案只用于评分。现有两位作者的真实修订用于核对方向，没有异场景标准成片可核对幅度。 [作者实现](https://github.com/woshidandan/Pixel-level-No-reference-Image-Exposure-Assessment/tree/e41932d07d4fcbe072fa3f6204b0d4e6cb49dd11/P-IEANet) · [已知曝光对照](2026-12-02-paired-style-axis-control.md)

| 开发检查 | 原双轴输出 | 固定零曝光 | 按亮度选 | 按曝光评估选 |
| --- | ---: | ---: | ---: | ---: |
| 五个完整组合 | 0／5 | 4／5 | 0／5 | 0／5 |
| Gros 压暗的整图及脸颊分项 | 0／12 | 0／12 | 0／12 | 2／12 |
| 真实作者的目标方向 | 4／4 | 2／4 | 4／4 | 4／4 |
| Gros 未编辑状态最坏目标误差，RGB8 | 11.90 | 1.01 | 9.32 | 9.32 |

固定零曝光再现了四组 Clemons 通过，真实作者压暗却全部漏掉。两种匹配方法在 Clemons 10 的 20 个输入上都选了 +0.24，尽管这些参考的开关操作只控制暖度。曝光评估在 Gros 02 暖灯及 Gros 04 冷灯两个例子上，让脸颊压暗接近预期幅度，分别达到 105.6% 和 106.4%。对应未编辑参考已让脸颊偏离原色 8.40 和 8.77 RGB8，均超过 3 的原验收门槛。Gros 整组最坏成片误差由亮度选择的 16.32 降至 15.38，仍未过线。 [本机成片](../../outputs/adaptive-reference-20261113/exposure-residual-selection-20261205-a/compare-gros2-warm.png)

这套固定匹配结束。接续时优先验证何时应当保持目标原有曝光，同时保留真正的后期明暗方向。只验相对压暗会漏掉这一轮发现的过亮底色。当前没有彩色产品升级证据，独立验收素材继续封存。

## 复验

从固定 Git 提交取三份模型实现、一个 2,712,690 字节检查点和两张官方样图，逐件核对 Git blob。未取训练集。正反序分别对目标、参考和曝光选项换序。两遍的 266 张 PNG 与完整数值报告逐字节一致。从建立输出目录至完成成片及评分分别为 421.71 秒、393.04 秒，属于开发试验耗时。另核对 264 张带回执成片的哈希、66 次曝光选择及两项独立脸颊重算。四项既有工作台测试通过。本机原件、输出和权重留在实验目录。 [作者论文与任务定义](https://proceedings.neurips.cc/paper_files/paper/2024/hash/eda3ee49bf6e868c35dc741948517891-Abstract.html)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
$assets = "$b/p-ieanet-exposure-assets-20261205"
& $py -X utf8 "$r/probe_exposure_residual_selection.py" $b $assets "$b/exposure-residual-selection-repro-a"
& $py -X utf8 "$r/probe_exposure_residual_selection.py" $b $assets "$b/exposure-residual-selection-repro-b" --reverse
~~~
