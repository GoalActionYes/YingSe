# 整色域校准使胶片风格更接近作者效果，肤色与浅色材料仍待修正

2026 年 12 月 5 日。对同一个 Film Stock 样式使用整张合成色卡校准。与只用参考照片前后比对拟合相比，白砖墙人像的墙面误差从 **20.59 降至 9.85 RGB8**，脸颊从 **26.18 降至 9.86 RGB8**。暗场人像的浅袖也有改善，仍只带出预期变化的约 40%。两张均未通过原画质门槛。这是已知样式的渲染能力诊断。 [事前协议](../../experimental/adaptive-reference-20261113/film-stock-atlas-protocol.md) · [本机实际成片](../../outputs/adaptive-reference-20261113/film-stock-atlas-20261205-a/compare.png) · [数值与复核](2026-12-05-film-stock-atlas-evidence.json)

## 已知作者怎么调，哪些效果能做出来

用 FFmpeg 写出 117,649 个场景线性 RGB 组合的浮点 EXR。逐点读回与输入完全相同。用已冻结的 darktable 5.6.2 渲染两遍色卡。关态只用已经登记的 Filmic 曲线，开态使用作者公开的八个样式模块。两态均无默认 Sigmoid，显影后关态有 87,377 种不同的 RGB8 颜色。按配对颜色建立固定查表，保留目标原图作关态，使用原 80% 强度和默认手动设置。两份目标的作者开态图和测区仅用于预测出片后的评分。 [样式来源](https://discuss.pixls.us/t/a-style-of-presets-to-share/30053) · [作者样式的旧实际显影](2026-12-05-leniwiec-common-filmic.md) · [场景线性显影的色彩顺序](https://docs.darktable.org/usermanual/5.6/en/overview/workflow/process/)

| 目标测区 | 参考前后拟合误差 | 色卡校准误差 | 色卡的风格幅度 |
| --- | ---: | ---: | ---: |
| 暗场整图 | 6.22 | 4.68 | 47.9% |
| 暗场脸颊 | 10.10 | 7.60 | 45.5% |
| 暗场浅袖 | 26.10 | 20.36 | 39.6% |
| 白砖墙人像整图 | 20.09 | 8.45 | 130.7% |
| 白砖墙人像脸颊 | 26.18 | 9.86 | 114.3% |
| 白砖墙 | 20.59 | 9.85 | 124.5% |

误差单位为 RGB8 MAE，整图与分区均须不超过 3。风格幅度须为 75%–125%。两图关态逐像素保持。白墙和脸颊的风格幅度进入范围，颜色成分仍有明显误差。暗场浅袖的色差缩小，但没有把明显的冷色风格传足。

## 为什么先查显影上下文

色卡颜色覆盖到的目标区域差异很大。白墙有 126 个、暗场浅袖有 127 个像素距最近色卡颜色不超过两个 RGB8 欧氏距离单位。只看这些本来就接近色卡的像素，误差仍为 9.95 与 20.30 RGB8，和没有近邻的部分相近。因此，仅增加色卡密度没有直接证据能消除关键分区误差。精确同色像素分别只有 3 与 6 个，数量不足以证明严格同色时的普遍结果。

色卡只经过 EXR 的颜色输入和 Filmic 基线。原始 RAW 底图还有曝光与相机色彩校准，且两张照片的色彩校准参数不同。该差异已通过私有库和渲染日志核对，尚未单独做因果验证。下一项有依据的开发对照是固定同一配方和样本，验证能否在同一线性输入状态下复用作者操作。这样可在投入新模型前，确定这些肤色与浅色材料能否用一致的渲染表达出来。普通两图怎样识别这个操作仍是单独的目标。

## 复验

两次完整运行约 30 秒和 10 秒。EXR、色卡像素文件、四张候选成片、图板及评分回执一致，共每遍 8 个登记产物。独立从落盘图复算六项开态误差和风格幅度，并复核近邻颜色覆盖。4 项既有工作台测试通过。本机保留原件、作者配置、完整图像和私有数据库。

沿用 [Film Stock 的本机环境](2026-12-05-leniwiec-common-filmic.md#复现与核验)。研究输出根需映射到一段全 ASCII 的路径，以下以 `Q:/` 为例。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$cli = 'Q:/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe'
& $py -X utf8 "$r/probe_film_stock_atlas.py" 'Q:/' $cli 'Q:/film-stock-atlas-repro-a'
& $py -X utf8 "$r/probe_film_stock_atlas.py" 'Q:/' $cli 'Q:/film-stock-atlas-repro-b' --reverse
& $py -X utf8 -m unittest test_warmth_development_workbench
~~~
