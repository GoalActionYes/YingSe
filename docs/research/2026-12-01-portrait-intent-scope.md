# 只借明暗能保色，现有明暗估计仍未过线

在已明确「只借明暗」的开发对照中，保留目标色度把 Gros 人像最坏的未编辑参考色度误差从 11.35 RGB8 降至小于 0.01。白幕的亮度仍远离预期。主试验 8 个有明暗信号的区域与灯档组合均未达到预期幅度。整图暖调直通原 13 号，在同一输入上仍有暖调响应不足。当前结束用旧明暗加保色作为人像候选。[事前协议](../../experimental/adaptive-reference-20261113/portrait-intent-scope-protocol.md) · [首轮工作计划](2026-12-01-portrait-direction-reset.md)

## 实际成片

固定正常入口的原尺寸 80% PNG。三个已用拍摄来源有两档灯、未编辑、golden-hour 与 lift-shadows 参考。每个来源固定同一目标和测区。全范围直接采用已登记的 13 号 PNG。只借明暗复用旧合成，把目标原色合到 13 号亮度。对照还包括统一减弱的 13 号和 Gros 已有基础加橙色 HSL 成片。手动参数此前由离线程序借助已知预期和测区选择，仅用于诊断。[工作台基线](2026-11-30-partial-palette-transport.md) · [手动对照](2026-12-01-portrait-manual-reach.md) · [本机人像成片并排图](../../outputs/adaptive-reference-20261113/portrait-intent-scope-a/gros/compare-golden-hour.png)

| 判断项 | 原 13 号 | 只借明暗 | 统一减弱 | 既有手动 |
| --- | ---: | ---: | ---: | ---: |
| Gros 主试验最坏关态色度误差，RGB8 | 11.35 | <0.01 | 5.67 | 5.46 |
| Gros 主试验最坏开态亮度误差，RGB8 | 14.83 | 14.82 | 7.06 | 9.91 |
| Gros 主试验有效明暗幅度过线 | 0／8 | 0／8 | 2／8 | 2／8 |
| Gros 暗部提亮对照有效明暗幅度过线 | 0／10 | 0／10 | 0／10 | 8／10 |
| 只借明暗预期下的完整组 | 0／6 | 0／6 | 0／6 | 0／2 |

色度误差是 R−Y′、B−Y′ 相对目标原色的平均绝对误差，两者按测区和灯档取最坏值。亮度误差针对固定表作用于目标后产生的预期亮度。有效明暗幅度是开关成片的亮度差在预期变化方向上的投影，过线区间为 75%–125%。只借明暗在 Gros 主试验新增 16 个完整门槛中的单项通过，没有已通过分项退化，但整组仍不通过。在 MIT 暗部提亮中新增了 3 项并退化 2 项，保留为反例。

Gros 右颊的明暗响应在两档灯下分别是预期的 186% 和 −31%。只借明暗不影响此前方向，差异在取整范围内。原 13 号在整图暖调中，对同一右颊的色度响应为预期的 54% 和 70%。左白幕为 72% 和 57%。早期 RGB 联合分数会混合这两项变化。本轮按亮度、色度分别重读后，可以定位这组失败同时来自明暗不稳定和有意暖调偏弱。三个来源的整图暖调均没有完整通过。

## 接续判断

只借明暗的选项在这组人像上解决了串色，沿用的明暗估计仍可能过强、过弱或反向。本轮不新增控件。既有手动输出在暗部提亮 10 个区域灯档组合中有 8 个明暗幅度合格，仍没有完整通过。它可以作为后续诊断对照，说明值得核对的是如何从参考估计合理的明暗变化、怎样检验有意暖调的色度方向。候选需要可核验的新线索，且单独检查两个分量后仍要达到完整门槛。已有真实换灯局部提亮及明暗切换对照继续作为反例。开发素材、指定意图和离线对照都不代表独立评价或普通两图自动改善。[实际换灯与局部提亮](2026-11-24-gros-author-tone-switch.md)

## 复现

两次主试验耗时 72.83 和 100.36 秒，35 个文件逐字节一致。另从落盘图独立复算 784 项亮度和色度数据。18 张只借明暗成片与各自基线的最大亮度差为 0.4998 RGB8。三张同图原尺寸逐像素保持。现有工作台与手动调色的 12 项相关测试通过。EGM 初审明确了只借明暗的作用边界、把 Gros 主试验和暗部提亮正对照区分，并要求独立评分暖调的色度方向。比较只使用已登记输入和正常导出的 PNG。过程没有更改产品源码、功能或发布版本，也没有训练、独立评估、真人评价或视频测试。[数值和哈希](2026-12-01-portrait-intent-scope-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_intent_scope.py $base "$base/openstill-look-intake-source" "$base/portrait-intent-scope-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_intent_scope.py $base "$base/openstill-look-intake-source" "$base/portrait-intent-scope-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_intent_scope.py "$base/portrait-intent-scope-new-a" "$base/portrait-intent-scope-new-b" $base "$base/openstill-look-intake-source" "$base/portrait-intent-scope-new-audit.json"
~~~
