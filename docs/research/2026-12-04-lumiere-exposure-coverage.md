
# 增加参考曝光档位，仍未修正室外人像的浅袖

在同一张参考 RAW 上增加 −1 和 +1 EV 的无胶片及同款胶片成片，用现有三次映射重放。室外 Velvia 浅袖的近邻覆盖由 0% 升至 13%，相对预期的误差由 5.80 到 5.79 RGB8，几乎相同，风格响应从 93.5% 掉到 74.0%。原档四个方向通过一个，增加曝光后通过零个。固定三档补样路线到此停止。 [事前协议](../../experimental/adaptive-reference-20261113/lumiere-exposure-coverage-protocol.md) · [实图对照](../../outputs/adaptive-reference-20261113/lumiere-coverage-result-a/compare.png) · [机器复核](2026-12-04-lumiere-exposure-coverage-evidence.json)

## 同样的拟合预算下，覆盖和出片发生了什么

两幅不同摄影者的 RAW 及前轮两款工具显影保持原样。为参考分别再做两档曝光，每档保留相同的胶片开关和其余设置。比较原档 24,576 个拟合样本和三档各 8,192 个样本。两者沿用相同的棋盘留出、端点规则、三次映射和 80% 强度。六张 0 EV 显影与原始归档逐字节一致。所有 12 个显影前后配对通过既有配准。目标编辑图只由评分端用于对照，成片先于打分保存。 [前轮人像原件和显影方法](2026-12-04-lumiere-portrait-stocks.md)

| 目标与风格 | 对应区域 | 可覆盖像素，原档 → 三档 | 成片误差，原档 → 三档 | 风格响应，原档 → 三档 |
| --- | --- | ---: | ---: | ---: |
| 室外 Velvia | 浅袖 | 0% → 13% | 5.80 → 5.79 | 93.5% → 74.0% |
| 室外 Portra | 浅袖 | 0% → 13% | 1.23 → 1.87 | 68.2% → 39.1% |
| 室内 Portra | 白墙 | 100% → 100% | 3.05 → 3.11 | 87.9% → 87.4% |
| 室内 Velvia | 白墙 | 100% → 100% | 1.69 → 2.58 | 87.7% → 78.8% |
| 室内 Velvia | 右脸颊 | 13.0% → 54.4% | 2.41 → 3.07 | 88.3% → 58.7% |

成片误差单位为 RGB8 MAE。可覆盖表示在参与拟合的参考非端点颜色里，存在 RGB8 欧氏距离不超过 12 的邻近色。室外浅袖的第 90 分位距离从 33.53 降至 22.83，明显增加的支持尚未覆盖大多数浅袖像素，因此缺色原因仍有待验证。室内白墙原档全部在固定半径内，Portra 仍超出 3 RGB8 门槛。这个例子表明，位于参考近邻范围内也可能存在拟合或跨场景适配误差。四个方向两种方法的 0 EV 参考留出都在 3 RGB8 内，但这项结果无法保证目标局部可靠。

室内 Velvia 的单档已通过，三档使右脸颊、浅近中性色中的风格响应失守。室外两张脸颊也有超过预定限制的退步。追加曝光同样改变了拟合样本权重，无法据此把误差变化归因于某段具体胶片算法。下阶段若继续研究局部颜色，应先检查有共同色值的亮区在两张已知成片里的期望变化是否一致，再决定改映射或采集覆盖，而非继续加曝光档位。当前结果仍是额外已知参考前后图的开发诊断。普通双图没有接入该做法。

## 验证与复现

原生显影耗时 48.60、29.30 秒，映射和导出耗时 40.28、21.38 秒，评分耗时 6.09、5.85 秒。两遍 18 张原生成片及 11 张重放与控制 PNG 逐件相同，评分解析一致，评分前预测清单同哈希。独立回读 64 项区域误差或风格响应、24 项覆盖及两张已知无编辑对照。另用新增脚本的原默认入口复跑，六张 PNG 仍逐件同哈希。四项已有的工作台评分测试通过。原 RAW、完整成片和第三方运行文件均留本机。

以前轮固定公开 Lumière 构建和素材为输入，沿用其本机环境与依赖。新增曝光开关默认关闭。两遍请选择不同的空输出目录，生成两遍预测后再用原 0 EV 成片评分。 [本机环境和固定资产](2026-12-04-lumiere-portrait-stocks.md#核验和复现)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$tool = "$b/lumiere-portrait-tool-20261204"
$source = "$b/pixls-creator-gold200-source-a"
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$py = './.tools/adaptive-env/Scripts/python.exe'
$parent = "$b/lumiere-portrait-stocks-verified-a"
$center = "$b/lumiere-portrait-stocks-fixed-a"
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source "$b/lumiere-coverage-recheck-native-a" $playwright $edge --coverage-bracket
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source "$b/lumiere-coverage-recheck-native-b" $playwright $edge --coverage-bracket --reverse
& $py "$e/probe_lumiere_exposure_coverage.py" render "$b/lumiere-coverage-recheck-native-a" $parent "$b/lumiere-coverage-recheck-a"
& $py "$e/probe_lumiere_exposure_coverage.py" render "$b/lumiere-coverage-recheck-native-b" $parent "$b/lumiere-coverage-recheck-b" --reverse
& $py "$e/probe_lumiere_exposure_coverage.py" score $center $parent "$b/lumiere-coverage-recheck-a"
& $py "$e/probe_lumiere_exposure_coverage.py" score $center $parent "$b/lumiere-coverage-recheck-b"
~~~
