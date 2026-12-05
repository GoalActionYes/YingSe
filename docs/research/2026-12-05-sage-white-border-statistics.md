# 白边参与颜色统计会改变画面，统一排除仍未达标

在三组带展示白边的普通 JPEG 上，把成对白边仅从 13 号的颜色直方图输入中排除。正常上传、目标空间输入、80% 强度及全尺寸 PNG 导出沿用原路径。河岸人像同时降低了脸部和浅色误差，湖边和海岸两组的这些区域更差。限定的诊断门槛通过 1／3，完整画质门槛通过 0／3。结束这套固定统计规则。 [事前范围](../../experimental/adaptive-reference-20261113/sage-white-border-statistics-protocol.md) · [上一轮公开成片对照](2026-12-05-sage-gallery-colour-replay.md)

| 场景 | 排除的白边来自 | 内容区误差 | 脸部误差 | 浅色区误差 |
| --- | --- | ---: | ---: | ---: |
| 湖边人像 298 | 目标 | 14.75 → 16.46 | 61.27 → 69.91 | 15.34 → 15.50 |
| 海岸人像 867 | 目标 | 20.57 → 26.14 | 26.97 → 34.09 | 19.35 → 27.08 |
| 河岸人像 956 | 目标和参考 | 37.70 → 35.18 | 24.59 → 22.60 | 48.95 → 44.51 |

误差以 RGB8 平均绝对差计，相对于发布者展示的 80% 合成成片。表中内容区排除了白边本身，因此仍可看到从统计传到画面内部的变化。湖边肤色沿展示方向的投影从 −6.6% 变为 −21.1%。河岸肤色从 33.1% 上升到 38.4%，仍低于已有门槛 75%。作者选图及网页展示影响参考范围；本项目没有该画廊的人类美学评价。 [本机湖边反例](../../outputs/adaptive-reference-20261113/sage-white-border-statistics-20261205-b/298/compare.png) · [本机河岸对照](../../outputs/adaptive-reference-20261113/sage-white-border-statistics-20261205-b/956/compare.png)

## 输入和输出边界

白边判据在八张画廊目标、八张参考中命中三张目标和一张参考。运行时缓存记录核验了三组完整目标尺寸，以及各自进入统计的目标和参考尺寸。两组 MIT 真白墙对照及另外五组未触发画廊样例，比较前后都逐像素一致。十次同图保持通过。另有单边、全白、过窄、不对称和软过渡对照。规则也会命中两侧恰好有整齐白块的合成画面。相同的像素排列既可能是附加白边，也可能来自原场景。

河岸一组的目标和参考都排除白边，当前对照无法将它的收益归给某一侧。两张只改目标统计的案例出现内容区域和脸部退化。暂时保留原输入的空间和跨场景判断能力，既有白边案例供后续检测模型是否把目标与参考的非内容区域当成风格。软件完整画质目标继续关注肤色、白墙和应有风格的联合表现。

## 工具与复验

使用冻结 13 号和隔离的正常 HTTP 工作台，两轮正反序约 45 秒。结果及 25 张 PNG 逐字节一致。另复算 46 项区域评分，核对所有未触发导出及同图。作者结果只用于落盘之后的评分。资料和完整图片保留本机。 [数值、尺寸及复验](2026-12-05-sage-white-border-statistics-evidence.json) · [既有工作台环境](2026-12-05-sage-gallery-colour-replay.md#复现和来源)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$source = "$b/sage-gallery-source-20261205"
$prior = "$b/sage-gallery-colour-replay-20261205-b"
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_sage_white_border_statistics.py" $b $source $prior "$b/sage-white-border-statistics-new-a"
& $py -X utf8 "$r/probe_sage_white_border_statistics.py" $b $source $prior "$b/sage-white-border-statistics-new-b" --reverse
~~~
