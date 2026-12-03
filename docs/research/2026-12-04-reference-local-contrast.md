# 局部亮度反差未能区分真实换灯和有意暖调

人像与室内的 16 个参考里，候选正确保住 8 个未编辑输入的目标原色，同时漏掉 8 个有意加暖输入。两个来源的 PNG 与 JPEG 成片组共 0／4 完整通过，另有 16 项原 13 号已通过的分项失守，其中主来源 14 项，Beyond RGB 压力组 2 项。停止用这套固定反差开启暖调。 [事前协议](../../experimental/adaptive-reference-20261113/reference-local-contrast-protocol.md) · [逐组数值和图件哈希](2026-12-04-reference-local-contrast-evidence.json)

## 为什么测，以及从成片看到什么

此前直接校正参考亮度时，已有真实作者有意压暗被反转的反例。线性曝光若只是全图同乘，相邻块取对数再相减会抵消增益。可以使用这种相对反差，在保留参考原有像素的情况下检查它是否携带编辑线索。本轮读数仅使用局部亮度，每张照片从暗、中、亮三个相对分段取反差分位。已测过的局部色比斜率还读取色度，也曾受场景起点影响。 [直接校正的反例](2026-12-04-iat-reference-luminance.md) · [此前的色度斜率](2026-12-03-reference-log-edge-style.md)

分析控制中固定 1.3 倍线性增益的特征最大差为 4.44×10⁻¹⁶，非线性亮度变换的欧氏距离为 0.257。实际参考四个尺度／方向组合中最小样本量为 309 对，超过 32 对的要求。MIT 与 Gros 互用另一来源的 PNG 中心时，PNG 及 JPEG 的两个编辑态均被归作关闭。Beyond RGB 的两组中心则一致把全部参考归作开启。差异随来源改变，成片里表现为主两组漏掉有意暖调，第三组把预设施加给未编辑照片。缺测回退没有触发。

| 实拍换灯后评分区 | 未编辑参考的偏差 13 号 → 候选 | 有意暖调参考的成片误差 13 号 → 候选 | 两张参考切换时的风格响应 |
| --- | ---: | ---: | ---: |
| Gros 左脸颊 | 4.44 → 0.00 | 2.38 → 6.98 | 57.5% → 0% |
| MIT 左白墙 | 15.68 → 0.00 | 12.54 → 6.97 | 64.0% → 0% |
| Beyond RGB 左墙 | 19.17 → 7.81 | 18.58 → 0.00 | 32.7% → 0% |

表内均为 PNG、既定目标和 80% 暖调。偏差及误差以 RGB8 计。仅看 MIT 的开态误差会得出改善印象，但候选关态和开态都输出目标原色。Beyond RGB 开态逐像素符合预期，但关态也输出同一配方。因而两组的真实参考切换响应均为零。 [人像本机对照](../../outputs/adaptive-reference-20261113/reference-local-contrast-a/gros/png/compare.png) · [室内本机对照](../../outputs/adaptive-reference-20261113/reference-local-contrast-a/mit/png/compare.png) · [Beyond RGB 本机对照](../../outputs/adaptive-reference-20261113/reference-local-contrast-a/beyond_rgb/png/compare.png)

## 复验与后续

本轮复用 13 号工作台已经导出的原尺寸基线。候选是离线闭集渲染，沿用诊断已知的同一调色表、原图保持、同图检查及缺测回退。先保存读数和全部候选，再读既有预期图评分。闭集使用固定配方，24 张输入都已用于开发。本轮无需权重训练或产品接入。两遍正反序各用约 27 秒，24 张候选、6 张同图、6 张对照板和 3 个 JSON 共 39 个文件逐字节一致。独立重读图件，逐像素核对所有输出分支和同图，复算了 56 组区域里的关态误差、开态误差和响应幅度。

实拍换灯和真实后期的线索目前不能靠固定亮度反差和最近中心归类。继续更换反差统计缺少晋级依据。后续优先核验能覆盖独立拍摄来源的训练资料，同一档真实换灯须有明确身份，同一作者的调色须有可匹配的前后图。只有素材满足既有准入，再考虑训练。1.3 的交付入口和 13 号的研究入口按 [阶段交接](2026-12-03-portrait-delivery-handoff.md) 使用。跨场景画质、独立自然评价及完整视频验收仍未完成。

沿用 [原开发归档和 Python 环境](2026-12-03-reference-log-edge-style.md#去留决定及复核)，从仓库根目录运行。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$run = 'experimental/adaptive-reference-20261113/probe_reference_local_contrast.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py $run $base "$base/reference-local-contrast-new-a"
& $py $run $base "$base/reference-local-contrast-new-b" --reverse
~~~
