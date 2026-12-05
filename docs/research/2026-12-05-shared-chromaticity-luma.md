# 配平共同色度后，参考误压暗减轻，调色未达门槛

复印室压力例里，13 号的整图 RGB 误差为 28.62，Y′ 偏移为 30.42，去掉 Y′ 后的三通道残差均值为 3.30。把参考 Y′ 完全替换成目标 Y′，整图误差降为 4.37。只用两张图共有色度的参考亮度重新配比，误差降为 13.22。两种干预保持完整参考 Cb／Cr 通道和空间渲染。结果把本例的主要误压暗定位到参考亮度统计，同时证实直接替换该统计还会损失有意的明暗变化。 [事前协议](../../experimental/adaptive-reference-20261113/shared-chromaticity-luma-protocol.md) · [实际成片](../../outputs/adaptive-reference-20261113/shared-chromaticity-luma-20261205-c/compare.png) · [旧压力对照](2026-12-05-equalizer-reference-identifiability.md)

候选用线性 RGB 的通道比例定位共同色度。参考亮度按目标在这些格里的像素占比重加权。无共同支持的部分，按同一目标的原亮度计数。全图共用一份重新计数的 Y′ 直方图，Cb／Cr、80% 强度以及模型权重均与 13 号相同。压力例有 6 个符合预设的共同格，覆盖目标 91.8%。这个数字只反映颜色比例，有共同颜色的区域未必是同类物体或受同样照明。 [基础模型和直方图控制方法](https://openaccess.thecvf.com/content/CVPR2026/papers/Galor_Hist2Style_Histogram-Guided_Stylization_with_Bilateral_Grids_CVPR_2026_paper.pdf)

| 结果 | 13 号 | 直接用目标 Y′ | 共同色度加权 |
| --- | ---: | ---: | ---: |
| 复印室有界参考压力例，整图 MAE | 28.62 | 4.37 | 13.22 |
| 同例，整图 Y′ MAE | 30.42 | 2.07 | 14.94 |
| 8 个跨房间草叶方向，完整通过 | 0／8 | 0／8 | 0／8 |
| 4 个原作者编辑方向，完整通过 | 0／4 | 0／4 | 0／4 |
| 6 个有意全图曝光方向，整图增量幅度达到 75%–125% | 2／6 | 0／6 | 0／6 |

在室内人像的雪地作者编辑中，共同色度版的应保色区误差从 33.24 降为 6.73，右脸颊误差从 27.30 降为 11.18。应改色区沿预期方向的响应从 44.1% 降为 3.5%。在复印室的雪地参考里，候选减少误染，但风格响应仍略反向。在雪地目标借草叶参考的原作者对照中，应改色区由 24.25 恶化到 32.04 RGB8，触发严重退化门槛。全图曝光控制里，原版通过的两个方向由预期的 91.5%／120.6% 变成 62.5%／63.7%，因此不能把整体误差下降解释为画质升级。 [各区域和归档输出](2026-12-05-shared-chromaticity-luma-evidence.json)

本轮结束这套固定色度配比。保留验证结果作为分离参考亮度和作者意图的对照。后续能进候选的办法还需要独立线索，支持在修正误压暗时保住有意明暗，以及选择性调整的方向与幅度。既有独立评估、主观自然度和视频门槛仍待实际完成。

## 本机复现

正反序分别用时 72.69 和 71.84 秒，共 160 张 PNG 和完整数值报告逐份同哈希。独立从 PNG 复算 1,152 项区域误差和 342 项方向幅度，另核对压力例的两个作者答案与实际候选的误差。5 项直方图和 4 项工作台回归通过。完整成片保留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_shared_chromaticity_luma.py" $b "$b/shared-chromaticity-luma-repro-a"
& $py -X utf8 "$r/probe_shared_chromaticity_luma.py" $b "$b/shared-chromaticity-luma-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_region_histogram.py'
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~

沿用[既有 Python 环境](2026-12-05-equalizer-embedded-delta.md#复现与复核)。只读取已冻结的开发素材，未触及独立素材和模型权重。
