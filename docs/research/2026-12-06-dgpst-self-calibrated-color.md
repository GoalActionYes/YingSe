# 扣除同图重建偏差后，原片结构保住了，跨场景颜色仍未达标

沿用外部 DGPST 的六对普通输入及 80% 强度，测试同一张目标图用自己作参考时，模型自行引入的颜色变化能否从跨场景结果中扣除。两种导向渲染都通过 6／6 项结构检查，完整画质均为 0／6。扣除后湖边脸部更接近作者成片，但进步没有在其他人像中重复，两个未编辑参考仍使目标偏色。结束固定扣除方案。 [事前协议](../../experimental/adaptive-reference-20261113/dgpst-self-calibrated-color-protocol.md) · [本机对照图](../../outputs/adaptive-reference-20261113/dgpst-self-calibrated-color-20261206-c/compare.png)

## 画面上有什么变化

两种方法都把低分辨率颜色差插值回目标图，跟随目标原片的边缘。对照从跨场景生成结果中减去目标的缩放图，候选改为减去同图重建。两种方法都用 24 × 24 网格、同一原尺寸渲染与相同强度。生成只读普通目标图和参考图。同图重建由目标图本身生成；作者成片和测量区域只在输出后用于评分。 [生成与评分入口](../../experimental/adaptive-reference-20261113/probe_dgpst_self_calibrated_color.py)

| 开发案例 | 脸部误差 13 号／直接提色／扣除 | 浅色误差 13 号／直接提色／扣除 | 扣除后脸部风格幅度 |
| --- | ---: | ---: | ---: |
| 湖边人像 | 61.27／47.22／42.34 | 15.34／26.69／16.83 | 30.1% |
| 森林人像 | 5.26／16.46／16.35 | 18.60／27.15／26.17 | 150.2% |
| REPID 0804，作者暖调 | 8.90／50.36／46.32 | 7.36／42.26／40.02 | −23.2% |
| REPID 1831，作者暖调 | 8.54／8.57／20.19 | 7.40／30.17／24.71 | 170.0% |
| REPID 0804，未编辑参考 | 10.22／51.08／47.03 | 9.17／43.14／40.84 | 预期保持原色 |
| REPID 1831，未编辑参考 | 11.74／8.12／16.30 | 12.90／32.19／27.17 | 预期保持原色 |

误差为 RGB8 平均绝对差。风格幅度用实际颜色变化在作者变化方向上的投影计算，100% 对应该方向的目标幅度，负值表示方向相反。湖边整图误差从直接提色的 17.59 降到 11.94，低于 13 号的 16.08，但脸上仍只保留预期变化的约三成，浅色误差仍略高于 13 号。森林和两组作者暖调有暖色过量或方向相反，两个未编辑参考也都未过。候选未给出预设的两个新增完整通过案例，六组均有关键区域问题。 [区域数值、结构和哈希](2026-12-06-dgpst-self-calibrated-color-evidence.json)

四个目标各自作参考时，扣除法按构造逐像素回原图。直接提色同图对照的整图差为 11.02、21.77、15.18、14.17 RGB8。用内容不同的未编辑参考时，回原图的性质不成立。原片导向能处理原生生成的结构改写，仍需要上游可靠地给出颜色方向和幅度。现有结果不足以支持再加一轮同图扣除或调整平滑强度。

## 执行时间与复现

沿用作者源码、固定权重和按需显存调度。复用前一轮六份跨场景原生输出和湖边同图输出。本轮新增的森林、0804、1831 三次同图重建加载和生成合计约 11 分 17 秒。每张低于 600 秒预算，合计超过先前 5–10 分钟的估计。图板和合成评分两遍各约 35 秒。该计时仅覆盖本机指定图片任务。

前两遍输出的像素和评分均一致，报告字段顺序有差异。固定字段顺序后正序和逆序的 41 个文件逐项同哈希。从落盘 PNG 独立复算 44 项区域误差和可测投影，四个同图像素保持通过，既有工作台 4 项回归通过。结构结果仅覆盖本轮图像。没有新权重、训练、独立自然评价或新版视频成绩。

复现原生输入时沿用[首轮权重与命令](2026-12-06-dgpst-portrait-first-output.md#本机复现)，为目标和参考提供同一原片，使用 `--park-inactive --park-controlnet`。本机已登记的四组原生回执可直接复用，不必重新推理。评分使用本机 adaptive-env 与下列依赖路径，从项目根目录运行。两个输出目录需尚不存在。

~~~powershell
$root = (Get-Location).Path
$b = "$root/outputs/adaptive-reference-20261113"
$r = "$root/experimental/adaptive-reference-20261113"
$py = "$root/.tools/adaptive-env/Scripts/python.exe"
$env:PYTHONPATH = "$root;$r;$root/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;$root/experimental/skin-protection-20261019/runtime/Lib/site-packages;$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& $py -X utf8 "$r/probe_dgpst_self_calibrated_color.py" $b "$b/dgpst-self-color-recheck-a"
& $py -X utf8 "$r/probe_dgpst_self_calibrated_color.py" $b "$b/dgpst-self-color-recheck-b" --reverse
~~~

继续投入的依据应是新的普通参考观测线索，能在相近视觉变化的真实换灯和作者调色中，分别支持少误染与有效迁移。前置小试先固定这两类对照，再判断该线索能否给出更可靠的方向和幅度。稳定版 1.3 和课程候选可照常使用。跨场景画质目标仍待开发、独立评价、视频和候选交付。
