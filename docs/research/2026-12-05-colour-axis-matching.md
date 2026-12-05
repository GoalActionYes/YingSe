# 对齐参考颜色主轴后，整体配色仍误染肤色和白墙

MIT 许可的 colortrans 可以在本机直接比较两张普通彩图。其主成分颜色匹配逐列配对两个独立特征分解输出的颜色轴。统一排序和方向后，24 个输入组合中有 9 个成片改变，樱花参考造成的接近反色现象缓解。八个实拍方向均未同时通过保色与风格要求，结束把两张图的全局主轴直接配对的路线。 [事前范围与门槛](../../experimental/adaptive-reference-20261113/colour-axis-matching-protocol.md) · [公开实现和安装包身份](https://pypi.org/project/colortrans/1.1.0/)

## 实际出片

把上游 PCCM 和统一方向后的方法分别用于 24 组输入。沿用 13 号 80% 强度，手调默认。数值来自实际保存的原尺寸 RGB8 PNG。未编辑态对照目标原图，风格幅度根据参考从未编辑切到作者编辑后，目标在预期颜色方向上改变了多少。RGB8 误差越低越好，能测出风格方向的项目要求幅度为 75%–125%。 [原有 8 个实拍方向及离线评分](2026-12-04-real-reference-regression.md)

| 区域和检查 | 13 号 | 原生 PCCM | 主轴对齐 |
| --- | ---: | ---: | ---: |
| 樱花调人像，浅色区未编辑态误差 | 8.49 | 163.88 | 35.02 |
| 樱花调人像，脸部未编辑态误差 | 13.32 | 110.42 | 62.01 |
| 樱花调人像，脸部风格幅度 | 33.1% | 2.3% | 51.5% |
| MIT 换灯后右墙，同一未编辑参考的误差 | 26.13 | 57.45 | 57.45 |
| MIT 换灯后右墙，同一参考加暖后的风格幅度 | 54.1% | 105.1% | 105.1% |
| 完整通过的开发方向 | 0／8 | 0／8 | 0／8 |

樱花和人像有不同的场地颜色。对齐轴方向后，仍把原片的红木和绿叶调成偏黄与偏蓝，浅色区离原色更远。MIT 的右墙能收到正确幅度的暖调增量，但未编辑参考已经把墙面改偏。两种现象分别说明轴配对会造成额外错色，整图颜色迁移也会把场景原有颜色当成调色。相对 13 号，原方法有 113 项、对齐方法有 101 项区域检查退化超过 3 RGB8 或失去已有的通过项。这些项共享同一批照片和区域。两臂的 MIT 目标换灯比较都另有 15 项退化，报告保留完整结果。 [对齐后的樱花成片](../../outputs/adaptive-reference-20261113/colour-axis-matching-20261205-c/aligned/fuji-portrait.png) · [原生 PCCM 成片](../../outputs/adaptive-reference-20261113/colour-axis-matching-20261205-c/pccm/fuji-portrait.png) · [数值和身份](2026-12-05-colour-axis-matching-evidence.json)

## 接续决定

全局统计能传出部分风格增量，却同时带来很大的起始偏差。继续修正全局主轴的排序、方向或力度没有晋级依据。下一项彩色候选仍需对参考的现场色与有意编辑提供不同的处理依据，并在同一组开关图证明改过的位置、方向和幅度合理。检索到的 [LG-IR 作者仓库](https://github.com/yangwj21/LG-IR) 只有 README，没有可运行实现、权重和论文所述的 Lightroom 对照下载入口。本次只使用其公开论文与仓库判断可复现性。 [LG-IR 论文](https://openaccess.thecvf.com/content/WACV2024/papers/Yang_Latent-Guided_Exemplar-Based_Image_Re-Colorization_WACV_2024_paper.pdf)

## 核验和复现

冻结的 wheel 为 6,889 字节，解包到单次结果目录，从本机已有 NumPy 和 Pillow 环境读取。直接从 wheel 导入时，包用文件系统路径读版本文件失败，改为核验哈希后解包。原实现调用时有复数转实数的警告，原生出片保留，研究脚本记录特征配对的实部和虚部。试验臂按对称特征分解运行。两个简单控制分别核对同图保持和已知固定颜色位移。

首个附带诊断的运行因 JSON 无法保存复数而在评分前结束。将实部和虚部分别保存后，正序与反序完整运行分别耗时 72.51 秒、81.48 秒，包含既有测区准备、出片、评分和图板。每遍 78 张 PNG 及两个 JSON 的哈希一致，其中 48 张普通输入成片、14 张同图成片和 16 张对照图板。独立重读成片，复算 15 个代表区域结果及 14 张同图，既有工作台的 4 项测试通过。该验证以已使用的开发素材为限，正式独立画质、人评和视频验收仍待通过开发门槛的候选。稳定软件及课程候选未更新。

~~~powershell
$b='outputs/adaptive-reference-20261113'
$r='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$env:USE_TF='0'
$env:HF_HUB_OFFLINE='1'
$py='.tools/vision-advisor-env/Scripts/python.exe'
$wheel="$b/colortrans-source-20261205/colortrans-1.1.0-py3-none-any.whl"
& $py -X utf8 "$r/probe_colour_axis_matching.py" $b $wheel "$b/colour-axis-matching-replay-a"
& $py -X utf8 "$r/probe_colour_axis_matching.py" $b $wheel "$b/colour-axis-matching-replay-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
