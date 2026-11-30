# 映色人像成片对照与换灯诊断

本机离线页有四组主对照和四组可展开的参照。每组使用相同参考、目标、80% 强度和默认手动参数，比较稳定 1.3 与研究 13 号的原尺寸工作台成片。左、右顺序按组换位，展开参照时保持该组顺序。点图可看原尺寸。页面不保存评价，观察可跳过。[打开本机成片对照](../../outputs/adaptive-reference-20261113/portrait-product-comparison-a/compare.html) · [事前协议](../../experimental/adaptive-reference-20261113/portrait-product-comparison-protocol.md)

## 参考有意暖调与现场换灯呈现不同问题

作者暖调两组采用 Mairi 的灰墙取样显影，参照图仅换成窗框取样。已有测量中，13 号的三处目标脸颊随作者暖调增加了 3–4 RGB8 的红减蓝值，1.3 增加 1–2。成片基础明暗也不同，目标没有独立的亮度预期。对照页供查看人物层次和暖意是否合适。[作者选择、原出片与分区测量](2026-12-01-portrait-white-balance-choice.md)

现场换灯两组仅更换参考的实拍灯档，固定目标，保持后期编辑关闭。单独重读展示用 PNG，发现 13 号在这两组的四处白幕上均降低了换灯造成的平均 RGB 变化，但四处脸颊的色度变化均上升。两处右颊和右白幕的数据如下。 [实拍条件](2026-11-20-gros-portrait-light-intake.md) · [完整分区复算](2026-12-01-portrait-product-comparison-evidence.json)

| 现场换灯对照 | 右白幕 RGB 平均绝对差，1.3 → 13 | 右白幕亮度平均绝对差 | 右白幕色度平均绝对差 | 右脸颊色度平均绝对差 |
| --- | ---: | ---: | ---: | ---: |
| Gros 3-from-2，同快门 | 8.79 → 4.46 | 9.08 → 3.09 | 5.69 → 5.83 | 8.89 → 12.29 |
| Gros 4-from-3，伴随快门变化 | 7.67 → 3.49 | 2.17 → 1.53 | 11.24 → 4.80 | 13.48 → 19.05 |

单位为 RGB8 码值。比较同一像素在两档参考下的出片差。亮度为 BT.709 码值亮度 `Y′`，色度差按 `R−Y′` 与 `B−Y′` 的绝对值平均。这两组的白幕看似都更稳定，但第一组的收益主要在亮度，第二组有更明显的色度改善。两版都存在相对目标原色的偏差。本轮只覆盖两个已用的换灯方向。实拍改变还可能包含光量和相机自动白平衡差异，当前数据不能单独定位原因。

下一轮把「参考未调色换灯时，目标脸颊被带偏多少」与「参考明确加暖时，目标脸颊能否保住正确暖色」共同作为开发要求。同时保留白幕、整体明暗及已有完整门槛。先寻找两种对照之间可以验证的新信号。旧两版输出混合已有联合失败和能力边界，白幕改善也不足以证明应优先调整全图亮度。真人反馈可用于判断这些差异是否影响使用，现阶段没有收到评价，也没有彩色候选通过验收。[两版混合边界](2026-11-21-gros-render-blend-bound.md) · [当前阶段方向](2026-12-01-portrait-product-focus.md)

## 核验与复现

两遍生成分别约 1.22 秒及 1.03 秒，34 个文件字节一致。复核两份原报告和导出回执、32 张 PNG 完整解码、同输入与版本身份、页面内离线链接和换序；独立从落盘图复算 48 个既有 RGB 平均绝对差。另用 Edge 桌面及窄窗口渲染并检查首组图，图片与两张成片标签均可见。照片、页面生成结果和私有映射留本机。提交内容为脚本、协议、说明及小型数值摘要。 [生成脚本](../../experimental/adaptive-reference-20261113/build_portrait_product_comparison.py) · [复核脚本](../../experimental/adaptive-reference-20261113/verify_portrait_product_comparison.py)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/portrait-product-comparison-replay-a"
$b = "$base/portrait-product-comparison-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/build_portrait_product_comparison.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/build_portrait_product_comparison.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_product_comparison.py $base $a $b "$base/portrait-product-comparison-replay-audit.json"
~~~
