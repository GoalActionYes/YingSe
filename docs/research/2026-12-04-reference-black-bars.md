# 参考图的纯黑边会改变实际调色结果

2026-12-04。保持参考的照片内容和目标均相同，只在参考上下加入完全纯黑的等高边框。13 号在两组来源中均产生明显不同的成片。移除实验黑边后，出片逐像素回到无边参考的结果。这将参考文件的边框与实际画面风格区分开，补充了截图等输入的开发回归。[事前协议](../../experimental/adaptive-reference-20261113/reference-black-bars-protocol.md)

两组分别是樱花参考到户外人像，以及屏幕补光参考到室内人像。各用未编辑和已编辑两种参考。每边厚度为原参考高度的八分之一，黑边占成图高度约 20%。参考经 PNG 上传，目标保持原尺寸。1.3 和 13 号均使用正常分析及导出入口、80% 强度和默认微调。[樱花与人像来源](2026-12-03-fuji-classic-chrome.md) · [屏幕补光来源](2026-12-03-uw-screen-light-control.md)

| 13 号目标区域 | 参考状态 | 加边与无边成片差值 | 无边相对预期的误差 | 加边相对预期的误差 |
| --- | --- | ---: | ---: | ---: |
| 户外人像的亮近中性色 | 风格开启 | 46.08 | 9.05 | 43.87 |
| 户外人像的脸部皮肤 | 风格开启 | 10.07 | 12.57 | 5.12 |
| 室内人像的右侧白幕 | 有意加暖 | 5.90 | 75.21 | 81.11 |

表中数值为每通道平均绝对差，单位为 RGB8。加边后，樱花案例的亮近中性色开关响应从 +9.0% 降到 −57.9%，加暖案例右白幕的响应从 24.4% 降到 20.0%。剪去本轮已知黑边后，响应均回到原有水平。樱花案例加边时脸部误差降低、浅色区明显退化，因此单项分数不足以评价这种输入变化。1.3 也出现波动，樱花参考加边时整图相对无边差 13.88 RGB8，屏幕参考各测区差值至多 1.67 RGB8。[本机户外人像](../../outputs/adaptive-reference-20261113/reference-black-bars-a/13-fuji-on.png) · [本机室内人像](../../outputs/adaptive-reference-20261113/reference-black-bars-a/13-screen-on.png)

清理脚本只处理对称、连续、完全纯黑的边缘行。原始暗场、全黑图、单侧及不等高黑边均通过保留检查。照片若有作者有意加入的纯黑边，像素本身无法提供裁切意图。当前结果只支持已知添加边框的输入回归。如果输入确有明确的画面边界信息，可继续用该测试核对分析入口。无边成片仍有原来的跨场景偏色，正式画质验收尚未达标。

## 复现

在现有研究环境下执行以下命令。两遍反向排序复跑相互核对。Git 仅保留数值、协议和脚本。原图和出片在本机。[结果与哈希](2026-12-04-reference-black-bars-evidence.json) · [研究环境](2026-12-03-pd1-cam16-export-boundary.md#复现)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$script='experimental/adaptive-reference-20261113/probe_reference_black_bars.py'
& .tools/adaptive-env/Scripts/python.exe $script $base "$base/reference-black-bars-a"
& .tools/adaptive-env/Scripts/python.exe $script $base "$base/reference-black-bars-b" --reverse
~~~
