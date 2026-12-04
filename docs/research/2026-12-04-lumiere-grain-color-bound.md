
# 关闭颗粒后两种浅色失败分开，Velvia 浅袖仍要适配目标

使用同两张实拍 RAW 和同一份 Lumière 构建。只将胶片颗粒量从 1 改为 0，原三次配对重放从 1／4 增至 3／4。Portra 室内白墙误差从 3.05 降至 0.36 RGB8。Velvia 室外浅袖仍为 5.79 RGB8。同一个输入 RGB 出现在参考和浅袖时，去掉颗粒后两边的预期输出仍有差别。 [事前协议](../../experimental/adaptive-reference-20261113/lumiere-grain-color-bound-protocol.md) · [本机重放与同色查表对照](../../outputs/adaptive-reference-20261113/lumiere-no-grain-bound-a/compare.png) · [机器摘要](2026-12-04-lumiere-grain-color-bound-evidence.json)

## 配对重放发生了什么

两张目标和参考分别来自两个已用摄影来源。零曝光偏移下的内置显影设置、白平衡、胶片与源文件身份一致，读取的回执仅颗粒量变化。两张无胶片原图逐像素相同，四个去颗粒原生前后配对均通过既有位置核验。分别用相应参考的原图和显影成片拟合，再对各自颗粒设置的目标成片评分。四个新预测全部先保存，跟随原来的 80% 强度与 3 RGB8 和风格门槛。普通双图的输入形式没有参与本轮诊断。 [原始出片与素材许可](2026-12-04-lumiere-portrait-stocks.md)

| 目标与风格 | 测区 | 三次配对重放误差，颗粒开 → 关 | 目标已知时最优 RGB 表下界，颗粒开 → 关 |
| --- | --- | ---: | ---: |
| 室内 Portra | 白墙 | 3.05 → 0.36 | 1.75 → 0.19 |
| 室内 Portra | 右脸颊 | 3.06 → 0.65 | 0.31 → 0.01 |
| 室外 Portra | 右脸颊 | 3.30 → 0.86 | 0.23 → 0.01 |
| 室内 Velvia | 整图 | 1.72 → 1.59 | 0.61 → 0.18 |
| 室外 Velvia | 浅袖 | 5.73 → 5.79 | 0.61 → 0.30 |

误差单位为 RGB8 MAE。离线最优表接收目标真值。把目标每个区域的输入像素按完全相同的 RGB8 分组，取每组各通道后态中位数。对按 RGB 固定输出的任意映射，该值都是该区最低可达 MAE，单例色可由表精确复现。表内区域下界各自最小化，另保存一个整图共同最小化的实际查表成片。本轮两款、两张和两种颗粒设置的所有测区下界均低于 3，局部 RGB8 多值冲突尚不足以排除任意全局映射。它也不能保证普通双图可以估出这个表。

## 同色能否直接从参考复制

在 2,400 个浅袖像素中，完全同色的交集为 26 种码值。要求同一色在参考整图和目标浅袖至少各出现 8 次后，剩 8 种码值，覆盖目标浅袖 841 个像素，即 35.0%。颗粒关闭后，Velvia 在这些相同码值上的场景间输出中位数仍平均相差 3.49 RGB8，开启时为 3.45。Portra 的相同代码和覆盖下，关闭后的差值为 1.68。这个差值是共有码值上的中位输出差异，缺少全区覆盖，也不代表任意颜色表在该区的误差下界。

其余登记区域的可信同色覆盖低于 10%，保留数据并标为不足。上轮 24,576 个拟合样本的近色覆盖与本轮参考整图的精确同色覆盖使用不同的样本范围和最低计数，不能直接比较比例。室外 Velvia 浅袖关闭颗粒后三次重放仍有 5.79，而同一目标的理论下界为 0.30。该对照支持先验证目标适配所需的信息。优先分辨默认显影后的亮度编码、源图通道裁切和邻域对比能否解释共同码值差异，再决定是否引入新输入特征。维持现有普通双图成片要求。

## 复核与复现

两遍原生导出分别为 15.47 和 15.09 秒，两遍拟合和生成目标成片为 12.13 和 12.07 秒，评分为 13.75 和 13.87 秒。6 张新原生图、4 张重放图、8 张目标真值查表图和 1 张对照板逐件字节相同。两遍拟合清单同哈希，评分解析结果一致。独立重算 24 项手工测区下界、24 项共有颜色比较、8 张全图查表误差和 12 项配对重放区域误差。原生导出默认入口复跑仍得到原有的六张图，四项现有评分测试通过。

复用前轮固定的公开应用构建、RAW、Playwright 和映色研究环境。仅新增可选的关闭颗粒开关。 [前轮环境和取件方式](2026-12-04-lumiere-portrait-stocks.md#核验和复现)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$tool = "$b/lumiere-portrait-tool-20261204"
$source = "$b/pixls-creator-gold200-source-a"
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$original = "$b/lumiere-portrait-stocks-fixed-a"
$report = "$b/lumiere-portrait-stocks-verified-a"
$native = "$b/lumiere-no-grain-recheck-native"
$output = "$b/lumiere-no-grain-recheck"
$py = './.tools/adaptive-env/Scripts/python.exe'
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source $native $playwright $edge --no-grain
& $py "$e/probe_lumiere_grain_color_bound.py" fit $original $native $report $output
& $py "$e/probe_lumiere_grain_color_bound.py" score $original $native $report $output
~~~

反序重放使用新目录，原生导出和 fit 阶段增加 `--reverse`。原图、外部工具、颗粒控制成片和带目标答案的查表图均保留在本机。
