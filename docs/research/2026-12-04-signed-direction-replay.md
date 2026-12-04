# 允许现有调色方向反向，仍有浅墙和肤色无法做到

先前把 1.3 和 13 号的颜色变化同时加入，可减少局部误差，暖墙、暖肤和 Film B 仍无完整通过。这轮进一步允许每像素的两个系数取负，即沿旧方向逆向调整。两遍的 14 个原开发组合仍完整通过 0 个。两处必过区域即使放开两档灯的共同系数、色域限制和作用范围，最低误差仍超过事先固定的 3.5 RGB8 排除线。 [事前协议](../../experimental/adaptive-reference-20261113/signed-direction-replay-protocol.md) · [正向混合对照](2026-12-04-two-direction-replay.md)

| 对照 | 允许正向混合 | 同时允许反向 |
| --- | ---: | ---: |
| 开态、关态、风格及稳定性完整通过 | 0／14 | 0／14 |
| 两档灯共用系数时，至少一个必过区域有误差下界超线 | 6／14 | 5／14 |
| 两档灯分别求解时，至少一个必过区域有误差下界超线 | 5／14 | 2／14 |

Beyond RGB 左墙的更宽松逐灯下界为 6.00 和 5.75 RGB8，原来的正向下界为 6.00 和 5.77。暖肤 4 ← 2 的冷灯右脸颊由 5.84 降到 4.81 RGB8，也仍超线。两处误差来自这两个已有 RGB 变化无法线性合成的分量。它们给出优先找新颜色方向的依据。 [浅墙本机成片](../../outputs/adaptive-reference-20261113/signed-direction-replay-20261204-a/comparison/wall/beyond_rgb/comparison.png) · [脸颊本机成片](../../outputs/adaptive-reference-20261113/signed-direction-replay-20261204-a/comparison/skin/4-from-2/comparison.png)

MIT 左墙在两档灯分别求解时均不过排除线。真正用共同系数生成的两档成片误差为 2.72 和 3.68 RGB8，预期色变幅度仅保留 60.5% 和 52.9%，低于 75% 门槛。另有个别像素采用绝对值 112 的系数。这个最小误差解依赖可以较大幅度相消的两段变化。最小误差成片未过其他评分项，不足以断言剩下的每组都无解。 [逐项评分、系数及下界](2026-12-04-signed-direction-replay-evidence.json)

本轮固定原图关态、已知编辑范围、旧 80% 成片和真实开发预期。目标答案只进入离线求解。两遍分别约 97 和 93 秒，372 张 PNG 及两份 JSON 逐文件相同。144 个数值控制与通用线性规划一致。另用平面法向量或加权中位数，独立复算实际像素的 134 个逐灯区域误差下界，最大差约 3.24e−13 RGB8。52 份已知关态或无需调色的结果逐像素保持。原评分回归 4 项通过。

停止把调整这两套旧变化的混合系数作为完整升级路线。对已经明确缺色的肤色和浅墙，下一步的渲染表达需要能生成不同的颜色变化，仍须独立证明普通两张输入如何得出正确的方向。这一轮是成片能力诊断，产品和正式独立验收保持原状态。

## 复现

沿用 [正向试验的环境和素材](2026-12-04-two-direction-replay.md#复现)。原命令可继续运行非负模型，追加下面的参数可生成本轮数据。验证器输出复核数字，素材及完整成片保存在本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$a = "$base/signed-direction-replay-recheck-a"
$b = "$base/signed-direction-replay-recheck-b"
& $py "$r/probe_two_direction_replay.py" $base $a --signed
& $py "$r/probe_two_direction_replay.py" $base $b --signed --reverse
& $py "$r/verify_signed_direction_replay.py" $base $a $b
~~~
