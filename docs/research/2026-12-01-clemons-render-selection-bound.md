# 即使逐张挑选既有成片，跨场景人像暖调仍无完整解

对两个目标和两组实拍参考，把稳定 1.3、13 号、整体冷暖分离和目标原图都放进可选结果。离线评估知道编辑状态、目标预期和测试区域，每张参考可以单独选结果。四组按原联合门槛均无解，加上绝对误差门槛后仍无解。应把投入从这四个结果的选版移到生成更合适的成片。此范围只覆盖已登记的固定输出、两组参考和一个可重复轻暖调。[事前协议](../../experimental/adaptive-reference-20261113/clemons-render-selection-bound-protocol.md) · [三套已有成片](2026-12-01-reference-global-gain-factorization.md)

## 缺的是哪一种输出

每组有五个实拍状态。先在每个状态的 16 个开关结果组合中，找出能同时让登记测区通过暖调响应的组合。再要求五个未编辑状态相互比较时，色度差都不超过 3 RGB8，同时复核固定区域的共同有效范围。独立核验重新读像素、直接对 RGB8 差求色度，并穷举两套可选结果和逐区选择。所有输入、成片与同图保持均核对归档哈希。

| 目标／参考拍摄组 | 五个状态各自可用的开关组合数 | 能让未编辑状态相互稳定的整组组合 | 原联合门槛 |
| --- | --- | ---: | --- |
| Gros／09 | 1、2、0、2、2 | 0 | 无解 |
| Gros／10 | 1、1、1、2、0 | 0 | 无解 |
| Linus／09 | 2、3、2、2、2 | 0 | 无解 |
| Linus／10 | 1、2、1、1、2 | 0 | 无解 |

Gros 的两组各有一个实拍状态，单独看这一状态就找不出能让双颊及双白幕同时过线的开关组合。Linus 的每个状态单独都有可用组合，但任何五个状态的选法都会在未编辑状态间产生超线的颜色变化。所有组在检查整组共同有效像素之前已经卡住。十个单独测区也无完整解。整体冷暖分离增加了若干可用的单状态开关对，但留不住完整的五状态组。

## 色比相近的参考也暴露了成片缺口

在已经验证的参考蓝绿色比记录中，有五对「不同实拍状态的原版／有意暖版」分数差不超过 0.015。最接近的一对分差约 0.0009。这只是一项参考分数相近，照片的其他位置仍可提供额外线索。五个暖版分别用于两个目标，共十个情形，仅目标原图落在全部测区的绝对误差容差以内。原图本身没有暖调响应，仍无法达到联合门槛。三套实际调色的最小开态误差按最坏测区计，Gros／09 为 4.49–9.87 RGB8，Gros／10 为 18.69–20.71，Linus 为 21.12–21.85。这说明即使更准确地认出了暖版，单靠这里的调色输出也无法使它们过线。[全部匹配、逐区结果与哈希](2026-12-01-clemons-render-selection-bound-evidence.json)

此次暖调控制是轻微蓝通道变化，目标期望的明暗变化也很小。补查最佳可用调色成片的亮度误差，Gros／10 仍有 20.13–21.57 RGB8，Linus 为 20.85–21.53。接续要分开测这部分多余的亮度改变和色度响应。若新方法只保留目标明暗，也仍须让有意的暖调达到可见幅度，并用有意改变明暗的已登记对照检查退化。现有证据支持先查新成片的生成方式，再决定是否值得增加参考识别器。普通两图的自动判断、独立画质、人类自然评价和完整视频仍待验证。[此前轻暖调规则](2026-12-01-clemons-frontal-warmth.md) · [原联合验证要求](2026-11-30-cross-scene-direction.md)

## 复现

两遍分别约 10.46 秒、7.88 秒，报告逐字节一致。四组无解，所以没有答案选出的新成片。约 8.02 秒独立复算了 36 次搜索，包括逐区和去掉整体冷暖分离的对照。EGM 要求明确蓝绿色比近似的适用范围，分别核对绝对端点误差、开关响应及跨状态约束，另用直接 RGB8 差检查混合来源。未修改产品。原来生成的实拍参考和全尺寸成片继续存本机。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/clemons-render-selection-bound-replay-a"
$b = "$base/clemons-render-selection-bound-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_render_selection_bound.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_clemons_render_selection_bound.py $base $b --check-exhaustive
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_clemons_render_selection_bound.py $base $a $b
~~~
