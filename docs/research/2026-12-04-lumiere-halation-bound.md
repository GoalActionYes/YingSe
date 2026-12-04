
# 光晕能改变 Portra 的浅色表现，无法解释 Velvia 浅袖的主要误差

在上一轮关闭颗粒的两张实拍人像上，只把 Lumière 原生光晕量从 1 改为 0。室外 Velvia 浅袖的原生 80% 成片平均改变 0.42 RGB8，现有配对重放误差从 5.79 降至 5.72，仍高于 3 的门槛。对有充分样本支持的相同输入 RGB 值，参考与浅袖的后态中位差从 3.49 到 3.51 RGB8。固定光晕干预到此停止，普通双图维持原验证目标。 [事前协议](../../experimental/adaptive-reference-20261113/lumiere-halation-bound-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/lumiere-no-halo-result-a/compare.png) · [数值摘要](2026-12-04-lumiere-halation-bound-evidence.json)

## 为什么检验光晕

同款胶片中，单像素颜色表没有邻域和整幅图的信息。Lumière 在胶片响应前把多级模糊亮区按胶片颜色加到输入，在自动状态下还以全幅高光比例缩放该项。不同内容产生不同的光晕，即使局部输入 RGB 相同。这是源代码支持、可以单独关掉的因素。两张无胶片原图的新旧输出逐像素相同，曝光、开片亮暗调整、白平衡等运行设置逐项一致，四组前后继续通过配准。 [Lumière 原生实现](https://github.com/DatanoiseTV/lumiere/blob/5819ecdb67b6b524b26aa00e9f282973a99978b8/web/src/gpu/shaders.ts) · [固定的无颗粒档案](2026-12-04-lumiere-grain-color-bound.md)

使用相同的三次拟合、参考留出和 80% 强度。每臂以自身开关下的目标标准成片评分，两者的原生差值也单独报告。实际配对重放以已知参考前后图生成，用目标真值得到的误差下界只用于离线诊断。

| 目标与测区 | 原生光晕开关差 | 重放误差，开 → 关 | 相同 RGB 的跨场景后态差，开 → 关 |
| --- | ---: | ---: | ---: |
| 室外 Velvia，浅袖 | 0.42 | 5.79 → 5.72 | 3.49 → 3.51 |
| 室外 Portra，浅袖 | 0.77 | 0.60 → 1.60 | 1.68 → 0.42 |
| 室内 Portra，白墙 | 0.80 | 0.36 → 0.25 | 同色覆盖不足 |
| 室内 Velvia，白墙 | 0.24 | 1.59 → 1.64 | 同色覆盖不足 |

数值均以 RGB8 码值为单位。袖口比较的 2,400 个像素中，同码支持仍覆盖 841 个，开关没有改变支持率。Velvia 浅袖的目标已知时按 RGB 单表下界为 0.29，重放风格响应约 94.1%，绝对误差仍为 5.72。此处有应该传出的变化，幅度接近并未解决实际颜色方向或通道误差。原生光晕直接作用不足 0.5，重放未过线，不能解释这处主要偏差。

Portra 是实际生效的对照，说明开关有能力改变浅色表现。室外 Portra 的共有码值差异更小，映射对整个浅袖的风格响应却由 109.1% 降至 70.7%，因此全部配对方向通过数由 3／4 降为 2／4。同色区域的平均差变小不能保证成片进步。

后续若用这组反例作机制核对，应优先比较默认输出色域裁切之前和之后保留的颜色信息。输出前若能分开目标和参考的同码值，才有依据考虑对普通图片可用的线索。当前两个人像均已消费，结论只覆盖这两款原生模拟及登记场景。

## 复核与复跑

两次固定显影耗时 14.22、14.77 秒，拟合出片 12.21、12.18 秒，评分 8.56、8.54 秒。6 张新原生图、4 张重放及 1 张对照图逐件相同，评分解析相同，评分前预测回执同哈希。独立从 PNG 复算整图、双颊和浅色区的 48 项原生差、变化像素数及重放误差，以及四项浅袖共有码值比较。原关闭颗粒入口重跑仍输出相同六张图，四项既有评分测试通过。原图、外部应用构建及完整成片全留本机。

复用前轮环境。对任一空目录导出，重新核对工具固定 SHA-256。反序原生导出和 fit 阶段均使用其反序选项，生成两遍预测后再执行评分。 [依赖与原件准备](2026-12-04-lumiere-portrait-stocks.md#核验和复现)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$tool = "$b/lumiere-portrait-tool-20261204"
$source = "$b/pixls-creator-gold200-source-a"
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$old = "$b/lumiere-no-grain-native-a"
$parent = "$b/lumiere-no-grain-bound-a"
$native = "$b/lumiere-no-halo-recheck-native"
$output = "$b/lumiere-no-halo-recheck"
$py = './.tools/adaptive-env/Scripts/python.exe'
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source $native $playwright $edge --no-grain --no-halation
& $py "$e/probe_lumiere_halation_bound.py" fit $old $native $parent $output
& $py "$e/probe_lumiere_halation_bound.py" score $old $native $parent $output
~~~
