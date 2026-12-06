# 近中性色能重放较简单的暖调，复杂风格还需要其他颜色线索

只向同一个三次颜色映射提供参考前后图里近中性色的对应值，两个 REPID 暖调方向均通过，两个 Gold 200 方向均失败。改给等量的有色取样，两个 Gold 200 方向的几个区域明显改善，仍缺足够支持使整幅成片过线。已有完整参考前后图重放仍为 4／4。 [事前协议](../../experimental/adaptive-reference-20261113/authored-neutral-anchor-ablation-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/authored-neutral-anchor-ablation-20261206-a/compare.png)

| 目标测区 | 普通双图 13 号 | 近中性色 | 有色 | 同量混合 | 完整参考 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gold 200 室内浅墙 | 18.08 | 17.82 | 1.83 | 1.68 | 1.61 |
| Gold 200 室外浅色材质 | 10.75 | 25.21 | 3.10 | 3.39 | 1.96 |
| REPID 0804 脸部 | 8.90 | 2.06 | 1.82 | 1.45 | 0.66 |
| REPID 1831 脸部 | 8.54 | 2.35 | 0.49 | 0.49 | 0.47 |

单位为 RGB8 平均绝对误差。所有这些成片都使用 80% 参考强度和默认手调。Gold 200 室内只看近中性色时，浅墙的变化达到预期的 166.2%，属于过调。有色取样修复了同一浅墙和右颊，但左颊仍差 4.53 RGB8，响应只到 71.6%。混合取样在 Gold 200 室外对参考留出像素的误差为 2.94，通过参考侧检查，但目标浅色材质仍差 3.39。两组暖调成功使用的是同一 REPID 作者编辑家族的两个互换方向。 [原整数成片与编辑身份](2026-12-06-authored-reference-original-axes.md)

取样位置从每一张观察到的参考图选择。三种限制臂保持同一亮度范围、每段数量和棋盘留出；有意编辑态的单臂取样数依次为 2,681、1,063、934、11,120。近中性、取有色和混合的联合通过均为 2／4。十二个未编辑参考重放逐像素保持目标。原双图 13 号的四组仍为 0／4。上述取样使用真实前后对应值，回答的是「如果知道这些颜色怎么变，够不够重放」，没有测试系统能否从单张参考推知原色。

## 去留与复验

达到预定的两个方向门槛，可以对简单暖调做一次普通双图自动估计试验。该试验需要保留 Gold 200 的有色区域和浅色材质反例，同时检查未编辑参考与真实换灯的误传。当前证据只能支持验证该线索，通用候选还需要能补出非中性色的变化。独立评估留存，新版仍需遵循完整验收。

两遍分别 37.28 秒和 35.48 秒。24 张成片、图板、预测和数值回执逐字节一致。重新核对亮度段数量、棋盘隔离、无编辑保持和有真值的区域读数。既有工作台评分测试 4 项通过。 [全例数字、通过标记及哈希](2026-12-06-authored-neutral-anchor-ablation-summary.json)

复用[已有运行环境](2026-12-06-authored-reference-original-axes.md#复现)。在项目根目录执行，两个结果目录应为空闲新路径。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_authored_neutral_anchor_ablation.py" $b "$b/authored-neutral-anchor-ablation-repro-a"
& $py -X utf8 "$r/probe_authored_neutral_anchor_ablation.py" $b "$b/authored-neutral-anchor-ablation-repro-b" --reverse
~~~
