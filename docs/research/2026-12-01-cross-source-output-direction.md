# 跨来源的颜色方向校准减轻底色偏差，也削弱了暖调

对正常 13 号成片的 RGB 增量拟合固定校准矩阵。每次用两个开发来源拟合，第三个来源用不同的实拍素材出图。留出的 Gros 人像在不应改色时最坏区域偏差从 16.42 降至 2.66 RGB8。但暖灯条件下右颊只保留约 10% 的有意暖调响应，三个来源的九个风格组合均未完整通过。结束这套固定输出校准。[事前协议](../../experimental/adaptive-reference-20261113/cross-source-output-direction-protocol.md) · [分折矩阵、哈希和结果](2026-12-01-cross-source-output-direction-evidence.json)

## 实际试验

沿用正常双图入口的 24 张 13 号原尺寸 PNG 和 80% 强度。矩阵对成片减目标所得的 RGB 增量做线性变换，取整前加回目标。与过去离线重放同灯开关差的试验相比，这次使用正常成片相对目标的变化。每折的同一个矩阵用于所有画面位置、参考灯档和配方。对角臂用相同损失但只准各通道单独缩放，完整矩阵允许混合通道。训练目标为两个来源内原有未调参考与同款配方的真实画面控制，损失为加权三通道平方误差之和，另以 16 乘离恒等矩阵的平方距离。第三个来源的目标答案、区域及编辑开关用于生成后的离线评分，不进入对应矩阵。三组素材与三款配方均已参与开发。[原图与 13 号基线身份](2026-11-30-partial-palette-transport.md) · [过去的旧响应增益实验](2026-11-30-target-anchored-response-gain.md)

| 结果 | 全部风格完整通过 | Gros 最坏未调参考偏差 | Gros 右颊暖灯有意暖调 |
| --- | ---: | ---: | ---: |
| 13 号 | 0／9 | 16.42 RGB8 | 63% |
| 13 号统一减半 | 0／9 | 8.24 RGB8 | 31% |
| 拟合逐通道 | 0／9 | 2.80 RGB8 | 9% |
| 拟合完整矩阵 | 0／9 | 2.66 RGB8 | 10% |
| 等整体改色量缩放，离线诊断 | 0／9 | 2.81 RGB8 | 10% |

暖调的幅度门槛是 75%–125%。MIT 左墙两档未调参考原偏差为 12.83／15.68 RGB8，完整矩阵降为 1.47／2.70，却只能恢复有意暖调幅度的 14%／16%。冷调和暗部提亮也保留了未通过分项。所有受测矩阵同图逐像素保持。[人像实际图板](../../outputs/adaptive-reference-20261113/cross-source-output-direction-a/gros/golden-hour.png) · [MIT 实际图板](../../outputs/adaptive-reference-20261113/cross-source-output-direction-a/mit/golden-hour.png)

## 等改色量与失败边界

EGM 复核指出，统一减半与完整矩阵的整体改色量可能相差很大。补做每张图独立计算的等改色量对照，用同一个比例缩放该图旧增量，使取整和裁切前的 RGB8 增量 RMS 与完整矩阵相同。比例为 0.165–0.351。Gros 右颊暖灯响应仍约 10%，MIT 左墙分别为 15% 和 21%。这个对照使用完整矩阵作为幅度参照，仅用于定位退化。完整矩阵的最大奇异值在三折为 0.700–0.894，因而所有方向总体都被压小，只是比例不同。它在个别区域比等量缩放更能保色，但没有通过暖调和总体门槛。已有逐通道、等整体改色量及完整矩阵均无法形成完整收益，原门槛无需另立解释。

另查到较早的噪声试验。相机图上同类通道高频能量与信号比曾在 PNG 区分程序加蓝和真实蓝灯，JPEG 或缩小后数字加蓝全部误判。本轮的红蓝噪声提案据此在执行前停止，未新增该类实验。固定矩阵的限制与噪声试验不同。矩阵能重组已有增量，无法凭空产生旧成片没有的区别。后续优先验证能独立提供编辑方向的输入线索，并再用有目标预期的彩色人像及强风格反例检查。[旧噪声结果](2026-11-20-blue-reference-noise-cue.md) · [三组暖灯与后期重叠基线](2026-11-30-global-warm-light-look-overlap.md)

## 复现

两遍主运行耗时 70.74 和 76.89 秒。48 张候选、6 张同图、9 张图板和 3 份报告逐字节一致。另核对矩阵正规方程，从落盘 PNG 复算 132 项独立检查，并生成 24 张等改色量对照。已有工作台四项测试通过。本轮未更新软件、启动新模型训练、采集独立评估、取得真人自然评价或验证视频。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_cross_source_output_direction.py $base "$base/openstill-look-intake-source" "$base/cross-source-output-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_cross_source_output_direction.py $base "$base/openstill-look-intake-source" "$base/cross-source-output-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_cross_source_output_direction.py "$base/cross-source-output-new-a" "$base/cross-source-output-new-b" $base "$base/openstill-look-intake-source" "$base/cross-source-output-new-audit"
~~~
