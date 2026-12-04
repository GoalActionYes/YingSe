
# 两款原生胶片显影的人像对照揭示局部反向与浅色过调

把室内白墙人像和室外人像分别以无胶片、Portra 400、Velvia 50 原生显影，再交叉使用普通参考。稳定 1.3、13 号和固定减半均未通过任一原定组合。13 号在未加胶片时已经让室内白墙偏离 13.76 RGB8，使用 Velvia 参考后室内整图得到 83.3% 的预期变化，但右脸颊变动方向相反。额外提供参考前后图的颜色重放，只在四个有意编辑方向中的一个同时通过所有测区。 [事前协议](../../experimental/adaptive-reference-20261113/lumiere-portrait-stock-protocol.md) · [机器摘要](2026-12-04-lumiere-portrait-stocks-evidence.json)

## 这次能检查什么

两张人像分别由不同摄影者在室内和室外拍摄，此前用过同一个社区创作者的 Gold 200 编辑。那一款在额外使用参考前后图时两个方向都能过线。本轮为同一对实拍增加两种不同的真实软件显影，让两张人像分别执行同一款显影。Lumière 的两款胶片来自固定公开应用构建所附的相机 RAW 显影、胶片模拟和输出流程。前后共享开片曝光、白平衡和同一颗粒随机源，只改变胶片。胶片标签表示该软件的模拟成片。两张照片仍属于已消费开发素材，其摄影者发布的个人成片未用于计分。 [Lumière 原生实现](https://github.com/DatanoiseTV/lumiere/tree/5819ecdb67b6b524b26aa00e9f282973a99978b8) · [原件、区分两位摄影者及许可](2026-12-03-pixls-creator-gold200.md)

六张标准图均为 733 × 1100 PNG。四个显影开关通过原结构对齐，梯度余弦 0.9772–0.9925，最大平移约 0.022 像素。两位人像的脸颊及各自的白墙、浅袖在无胶片原图上登记，另沿用自动区域的整图、近中性色和浅近中性色。用正常工作台分析和导出，以 80% 强度与作者工具同状态显影混合的成片作离线比较。参考只输入一张图片。离线配对臂另读取同一参考的无胶片照片，不能当作普通双图。 [冻结测区](../../experimental/adaptive-reference-20261113/lumiere-portrait-stock-regions.json)

## 代表性出片结果

| 方向与测区 | 稳定版 1.3 | 13 号 | 固定减半 | 已知参考前后 | 13 号传递的风格变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 无胶片，室外 → 室内白墙 | 25.30 | 13.76 | 7.07 | 0.00 | — |
| Portra，室外 → 室内白墙 | 15.85 | 5.76 | 4.07 | 3.05 | 12.0% |
| Velvia，室外 → 室内整图 | 10.56 | 8.13 | 7.43 | 1.72 | 83.3% |
| Velvia，室外 → 室内右脸颊 | 8.04 | 7.49 | 5.87 | 2.74 | −10.0% |
| Portra，室内 → 室外右脸颊 | 10.97 | 6.12 | 8.14 | 3.30 | 55.8% |
| Velvia，室内 → 室外浅袖 | 9.82 | 5.10 | 9.55 | 5.73 | 76.1% |

误差为 RGB8 MAE。风格变化按有无胶片两次实际出片之差计算，预期明显变化时须在 75%–125% 内。整图风格变化的投影在区间内，局部仍可能走反或超量，室内 Velvia 的白墙传出 143.4%。室外 Velvia 浅袖用配对重放仍误差 5.73 RGB8，高于 13 号的 5.10。Portra 室内白墙的 3.05 也超过固定的 3 RGB8 门槛。四个编辑方向中只有室外参考到室内 Velvia 的配对重放通过联合检查，两份已知无编辑的配对臂按原图保留。普通三臂均为 0／6。 [本机软件对照](../../outputs/adaptive-reference-20261113/lumiere-portrait-stocks-verified-a/compare.png) · [本机配对与预期对照](../../outputs/adaptive-reference-20261113/lumiere-portrait-stocks-verified-a/compare-diagnostic.png)

这组标准图可用来同时约束假改善。只减弱强度会让一些脸颊更接近目标，但室外 Portra 右脸颊反而从 6.12 到 8.14，室外 Velvia 浅袖从 5.10 到 9.55。已知配方依然存在目标高光适配差异。在正式训练或选型前，下一项诊断可用已保存的两张参考和成片，检查浅袖误差究竟来自参考没覆盖对应亮度，还是既有颜色重放在该亮度范围内就不够准确。这批照片只供开发复验。

## 核验和复现

浏览器工具文件合计 6,260,619 字节，按固定摘要验证后，只经回环接口服务浏览器。未使用 Lumière 展示页中未公开许可的肖像。首次原生复跑发现打开时自动生成颗粒随机源，四张开态图两次相差 1.18–3.24 RGB8。正式协议在工作台出片前固定随机源为 314159，保留两款胶片的颗粒，正反两遍六张原生 PNG 逐字节一致。两遍原生显影分别耗时 14.71、15.06 秒，两遍工作台导出与评分分别耗时 41.26、41.31 秒。正常工作台 12 张跨图成片和 4 张同图成片逐件一致。另计两张对照板、6 张固定减半和 6 张离线配对，两遍共 30 份固定 PNG 逐件同哈希。临时任务目录有 16 份对应成片，按哈希比较一致。报告字节顺序不同，解析后数值一致。协议和测区摘要统一用 LF，便于检出后的复核。从落盘 PNG 独立复算 144 项 RGB8 误差及风格响应。四项已有工作台评分测试通过。图片原件、外部浏览器构建、成片和完整回执在本机。

复跑从 GitHub Pages 作者应用取得同名工具文件，比较代码固定的 SHA-256，保存到工具目录。在原 Negs 试验的素材目录复用两张 RAW。使用已配置的本机工作台依赖、Edge 和既有 Playwright，选择新输出目录。 [作者应用入口](https://datanoisetv.github.io/lumiere/app/) · [工作台环境](2026-12-03-pixls-creator-gold200.md#复现)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$tool = "$b/lumiere-portrait-tool-20261204"
$source = "$b/pixls-creator-gold200-source-a"
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source "$b/lumiere-recheck-native-a" $playwright $edge
node "$e/export_lumiere_portrait_stocks.cjs" $tool $source "$b/lumiere-recheck-native-b" $playwright $edge --reverse
& ./.tools/adaptive-env/Scripts/python.exe "$e/probe_lumiere_portrait_stocks.py" "$b/lumiere-recheck-native-a" "$b/lumiere-recheck-a"
& ./.tools/adaptive-env/Scripts/python.exe "$e/probe_lumiere_portrait_stocks.py" "$b/lumiere-recheck-native-b" "$b/lumiere-recheck-b" --reverse
~~~
