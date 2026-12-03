# 裁切前保持颜色方向对两组人像输出的影响

2026-12-04。13 号将越出内部颜色范围的通道逐个截断，理论上会改变预测的颜色变化方向。本轮改为从目标原色出发，让越界向量的三个通道用同一比例收回边界。验证中，偏色严重的两组人像几乎全部像素在截断前已经处在合法范围，修正没有改善关键区域。 [事前协议](../../experimental/adaptive-reference-20261113/preclip-direction-gamut-protocol.md)

沿用两组已消费的开发源。樱花参考比较 Provia 和 Classic Chrome，暗室人像参考比较实际屏幕光和同帧数字暖调。先用存档网格完整复现 13 号的四张正常 PNG，重放与归档逐像素相同。在相同 80% 强度下改限域方式，并保留固定减半对照。候选只用已有双图的内部网格和目标原色，各测区及目标预期在写出候选以后才读取。[樱花人像](2026-12-03-fuji-classic-chrome.md) · [屏幕光人像](2026-12-03-uw-screen-light-control.md)

| 参考和目标 | 四张出片中各张实际改动的像素 | 关键测区的风格开启误差 | 该区保留的编辑响应 |
| --- | ---: | ---: | ---: |
| 樱花参考调户外人像 | 无风格参考 9，风格参考 6，每张 442,368 像素 | 肤色 12.57 RGB8 | 33.1% |
| 暗室参考调室内人像 | 两张都是 0 | 右白幕 75.21 RGB8 | 24.4% |

肤色、亮近中性色及白幕的登记分数逐项没有变化，整图误差的变化不到 0.001 RGB8。固定减半压低了两组误差，但风格响应也下降。两组没有达到事前条件。这个结果把优先级指向生成网格的颜色判断。两组偏色在截断之前已经存在，修正截断本身覆盖不到它们。停止这项固定限域方式，当前证据保留为开发反例。[数值和版本指纹](2026-12-04-preclip-direction-gamut-evidence.json)

复跑颠倒两个来源的顺序。报告解析后字段一致，4 张候选及 2 张比较图的文件哈希相同。合成检查验证了合法向量保持原值、越界向量三个通道按同一比例收回。模型、照片和成片只在本机使用。 [本机樱花成片](../../outputs/adaptive-reference-20261113/preclip-direction-gamut-a/fuji-comparison.png) · [本机屏幕光成片](../../outputs/adaptive-reference-20261113/preclip-direction-gamut-a/screen-comparison.png)

复现沿用已有研究环境与两套已归档的工作台输入。 [研究环境](2026-12-03-pd1-cam16-export-boundary.md#复现) · [验证脚本](../../experimental/adaptive-reference-20261113/probe_preclip_direction_gamut.py)

~~~powershell
$base='outputs/adaptive-reference-20261113'
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_preclip_direction_gamut.py $base "$base/preclip-direction-gamut-new"
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_preclip_direction_gamut.py $base "$base/preclip-direction-gamut-reverse" --reverse
~~~
