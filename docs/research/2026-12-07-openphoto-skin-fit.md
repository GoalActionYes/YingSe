# OpenPhoto 的拟合期肤色约束与普通双图参考调色

## 事前协议

在真实作者对照中，已知主体位置仍不足以让旧结果生成正确的色彩变化。OpenPhoto 同时最小化参考色差、参数偏离和目标肤色自身的色度变化，并对背景、衣物等共享区域加约束。它重新拟合调色参数，适合检查把保色前移到拟合过程中是否有净收益。使用公开原版 OpenPhoto 的匹配、显色和自动遮罩模块，依赖与模型留本机。 [已有分区失败](2026-12-06-region-neutral-offset.md) · [开源固定版本](https://github.com/ANTIANT1/OpenPhoto/tree/87fbbd2df303613cb2585a5d855d26d73d6a110c)

- 固定 Gold 200 室内外与 REPID 0804、1831 四个已有作者方向。每方向使用两份参考（未编辑、有意编辑）与同一张目标原片。自动遮罩只读取输入图片。目标答案和人工测区只在所有输出落盘后评分。使用既有 13 号和已知完整参考前后重放作历史对照。
- 候选使用 OpenPhoto 原版拟合、官方模型和后期渲染。对照沿用相同的参考统计、区域约束和参数范围，在拟合及渲染传入空肤色保护。两组原生产出均用 100% 参数强度，然后统一使用映色的 80% 成片合成，以便沿用既有真值。该对照测肤色保护整体的净影响，包含拟合约束和对应的渲染保护。另跑同图输入作为负例。固定单线程推理和最小二乘预算。
- 沿用原协议门槛。各区成片绝对误差 ≤3 RGB8，可测风格方向投影 75%–125%。开、关及增量联合通过至少 3／4，且需要比无保护对照至少多通过一组。没有新增明显退化。观察各脸颊、浅色背景、同图保持及作者风格衰减，四组分别列出。上述只用于筛查，正式独立画质和视频要求仍按原目标。
- 使用现有 OpenCV、SciPy 与隔离依赖目录。远程下载上限 160 MB，实际出图预算 5 分钟。若依赖无法在预算内就绪或联合结果不过，留版本、适用范围及实际失败对照，停止接入。未提交原版 GPL 源码、模型或媒体，只留本项目的验证桥接和数值。




## 实际结果

带肤色保护、关闭保护和 13 号均为 0／4。已知参考实际编辑前后的离线重放为 4／4。固定版本的自动保护没有达到继续接入的门槛。 [四方向实际成片](../../outputs/adaptive-reference-20261113/openphoto-fit-20261207/forward/comparison.png)

表中两组读数均按关闭保护到开启保护的顺序排列。第一列误差取未编辑参考的输出与原片间的平均绝对差。第二列取输出两态差在已知作者变化方向上的投影，100% 代表该方向的幅度一致。跨场景的基础色偏仍需由第一列独立检验。

| 已有方向与测区 | 未编辑时的误差，RGB8 | 作者变化的方向响应 | 自动人脸数 |
| --- | ---: | ---: | ---: |
| Gold 200 室内，中性色 | 15.43 → 15.43 | 112.8% → 112.8% | 0 |
| Gold 200 室外，中性色 | 16.31 → 15.18 | 91.1% → 90.1% | 1 |
| REPID 0804，脸部 | 18.93 → 18.93 | 91.7% → 91.7% | 0 |
| REPID 1831，脸部 | 12.95 → 12.90 | 73.4% → 56.2% | 3 |

室内样片和 REPID 0804 均无可用的自动脸部保护，两臂对应输出逐字节一致。REPID 1831 有实际面部遮罩，但保护只少了约 0.05 RGB8 的未编辑脸部误差，脸部作者变化的误差则从 4.77 增至 8.24 RGB8。背景的有意变化仍有 84.0% 的响应，未编辑背景已有约 18.37 RGB8 的误差。同图负例的整图平均误差最高为关闭保护组的 0.52 RGB8，两组轻微变化均保留在记录中。

该结果覆盖公开版中同时开启拟合肤色约束和渲染保护的组合。区域分析对漏检有影响。已检出的 REPID 1831 仍丢失有意暖调，单纯提高人脸检出率无法解释该样片的失败。停止接入这一配置。后续竞品比较继续使用同一目标、同一参考，分别报告现场光引入的误染和有意风格的传递。四组是已消费的作者开发样片，正式验收清单保留封存。

## 复现

Windows 隔离环境使用 OpenCV 4.11.0、NumPy 1.26.4、SciPy 1.16.3、MediaPipe 0.10.21、imagecodecs 2025.3.30。OpenPhoto GPL-3.0 原源码、官方模型及新下载依赖共 128,703,915 字节，保留本机。原生子进程由脚本指定依赖搜索路径，避免把已有 TensorFlow 环境加载进 MediaPipe。当前 MediaPipe 运行时要求模型位置可由 ASCII 路径访问，本机使用指向原模型目录的 junction。首次建立环境时查明了路径和依赖冲突，正式正序和反序分别完成于 95.03 秒、87.75 秒，包括推理、成片和评分。两次成片、并排图和数值回执的哈希一致，独立从落盘图重新计算了 16 项关键读数。

按固定清单的 OpenPhoto 提交、文件 Git blob 和下载模型哈希准备 `upstream` 与 `models`，将清单复制为 `$toolkit/manifest.json`。 [准备清单](2026-12-07-openphoto-skin-fit-inputs.json)模型、输入和完整成片均保留本机。回执 SHA-256 为 `7b4ca2fd82729b1568712dadb0c063ebebff34013542938a9e44a26d51730933`。 [输入版本与机器可读回执](../../outputs/adaptive-reference-20261113/openphoto-fit-20261207/forward/evidence.json)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$toolkit = "$b/openphoto-fit-20261207"
$models = Join-Path $env:TEMP 'yingse-openphoto-models-87fbbd2'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 'experimental/adaptive-reference-20261113/probe_openphoto_skin_fit.py' $b $toolkit $models "$toolkit/replay" --reverse
~~~
