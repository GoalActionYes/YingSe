# 降低暗部色度权重后，暖调响应变强，基础偏色加重

在既有 8 个实拍方向中，用普通工作台走上传、分析和 PNG 导出。保持 13 号权重、目标统计、参考亮度直方图及 80% 强度，只降低接近黑位的参考像素在 Cb／Cr 直方图中的权重。候选 0／8 个方向完整通过。原来通过的 17 项失守，另按误差或漂移的变化计，有 42 项增加超过 1 RGB8。结束这一固定暗部权重规则。[事前协议](../../experimental/adaptive-reference-20261113/reference-shadow-chroma-protocol.md) · [逐区数值及哈希](2026-12-04-reference-shadow-chroma-evidence.json)

| 屏幕补光第 2 段的基础实拍 | 13 号 | 暗部降权 | 固定减半 |
| --- | ---: | ---: | ---: |
| 未编辑参考使右脸颊偏离原色，RGB8 | 48.96 | 50.37 | 24.43 |
| 未编辑参考使右白幕偏离原色，RGB8 | 78.49 | 81.25 | 39.11 |
| 参考加暖后传到右脸颊的风格增量 | 37.8% | 62.0% | 19.0% |
| 参考加暖后传到右白幕的风格增量 | 24.4% | 84.7% | 11.6% |

白幕的暖调增量达到幅度门槛，开启参考暖调后的白幕离预期成片仍差 79.54 RGB8，原版差 75.21。实际图中，候选在开关暖调两种状态都使整面白幕更偏红，脸部也更红。反例说明此权重可以加强参考输入的响应，同时放大拍摄底色。固定减半降低了原始偏差，也进一步丢失风格。开发阶段继续独立衡量参考编辑的增量和关闭态的底色误差。[本机四态对照](../../outputs/adaptive-reference-20261113/reference-shadow-chroma-a/screen-zoom_video2.png)

参考 Agency Agents 的 Evidence Collector 核对了同一成片板中的偏红现象，并从落盘 PNG 独立复算右脸颊与右白幕的关闭、开启和增量三项数据。正反两遍各 31 张实际导出、8 张对照图板均同哈希。7 个同图目标逐像素保持，24 张普通参考导出均有变化。另核对全暗回退、全亮复用和手算混合颜色直方图，确认参考的亮度统计保持原口径。图片、会话和权重留本机。[角色说明](https://github.com/msitarzewski/agency-agents/blob/main/testing/testing-evidence-collector.md)

## 复现

沿用实拍回归的环境及数据，从研究目录执行以下命令。分别使用新的输出目录。候选仅在实验工厂内启用，正常软件入口仍使用原分析方式。[实拍回归环境](2026-12-04-real-reference-regression.md#怎么复现)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$script='experimental/adaptive-reference-20261113/verify_real_reference_regression.py'
$py='.tools/adaptive-env/Scripts/python.exe'
$factory='probe_reference_shadow_chroma:shadow_chroma_workbench'
& $py $script $base "$base/reference-shadow-chroma-check-a" --factory $factory
& $py $script $base "$base/reference-shadow-chroma-check-b" --factory $factory --reverse
~~~

本轮没有训练，未进入独立图片、人评或视频验收。后续若要同时修正底色和保住风格，应先确认有能判断参考拍摄变化与有意编辑的独立证据。调整同一权重曲线的阈值缺少本轮证据支持。
