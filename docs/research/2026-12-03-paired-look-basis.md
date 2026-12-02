# 现有色表组合未能重放库外的真实暖调或冷调

2026-12-03。保留同源原片判断和 80% 目标强度，从 77 张已登记色表中移除 `golden-hour` 与中性表，使用剩余 75 张推断当次参考的颜色变换。六个受控暖调和真实暖调正例中三项通过，LUTBench 的三张照片、两种真实发布调色无一达到继续开发条件。四张只换灯的输入均回退。结束这套固定组合方案，保留实际出片与失败依据。 [事前协议](../../experimental/adaptive-reference-20261113/paired-look-basis-protocol.md)

## 藏起正确色表之后，实际成片有什么变化

不再逐一寻找可重建参考的已知色表。给每张现有色表一个非负权重，剩下的份额保留原色。只在参考原片与编辑后照片的棋盘训练格上估计这些权重。留出格误差超过 3 RGB8 时沿用原路径。已从组合及回退中排除隐藏配方的精确输出。该组沿用参考与目标各 80% 的两步强度及量化。REPID 正 25 和 LUTBench 使用真实发布成片，目标侧只施加 80% 强度。

| 正例 | 参考留出误差 | 上轮开放拟合 → 本轮整图误差 | 上轮 → 本轮整图响应 | 本轮 |
| --- | ---: | ---: | ---: | --- |
| MIT PNG | 0.56 | 0.48 → 0.56 | 98.2% → 95.5% | 通过 |
| MIT JPEG85 | 1.55 | 0.53 → 0.48 | 100.1% → 97.3% | 通过 |
| Gros PNG | 0.25 | 2.11 → 2.06 | 71.0% → 75.8% | 通过 |
| Gros JPEG85 | 1.23 | 2.17 → 2.27 | 69.5% → 74.9% | 低于 75% |
| REPID 室内参考 → 室外人像 | 8.55 | 0.77 → 0.77 | 97.7% → 97.7% | 回退 |
| REPID 室外参考 → 室内人像 | 9.80 | 0.58 → 0.58 | 100.6% → 100.6% | 回退 |

误差单位是 RGB8 MAE。Gros JPEG 左右脸颊更接近目标预期，整图误差略升，且风格幅度仍稍低于既定下限。两张真实暖调参考都没达到参考拟合线。表中 REPID 的好结果来自保留的旧三次成片。两张仅重编码 JPEG 仍按原输入编码参数验证为恒等，目标逐像素保持。 [Gros JPEG 本机成片](../../outputs/adaptive-reference-20261113/paired-look-basis-converged-a/gros-jpeg/compare-base-on.png)

## 库外作品与实拍换灯

LUTBench 的六个方向都找到了可以对齐的参考原片。三项暖调的参考留出误差为 3.76–5.64 RGB8，三项冷调为 6.81–12.07 RGB8。都在参考侧超过 3 的线，输出退回既存成片。两个双人照片方向仍有脸部或浅色区超线。一组已有成片低于整图误差门槛，但脸部误差超过 3，未得到新的通过项。LUTBench 的素材是已有论文裁切，不能用于独立评价，亦不能用来代表所有真实编辑。 [双人冷调本机对照](../../outputs/adaptive-reference-20261113/paired-look-basis-converged-a/compare-portrait-cool.png) · [来源与原成片](2026-12-02-lutbench-shared-look-coverage.md)

四张只换灯的参考均未启用新映射，输出与原回退逐像素相同，原有偏色仍会出现。四张同时换灯再调暖的参考也回退，预期编辑仍未恢复。EGM 核对了隐藏配方、同源参考、目标答案的分工。此处用原图同一张参考的棋盘留出检查近似重建，两个集合可能包含相同输入 RGB，无法据此判断映射可推广到其它照片。目标原图只用于排除同图候选、选择保留路径及求解后的渲染，目标成片与测区在候选出片和回执之后读取。

## 求解与取舍

最初两遍各四十秒，部分输入由 SLSQP 报搜索方向失败。随后缩放目标函数及梯度，保持代价的相对权重、系数范围、数据和画质门槛。较严格的数值容差在 200 次时令部分正例退出，定稿使用至多 750 次与 `1e-10` 容差。最终所有进入拟合的输入均收敛并取得参考留出成绩。以凸优化的一阶界另核训练目标，真实 REPID 与 LUTBench 的差距上界均低于 0.12 RGB8²。这是对训练目标的数值核查，参考留出误差仍按原 3 RGB8 比较。最终结果表明，继续处理同一求解器的数值细节不足以解释库外案例的未通过。课程交付仍用 1.3，沿用已证实的固定配方重放作为诊断对照。

## 复现

使用冻结的三份归档、原 Python 环境以及现有色表。所有照片和完整实际输出在本机。两遍按相反的目录与色表枚举顺序运行，候选先保存再计分。

两遍最后一次配置分别用时 44.61 和 42.75 秒。共 26 张实际候选与回退成片、16 张对照和两份回执，44 份文件逐一同哈希。独立复算 114 个区域评分，并核对四次新拟合、全部回退以及同图、原片缺失和同等匹配。主要报告 SHA-256 为 `42f2e4e2e44ea40fe7e4b634de5274ee3272c7e9cedd78e2c1ec864d5e16a7f9`。 [数值摘要](2026-12-03-paired-look-basis-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$python = './.tools/adaptive-env/Scripts/python.exe'
$root = 'experimental/adaptive-reference-20261113'
$a = "$base/paired-look-basis-check-a"
$b = "$base/paired-look-basis-check-b"
& $python "$root/probe_paired_look_basis.py" $base $a
& $python "$root/probe_paired_look_basis.py" $base $b --reverse
& $python "$root/verify_paired_look_basis.py" $base $a $b "$base/paired-look-basis-check.json"
~~~
