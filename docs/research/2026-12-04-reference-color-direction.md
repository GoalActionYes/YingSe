# 让成片颜色朝参考近邻移动，仍未改善跨场景调色

这轮只用普通输入图与 13 号的正常导出，检查一种自动修正。根据同亮度查询点计算色度到参考的最近距离，若变化把目标颜色推得更远，且原方向背离最近的参考颜色，则把该分量反向。20 个固定开发组合 **新增完整通过为零，新增通过分项为零，原通过分项失守三项**。雪景天空几乎未触发，室内右墙变差，结束此固定方向规则。 [事前协议](2026-12-04-reference-color-direction-protocol.md) · [数值和复验](2026-12-04-reference-color-direction-evidence.json)

## 为什么直接检查成片颜色

旧方法根据目标颜色在参考直方图里给像素降权，曾削弱有意去饱和。本轮先使用原工作台成片，再判断每个像素的色度变化。目标原色度和 13 号预测色度查询参考时，亮度都固定为 13 号输出亮度。只对选中的像素反射原色度向量的一项分量，保持变化长度，再按原定亮度及色域规则转回 RGB8。由参考颜色得到的邻近点属于可计算的普通输入线索。目标的预期成片、人工测区和开关都在预测保存后用于离线评分。 [原参考降权试验](2026-11-20-target-hue-support.md) · [原工作台归档](2026-11-29-warmth-development-workbench.md)

80 张普通开发候选中共有 886,033 个输出像素变化，约占 1.41%。暖墙、暖肤、Film B、无人对照都没有完整通过。Film B 的两个组合丢失了暖灯脸颊的一个原色分项及两个风格分项。另在有同款标准成片的室内和雪景验证：

| 目标区域 | 13 号开态误差 | 修正后开态误差 | 已知风格幅度 |
| --- | ---: | ---: | ---: |
| 室内右墙 | 19.44 | 20.60 | 234% → 268% |
| 室内脸颊 | 9.21 | 9.47 | 68% → 67% |
| 雪景天空 | 27.12 | 27.12 | 106% → 106% |

误差单位为 RGB8 MAE。雪景开态整图只有 15 个像素被改动，天空没有变化。即使一个目标有大量颜色远离参考，基于原色和预测色相对距离的条件也未必会触发。这类接近程度难以判断目标需不需要该色。它不适合作为这套自动修正的依据，后续候选继续用实际换灯、常规全局调色和实拍内容分别校验。 [室内及雪景标准成片](2026-12-04-snow-wheel-cross.md) · [修正后的室内对照](../../outputs/adaptive-reference-20261113/reference-color-direction-verified-a/room/comparison.png) · [修正后的雪景对照](../../outputs/adaptive-reference-20261113/reference-color-direction-verified-a/snow/comparison.png)

## 验证和复现

正序、反序生成的 202 张 PNG 逐文件一致，包括两臂的既有输入成片、候选、同图与对照图。报告及出图回执解析后内容相同，字段顺序随执行顺序变化。8 个实际同图控制逐像素保持。另在旧与新室内开态中分层抽取 64 个像素，直接穷举参考查找，独立复核色度反射及最终 RGB8。已有工作台 4 项测试通过。研究脚本仅对独立本机目录里的正常出片做处理，未接入产品。原算法和训练权重沿用。

复用 [统一工作台](2026-11-29-warmth-development-workbench.md#复现) 的 Python 及 SciPy 环境。以下命令核对已有正常出片和两个真实原生对照的 SHA-256，并在新目录保存两个次序的结果。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_reference_color_direction.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
$frozen = "$base/warmth-development-workbench-b"
& $python $driver $base $frozen "$base/reference-color-direction-new-a"
& $python $driver $base $frozen "$base/reference-color-direction-new-b" --reverse
~~~
