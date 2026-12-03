# 1.3 和 13 号的颜色变化能否互补

两版调色变化同时混合，改善了部分白幕和肤色区域，但暖墙 0／2、暖肤 0／6、Film B 0／6 完整通过。逐灯放宽条件后，仍有五个组合的至少一个必过区域无法达到原误差线。结束单独训练这两套旧方向的混合器作为完整升级的路线。 [事前协议](../../experimental/adaptive-reference-20261113/two-direction-replay-protocol.md)

## 怎样区分方向和力度

用既有的暖墙、暖肤和 Film B 测试材料。对于每一版，先用相同灯档下的开态减去关态，得到该版跟随真实编辑所产生的颜色变化。这样，未编辑参考已经造成的初始偏色不被继续带入。两段变化从目标原片出发，每个像素可选择两项非负系数，而且在同场景两档灯及 RGB 通道上使用同一组系数。已知的目标作用区域、正确成片和现有工作台成片只用于这次离线求解。此前的诊断只允许在两个方向中择一。更早的 Gros 组合按两个灯档分别混合多份绝对颜色；这里既考察同灯的编辑增量，也约束两档的共同系数。 [旧单方向成片](2026-11-30-target-anchored-response-gain.md) · [早期 Gros 混合](2026-11-21-gros-rgb-mixture.md)

每像素的绝对误差在两项系数上是分段线性的。以增益轴、RGB 值域与误差符号改变线组成线段和交点，枚举交点寻找误差最小的合法成片。另做更宽松的计算，两档灯各自选择系数，不受值域或作用区域限制。任何单档区域在这个宽松条件下的平均误差若仍超过 3.5 RGB8，就不能再靠对三通道取邻近整数满足 3 RGB8。它只限制这两种原变化的非负线性混合，带负系数、角度旋转或引入新方向属于其他行为。

## 出片结果与限制

| 已用开发组合 | 任一单版及逐像素择优的完整结果 | 混合后完整结果 | 至少一个必过区域受限，共用两灯系数 | 放宽为每灯独立仍有必过区域受限 |
| --- | ---: | ---: | ---: | ---: |
| 暖墙 | 0／2 | 0／2 | 1／2 | 1／2 |
| 暖肤 | 0／6 | 0／6 | 4／6 | 2／6 |
| Film B | 0／6 | 0／6 | 1／6 | 2／6 |

- Beyond RGB 左墙在两档完全分开的宽松计算下，最小误差仍为 6.00 和 5.77 RGB8。暖肤 4 ← 2 的冷灯右颊至少还差 5.84 RGB8，实际合成误差为 6.39。这些区域已有具体的颜色方向缺口。 [Beyond RGB 成片](../../outputs/adaptive-reference-20261113/two-direction-replay-final-a/comparison/wall/beyond_rgb/comparison.png) · [右颊成片](../../outputs/adaptive-reference-20261113/two-direction-replay-final-a/comparison/skin/4-from-2/comparison.png)
- Film B 01 ← 02 的右白幕确实受益。两档差由逐像素择优的 5.33 降到 2.15 RGB8，冷灯效果误差由 3.02 降到 0.82。整图和两处白幕通过，两侧脸颊仍未过。Film B 01 ← 03 还有一项原 13 号通过的暖灯左颊风格幅度失守。[Film B 成片](../../outputs/adaptive-reference-20261113/two-direction-replay-final-a/comparison/film/01-from-02/comparison.png)
- MIT 左墙的混合结果在一档的误差改善到 2.79 RGB8，另一档仍为 3.70。两档的暖调幅度只有 59.4% 和 52.5%，低于 75% 门槛。这个组没有达到用于排除所有合法混合的误差下界。 [MIT 成片](../../outputs/adaptive-reference-20261113/two-direction-replay-final-a/comparison/wall/mit/comparison.png)

六个无人浅墙组按离线已知要保色的条件复制目标，和逐像素择优一样全部通过；不计自动保色成绩。接续应当先验证一种能生成此前缺失色向的方式。在相同的目标肤色、白墙及胶片测试上，同时保留新取到的实拍换灯反例，检查是否把灯光漂移与有效风格都考虑进去。

## 复现

定稿的正序和反序分别耗时 108.36 和 98.11 秒，每遍 372 张 PNG 及两份 JSON 逐文件同哈希。复读 52 张已知关态和无需调色图，逐像素保持原片。以 SciPy 线性规划独立核对 144 个固定构造问题，误差最大差小于 `3e-14` RGB8。另从成片均匀抽取每个正例 20 个区域内像素，共 280 个，独立核对实际出片的合法混合系数与取整后的误差余量。已有评分测试 4 项通过。初跑成片生成后，报告中的 NumPy 整数无法写入 JSON。定稿转换为普通整数并固定键序，保持相同算法、数据和门槛。 [逐例分区下界、退化和文件指纹](2026-12-04-two-direction-replay-evidence.json)

复用旧 [工作台评分环境](2026-11-30-target-anchored-response-gain.md#复现和核验)、旧成片回执及现有 PyTorch CUDA。模型、输入图片、应用和既有设置未改动。本机复现入口如下。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_two_direction_replay.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python $driver $base "$base/two-direction-replay-new-a"
& $python $driver $base "$base/two-direction-replay-new-b" --reverse
~~~
