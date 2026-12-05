# 图内近中性色未能校正重复调色的跨场景偏差

上一轮观察到，在同一次拍摄中，已做草叶调色的参考再次应用同一操作时通常变化较小。跨房间和灯档时，统一阈值识别不可靠。本轮用同一张图里两次都近乎不受该操作影响的近中性色，估计该图在未编辑时的读数。校准只能保留 1／6 个草叶训练正例，低于既定 4／6，自动分支未启用。普通双图的 8 个草叶方向仍为 0／8。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-repeat-internal-anchor-protocol.md) · [实际闭环出片](../../outputs/adaptive-reference-20261113/equalizer-repeat-internal-anchor-20261205-a/compare.png)

只用上一轮已落盘的 42 张参考和两次重放。从低响应、近中性且亮度在规定范围内的像素提取三项中位数。岭回归只读取训练房间的未编辑参考，每间训练房的判定读数由另外两间拟合得出。文中的误差是未编辑参考的重复读数预测误差，无量纲。比较基线是对应训练折的未编辑读数均值。 [上一轮普通参考的读数](2026-12-05-equalizer-repeat-response.md)

| 拍摄组 | 有足够图内参照 | 未编辑读数的预测误差，均值 → 图内参照 | 可测三态中草叶最低 |
| --- | --- | --- | --- |
| SyncLight 三间训练房 | 15／18 | 0.151 → 0.297，5 张可测未编辑参考 | 4／5 |
| SyncLight 两间留出房 | 0／12 | 无合格像素支持，自动弃判 | 无可测三态 |
| MIT 两间留出房 | 9／12 | 0.123 → 0.174，3 张可测未编辑参考 | 3／3 |

留出房间 35 的六张参考没有符合定义的像素。房间 25 有少量合格像素，均不足整幅图的 1%。MIT 的复印室环境光档同样不足 1%，另外三档均有支持，但加入图内参照后，未编辑读数预测更差。训练门槛只有一张草叶参考通过，校准不足；上一轮固定绝对读数门槛可通过两张。这些结果覆盖规定的近中性色和亮度定义，其他图内参照尚未验证。

同一参考状态下，候选与 13 号的普通输出逐像素一致。给定真实草叶操作且关闭态使用原色的成片对照依旧是 8／8。它说明识别准确时这组操作可以出片。连续两轮自动候选均无收益，结束用这一重复调色读数识别固定作者编辑的路线。局部选择性调色的目标仍包括普通双图输入、保护肤色和中性色、保留实际风格，以及独立画质评价和视频验收。 [作者操作和普通双图的对照边界](2026-12-05-equalizer-embedded-delta.md) · [完整验收](2026-11-13-adaptive-reference-start.md#验收与推进门槛)

## 本机复现

正反序各约 28 秒。完整报告和 49 张成片逐份同哈希，另使用落盘图复算 42 张参考的特征、204 项区域误差和 48 项方向幅度。4 项既有工作台回归通过。使用现有 Python 及同批图片，无外部下载或新训练。 [数值与哈希](2026-12-05-equalizer-repeat-internal-anchor-evidence.json)

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_equalizer_repeat_internal_anchor.py" $b "$b/equalizer-repeat-internal-anchor-repro-a"
& $py -X utf8 "$r/probe_equalizer_repeat_internal_anchor.py" $b "$b/equalizer-repeat-internal-anchor-repro-b" --reverse
~~~

执行前沿用[上一轮的 Python 依赖](2026-12-05-equalizer-embedded-delta.md#复现与复核)。该脚本读取上一轮固定目录中的成片作为输入，无需重新调用 darktable。
