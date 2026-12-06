# 混光校正减少墙面颜色漂移，也削弱了有意暖调

用 ICCV 2025 混光白平衡作者发布的 Nikon 权重，在两处已用室内场景的两个实拍灯档上出片。该方法读取同一拍摄的五种白平衡显影。普通 RGB 代理臂只从当前日光版读取像素，另外四种显影用另一处场景的固定仿射映射估计。作者校准成片只用于评分。结果支持这套工具的混光校正作用。将它直接用于参考调色会削弱用户有意留下的暖色。 [作者模型和许可](https://github.com/davidserra9/revisitingMIWB/tree/fc6696a13f02829d5559464e9ffdc188dabe0c8c) · [事前协议](../../experimental/adaptive-reference-20261113/miwb-single-rgb-pilot-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/miwb-preset-run-20261206-a/compare.png)

| 实际读数 | 日光显影 | 原生五份显影 | 单 RGB 近似 |
| --- | ---: | ---: | ---: |
| 931，两个灯档之间登记墙面的颜色差 | 21.07 | 3.66 | 4.50 |
| 931，灯档 13 的登记墙面相对作者校准成片误差 | 18.50 | 3.32 | 3.92 |
| 931，灯档 13 的登记墙面有意暖调响应 | 100% | 17.6% | 8.0% |
| 954，灯档 12 的整图校准误差 | 30.81 | 4.14 | 5.59 |
| 954，灯档 13 的可测墙面有意暖调响应 | 100% | 58.6% | 32.0% |

颜色差和校准误差单位为 RGB8。931 的墙面两档都具有全部有效像素。954 的墙面在 12 档只有 0.36% 共同有效像素，不据此给出两档墙面是否合格的结论。931 的日光灯档 12 墙面误差为 6.95，单图代理降到 2.25，这一项通过，但相同区域的暖调响应只有 50.0%。四档的整图校准误差用原生显影为 4.14–6.69，代理为 5.44–7.10。近似显影本身的整图误差为 1.31–11.36，其中存在明显场景间差异。 [关键读数和源身份](2026-12-06-miwb-single-rgb-pilot-summary.json)

原生五份显影由作者工具从同一 RAW 生成。对白平衡后的风格保留测试，在显示域按事前固定的数字暖调处理五份显影，衡量有意颜色进入工具后还剩多少。该控制不能代表真实作者可以用任意相机复现同一后期。单图代理每个场景用另一个场景拟合固定映射；两场景仍都来自同一发布，且公开训练分组文件为空。这些结果只用于本机开发与方法判断。

本轮保留混光校正成片和作者校准目标作浅墙对照。结束将该工具直接替代参考图底色或扩大单图代理筛查。原生输入和普通 RGB 代理都没达到保留风格要求，也没有真人或独立画质、视频验证。后续需要可核对的证据来区分应该削弱的现场灯色与应该保留的编辑。 [仍缺的真人证据和验收](2026-12-06-adaptive-delivery-gap.md)

## 取样与复验

使用官方 sRGB-LSMI Nikon 固定归档。四张日光显影沿用已验证的本机哈希。固定目录尾部和追加 20 个必要成员累计读取 25,358,409 字节，各成员校验区间、CRC、长度和 SHA-256。素材按照原数据范围用于本机非商业研究。公开数值摘要包含区间与成员身份，可用既有档案读取函数按清单重建。冻结作者代码、MIT 许可证、38,373 字节权重和固定 einops 0.8.1 wheel 仅存本机研究输出目录。未改已有软件环境。 [源数据发布及许可](https://color.cvc.uab.es/revisitingmiwb/#download) · [成员读取与校验](../../experimental/adaptive-reference-20261113/fetch_lsmi_daylight_switch.py)

两遍的 24 张预测及控制、1 张图板和 1 份报告逐字节一致。另核对全部 24 张源图的身份、24 张结果的哈希，独立重算全图和墙面 24 个区域与处理方式的覆盖、白平衡误差、暖色响应。4 项现有工作台测试通过。媒体、推理文件和完整报告保留本机。

按上次研究环境增加固定 wheel 路径到 PYTHONPATH。模型源文件、MIT 许可证、权重、固定成员和取样回执位于本机研究输出的 `miwb-preset-pilot-20261206`。每次使用新输出目录。 [研究环境](2026-12-06-lightstage-two-input.md#复验) · [推理脚本](../../experimental/adaptive-reference-20261113/probe_miwb_single_rgb_pilot.py)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH += ";$b/miwb-preset-pilot-20261206/einops-0.8.1-py3-none-any.whl"
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_miwb_single_rgb_pilot.py" $b "$b/miwb-preset-repro-a"
& $py -X utf8 "$r/probe_miwb_single_rgb_pilot.py" $b "$b/miwb-preset-repro-b" --reverse
~~~
