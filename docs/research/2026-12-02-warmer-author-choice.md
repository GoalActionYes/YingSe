# 两组真实作者显影补出人像暖调的正反例

用两组作者发布的前后版本给同样两张人像调色。Popanz 明确标注的「稍暖版」，在稳定版 1.3 与研究版 13 号都带来了脸和浅幕可测的加暖。Tim 的简化显影整体更暖且更亮，13 号在目标整图及 Gros 浅幕延续了暖色，但三处脸颊的线性红蓝比均未同向。单看整张输出或直接相减 RGB8 的红蓝差，会漏掉这项退化。 [实验协议](../../experimental/adaptive-reference-20261113/warmer-author-choice-protocol.md)

## 核实输入和作者实际改动

两组原片的拍摄者均在原主题标注 CC BY-SA 4.0。回复的导出和设置沿用论坛用户贡献条款，在本机非商业研究中使用。共取得四张 JPEG 和四份 XMP，合计 2,901,282 字节。四张 JPEG 的 SHA-1 与原发布地址相符，按各自的 ICC 转入 sRGB。两组都通过预定几何检查。 [Popanz 作者版本与设置](https://discuss.pixls.us/t/variable-lighting-workflow/53701/20) · [原片许可](https://discuss.pixls.us/t/variable-lighting-workflow/53701) · [Tim 首版](https://discuss.pixls.us/t/portrait-at-a-live-statue-fair/61227/6) · [Tim 简化版](https://discuss.pixls.us/t/portrait-at-a-live-statue-fair/61227/7) · [原片许可](https://discuss.pixls.us/t/portrait-at-a-live-statue-fair/61227) · [论坛贡献条款](https://discuss.pixls.us/tos)

| 来源 | 图像匹配和设置 | 两版可实测的区别 |
| --- | --- | --- |
| Popanz 的室外建筑 | 2000 × 1283，中心梯度余弦 0.9987，估计平移小于 0.01 像素。嵌入 XMP 与同帖侧车均指向 P1020943.RW2，JPEG 内缺少有效编辑历史 | 侧车的色温参数改变，出现第三个曝光实例，蒙版历史也有变化。两张发布图确实不同，无法逐模块归因 |
| Tim 的人像 | 1319 × 1980，中心梯度余弦 0.9916，估计平移小于 0.02 像素。内嵌有效历史与各自侧车相符 | RGB 色彩平衡参数改变，简化版去掉了 diffuse 和 filmic RGB 实例。两份相机白平衡参数未出现差异 |

在两端共同未裁切像素上，Popanz 暖版的整图 `log(Rlinear/Blinear)` 配对中位变化为 +0.258，亮度中位变化为 −5.23 RGB8。Tim 简化版为 +0.230、+10.84 RGB8。Tim 的方向来自照片测量，原帖未把简化版标为「加暖」。它反映真实复合显影选择。

## 两版软件实际导出

每次输入单张参考和单张目标、固定 80% 强度及默认微调、导出原尺寸 PNG。两位作者均无针对目标的预期成片，本轮衡量变化方向、区域协同和原片偏离。下表为色度方向，各数是同一目标换参考后共同有效像素的线性红蓝比对数变化。绝对值小于 0.01 或与 RGB8 红蓝差不同号会保留为未达到预定方向信号。原片亮度偏差等完整数值另见证据。

| 参考变化 | 软件 | Gros 左颊／右颊 | Gros 左浅幕／右浅幕 | Linus 脸颊 |
| --- | --- | ---: | ---: | ---: |
| Popanz 暖版 | 稳定 1.3 | +0.162／+0.150 | +0.134／+0.130 | +0.115 |
| Popanz 暖版 | 13 号 | +0.077／+0.074 | +0.077／+0.050 | +0.074 |
| Tim 简化版 | 稳定 1.3 | −0.041／−0.116 | +0.112／+0.116 | +0.161 |
| Tim 简化版 | 13 号 | −0.007／−0.018 | +0.101／+0.098 | −0.002 |

Popanz 对照的五处脸和浅幕在两版都保留有意加暖方向，13 号的幅度比 1.3 小。Gros 的两颊在两版都有明显原片亮度误差，例如右颊在 13 号约为 5.5–6.0 RGB8，在稳定版约为 30.4–30.7 RGB8。Tim 对照里 13 号的两处浅幕加暖，但 Gros 两颊的亮度中位上升约 14.5–14.8 RGB8，红减蓝码值也增加 8。用线性红蓝比衡量时，两颊缺少同向暖色，其中右颊达到反向量级。这个反例要求下一版在肤色和浅幕各自评估色度，另测曝光。它也让已有程序暖色和 Mairi 轻暖对照之外，多了一组真实作者选暖的正例。 [Popanz 参考对照](../../outputs/adaptive-reference-20261113/warmer-author-choice-final-a/comparisons/warm-gros.png) · [Tim 参考对照](../../outputs/adaptive-reference-20261113/warmer-author-choice-final-a/comparisons/portrait-gros.png)

这两组用于开发，不能作为真实换灯对照或独立画质验收。Popanz 和已登记的 Todd 显影使用同一原片，归在同一拍摄来源。下一版选型应同时保留 Popanz 的暖色响应和 Tim 的脸部反例，并用原有实际变灯负例检查误染。已用的两个目标不进入最终独立评估。 [同一原片此前的 Todd 显影](2026-11-25-variable-lighting-author-warmth.md)

## 复现

依原帖取得两组 JPEG 和设置，保存为 `warm-base`、`warm-edit`、`portrait-complex`、`portrait-simple`，扩展名分别为 `.jpg` 和 `.xmp`。脚本校验全部原文件的哈希。照片、编辑设置和完整成片保留本机。 [固定下载地址、哈希与分区数值](2026-12-02-warmer-author-choice-evidence.json)

两遍正常运行用时 54.79 和 54.37 秒，各 31 个文件逐字节一致，包含 16 张正常导出、4 张同图导出、6 张规范化输入、4 张图板和结果回执。四张同图逐像素保持。用通道乘积比从落盘图独立复算 28 项输出测区，并复查每个共同有效区域的像素数量。EGM 复核要求补核 JPEG 声明的原片标识，区分没有编辑历史和历史一致，并明确真实作者前后版本只用于固定方向对照。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY='127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS='2'
$source="$base/warmer-author-choice-source"
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_warmer_author_choice.py'
& $python $script $base $source "$base/warmer-author-choice-final-a"
& $python $script $base $source "$base/warmer-author-choice-final-b"
& $python $script $base $source "$base/warmer-author-choice-final-a" --repeat "$base/warmer-author-choice-final-b"
~~~
