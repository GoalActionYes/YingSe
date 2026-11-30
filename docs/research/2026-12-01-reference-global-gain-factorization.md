# 分开处理整体冷暖改善了轻暖调传递，也放大了实拍偏色

把现有 13 号的明暗保留，另算颜色。目标和参考各自用中等亮度的有效像素估计整体红绿、蓝绿比例。先让参考中的整体色比对齐目标，交给冻结 13 号生成局部颜色，再将原来测得的整体冷暖差按 80% 加回。候选借普通两张图推理。参考材料、拍摄状态和有意编辑都可能影响加回的色比。 [事前协议](../../experimental/adaptive-reference-20261113/reference-global-gain-factorization-protocol.md) · [原有五状态成片](2026-12-01-clemons-frontal-warmth.md)

## 轻暖调确实传得更一致

两组 Clemons 的开关参考，在两个目标上共 20 对。候选内部对齐后的开关图平均 RGB 差，从对齐前的约 2.49 降到每对 0.068–0.153 RGB8。它们还原的是已知的统一增益，真实照片上的角色与实验构造见原协议。实际候选成片里，暖调检查从 **12／50 → 40／50**，新增通过 33 项，也丢失 5 个过去通过的项目。

Gros 09 组右颊的暖调幅度从原来 41.2%–131.5% 收窄至 109.4%–125.4%。真实作者 Mairi 开关在三处脸颊的 `R−B` 中位增量，由 `+3、+4、+4` 变成 `+4、+4、+5` RGB8，三处归一线性暖色方向保持，共用有效像素覆盖 100%。实际作者参考的内部对齐差仍有 1.84–1.98 RGB8，作者编辑不能等同于实验中精确给定的单一增益。 [Gros 五状态成片](../../outputs/adaptive-reference-20261113/reference-global-gain-factorization-a/clemons/gros-09.png) · [Mairi 实际成片](../../outputs/adaptive-reference-20261113/reference-global-gain-factorization-a/author/gros.png)

## 同样的处理放大了实拍颜色漂移

| 目标／参考拍摄组 | 未编辑状态下的脸颊最坏色度差，13 号 → 候选 | 右白幕最坏色度差，13 号 → 候选 |
| --- | ---: | ---: |
| Gros／09 | 14.52 → 18.83 | 5.91 → 14.32 |
| Gros／10 | 13.26 → 13.89 | 4.94 → 11.35 |

单位为 RGB8，按未编辑参考各实拍状态两两比较。各处亮度继续采用原 13 号，该差主要衡量新色度处理。两组源照片的曝光、自动白平衡和现场布光均有可能变化，不能由这些数值反推其中哪个是主要来源。候选的整体增益在 Clemons 最坏一张参考中造成约 31.5% 的像素触发规范化输入裁切，输出再加回整体增益时，最高约 25.4% 的像素触发裁切。保留这些对照，避免把整体颜色加回理解为无损处理。

旧统一工作台的 20 个组合仍无一完整通过。新增 12 个通过分项，丢失 20 个已过分项。研究例总计 124 张成片，108 张实际用候选颜色，16 张按预定规则回退。Clemons 和 Mairi 的 44 张均采用候选。16 张回退来自旧工作台，照样计入原门槛。 [旧工作台人像对照](../../outputs/adaptive-reference-20261113/reference-global-gain-factorization-a/workbench/skin/3-from-2/comparison.png)

停止把两图整体色差直接加回成片。分开处理可以改善部分有意暖调的幅度，但目前的整体量同时带入了实拍状态的变化。下一条候选须用独立于两图整体色差的证据决定该加回多少，并同时保护白幕、肤色及既有风格。原 13 号空间调色和普通 CUBE 的边界继续按现有软件说明。此轮为已用开发材料上的研究出片，尚无独立图片效果、真人偏好或视频通过结论。

## 核验与复现

两遍约 148.78 秒、138.85 秒，134 份文件逐字节一致。24 个目标与参考集合逐一复现首张冻结基线并逐像素检查同图。独立读取 124 张候选原尺寸 PNG 与基线，核对回退像素、颜色结果和最大逐像素 Y′ 差 0.4998 RGB8。复算全部 Clemons 脸颊与白幕状态对、暖调开关和 Mairi 三处脸颊。原工作台 4 项相关测试通过。 [逐项结果与哈希](2026-12-01-reference-global-gain-factorization-evidence.json)

使用既有工作台与固定输出归档，选择空的本机目录。成片、真实人像和全量回执留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$a = "$base/reference-global-gain-factorization-replay-a"
$b = "$base/reference-global-gain-factorization-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_global_gain_factorization.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_global_gain_factorization.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_global_gain_factorization.py $base $a $b "$base/reference-global-gain-factorization-replay-audit.json"
~~~
