# 参考脸颊确实变暖，脸外改动让完整出片出现相反响应

Tim 的简化版在参考本身两颊都变暖。13 号只接收参考脸部的版本差时，两个目标的三处脸颊都同向加暖。只接收脸外的版本差时，三处脸颊变亮，线性红蓝比却下降。作者白平衡对照 Mairi 的脸部和脸外两路在 13 号均带来暖色。分开看两块来源能解释为什么 Tim 的完整参考会让浅幕变暖、目标脸颊却未出现可测的同向暖色。 [上一轮实际成片](2026-12-02-warmer-author-choice.md) · [事前协议](../../experimental/adaptive-reference-20261113/author-face-response-protocol.md)

## 参考脸自身怎样变了

沿用四张有哈希登记的 sRGB 成片，按各自第一版的可见结构固定两颊、额头、衣物、背景和面部邻域。Tim 两张图的中心梯度余弦为 0.992，Mairi 两张图也通过原几何门槛。分区只用于观察和合成。Tim 的复合显影包含色彩平衡、色调映射及细节处理变化。Mairi 是从窗框改到灰墙取白平衡后作者保留的版本。两组照片均用于开发。 [作者白平衡对照](2026-12-01-portrait-white-balance-choice.md)

| 参考版本差 | 左脸颊 | 右脸颊 | 额头 | 衣物 | 背景 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tim 简化版相对首版 | +0.216 | +0.215 | +0.283 | +0.270 | +0.574 |
| Mairi 灰墙取样相对窗框取样 | +0.111 | +0.073 | +0.094 | +0.130 | +0.135 |

数值为共同未裁切像素的线性 `log(R/B)` 区域配对中位差，正数表示红相对蓝的比值增大。全部框的位置独立朝四个方向移动 2 像素后方向保持，两组两颊也继续满足 RGB8 红减蓝与线性色度同号。Tim 两侧参考脸颊亮度只上升 5.3–5.6 RGB8，背景测区上升 15.8 RGB8。该结果是两张已发布成片之间的实测变化。 [Tim 源图测区](../../outputs/adaptive-reference-20261113/author-face-response-a/comparisons/tim-regions.png) · [Mairi 源图测区](../../outputs/adaptive-reference-20261113/author-face-response-a/comparisons/mairi-regions.png)

## 哪些改动传到了目标脸

把两张参考的完整 RGB8 像素差原地拆成脸部与脸外两份，面部轮廓向内羽化。两个分量相加逐像素还原完整变化，包含原有的亮度、色度和局部对比。基准、完整第二版和两张合成参考分别走工作台正常入口，统一 80% 强度和默认微调。目标测量使用四张出片共同位于 16–239 区间的像素，绝对值至少为 0.01 且 RGB8 红减蓝同向变化至少 1 码值时，才记为达到方向门槛。这个共同区域与旧两臂的分母有区别。

| 参考对照与目标脸颊，13 号 | 只给脸部改动 | 只给脸外改动 | 给完整参考 |
| --- | ---: | ---: | ---: |
| Tim → Gros 左颊 | +0.057 | −0.039 | −0.007 |
| Tim → Gros 右颊 | +0.063 | −0.054 | −0.018 |
| Tim → Linus 脸颊 | +0.036 | −0.024 | −0.002 |
| Mairi → Gros 左颊 | +0.024 | +0.065 | +0.082 |
| Mairi → Gros 右颊 | +0.025 | +0.067 | +0.088 |
| Mairi → Linus 脸颊 | +0.022 | +0.060 | +0.077 |

Tim 的 13 号脸外臂使目标脸颊亮度上升 14.7–17.4 RGB8，与完整臂的 14.5–16.9 接近。脸部臂使同一测区亮度变化不到 0.6 RGB8，同时带来各处的同向暖色。Gros 双浅幕的暖色主要随脸外臂，撤去这一路会明显削弱浅幕暖色。Mairi 同样由脸外给到较多暖色。稳定 1.3 在 Tim 给 Gros 调色时也有类似方向差，给 Linus 调色时脸外臂同向变暖。稳定版的 Mairi 脸部臂三处无可测响应。全部结果保留在数值回执中。 [Tim 到 Gros 的四臂](../../outputs/adaptive-reference-20261113/author-face-response-a/comparisons/tim-gros.png) · [Mairi 到 Gros 的四臂](../../outputs/adaptive-reference-20261113/author-face-response-a/comparisons/mairi-gros.png)

两组的脸部像素差分别只贡献参考整体绝对 RGB 变化的 4.82% 和 6.31%。这个比例帮助理解干预规模。两组所测的现象说明 13 号可以对参考脸部有用的信息作出响应，也可能被脸外的改动抵消。可以据此前进一步验证让参考脸部与环境对目标各区域提供不同条件。开发候选依然要从单张参考自动取得条件，同时在实际换灯反例减轻误染，并保留真实作者的暖色和浅幕风格。现有手工轮廓和作者前后图只用于此次诊断。

## 验证与复现

两遍正常运行分别为 87.26 和 87.17 秒。53 个文件逐字节一致，包括 32 张正常导出和 4 张同图导出。两个来源的基准版、完整第二版和同图均与历史对应成片哈希一致。另复核 10 个源图测区、输入拆分的逐像素加和，以及按线性通道乘积比复算的 168 个成片色度对比。EGM 复核要求区分参考脸部的实测色度、保留作者复合编辑、两种分量的面积与码值量、以及当前四臂的共同支持。照片和完整输出只保留本机。 [数值、图板和哈希](2026-12-02-author-face-response-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY='127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS='2'
$a="$base/author-face-response-a"
$b="$base/author-face-response-b"
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_author_face_response.py'
& $python $script $base $a
& $python $script $base $b
& $python $script $base $a --repeat $b
~~~
