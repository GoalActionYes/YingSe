# JPEG 增广下训练暖调判断的跨来源实测

上一轮基于红蓝细节的固定读数在一组 PNG 真人对照上完整通过，重存 JPEG 后却漏掉全部主样片中的有意暖调。本轮复用这条线索及三种简明颜色分布统计，实际训练两个小型线性判断器。两者唯一主要区别是训练时是否也读取同一照片的 JPEG85 重存。 [事前协议](../../experimental/adaptive-reference-20261113/warm-codec-training-protocol.md) · [固定读数和 JPEG 边界](2026-12-04-reference-channel-noise.md)

加入 JPEG 后，只多认对 1 张 JPEG，少认对 2 张 PNG；完整达标仍为 0／14。UW 未参与拟合的八张 JPEG 总正确数保持 4／8，但增广后正确判断只来自关闭态。结束该小模型的固定训练方式。

## 拍摄及训练边界

MIT 复印室、Gros 人像和 Ambient6K 静物各自按发布来源分组，轮流留出整个来源。UW 两段连续实拍始终作为外部开发参考，不进拟合。所有参考是同一固定调色表开、关交叉两档实拍，沿用整图闭集的诊断用途。核对 14 对打开状态，均可用同一固定色表从对应的关闭图片复现。Ambient6K 用真实光照差做负例，标签不需要假定其光色和暖调的方向接近。 [既有颜色近似样片](2026-11-30-global-warm-light-look-overlap.md) · [固定布景换灯](2026-12-04-ambient6k-portrait-transfer.md) · [UW 实拍](2026-12-03-uw-screen-light-control.md)

针对每个留出来源，两套 12 系数的岭回归共用同一组 PNG 特征的归一化参数及固定惩罚。一张原始参考的总权重保持一致，加入 JPEG 的训练臂把权重平分给原版本和压缩副本。三个主来源留出折分别使用 8–16 张不同参考，加入 JPEG 时共有 16–32 个编码视图。UW 的两套模型分别读取 20 张参考及其 40 个编码视图。所有模型以参考自身判定开关，实际输入为单张参考成片和目标原图。标签和相应现场灯档均留在离线侧。

目标是 AI Flash Portrait 档案中未编辑的 0480 人像，其原始拍摄来源没有进入判断器拟合。使用该目标与固定配方计算这道闭集的应有暖调。原本的专业补光成片不作为本轮答案。实际还要解决任意参考的风格识别与生成，已用项目开发来源均不能成为最终独立评估素材。

## 普通两张图的成片

| 留出参考来源 | JPEG，PNG 训练 | JPEG，JPEG 增广训练 | PNG，PNG 训练 | PNG，JPEG 增广训练 |
| --- | ---: | ---: | ---: | ---: |
| MIT | 2／4 | 2／4 | 2／4 | 2／4 |
| Gros | 2／4 | 2／4 | 2／4 | 2／4 |
| Ambient6K | 6／12 | 7／12 | 7／12 | 6／12 |
| UW | 4／8 | 4／8 | 5／8 | 4／8 |
| 合计 | 14／28 | 15／28 | 16／28 | 14／28 |

UW 第二段暖屏参考，正常 13 号在未加暖时令浅色区偏离 36.29 RGB8，开态只传递 23.2% 的预期变化。用 JPEG 增广训练后，未编辑 JPEG 能逐像素保住目标，真正加暖时仍原样输出，浅色区离预期成片差 9.57 RGB8，肤色差 6.34。MIT 两种训练都把两档真实灯光直接判成暖调。人像 Gros 又出现相反错误，两种训练都不触发其开态。 [UW 实际成片](../../outputs/adaptive-reference-20261113/warm-codec-training-verified-a/uw-zoom_video2/jpeg/compare.png) · [MIT 成片](../../outputs/adaptive-reference-20261113/warm-codec-training-verified-a/mit/jpeg/compare.png) · [Gros 成片](../../outputs/adaptive-reference-20261113/warm-codec-training-verified-a/gros/jpeg/compare.png)

作为结果解释，两套读出在 14 个 JPEG 同灯开关对中，都只在 12 对上给开态更高的分数。UW 的 JPEG 增广臂四个开关对中有两个分数方向错误。该结果只解释已经生成的输出，阈值和训练拆分按原协议。当前证据支持结束这组特征和 JPEG 增广训练的固定组合。后续仍需能区分有意调色与实际拍摄底色的监督数据。

## 复现

本机准备与两版正常导出耗时 167.01 秒，各导出 56 张，每版另核对一张同图。定稿两次按正反次序运行，分别用时 60.17 和 61.34 秒。每遍 112 张候选、28 张同图、14 张图板和 3 个 JSON，共 157 件逐文件一致。用独立最小二乘实现复核八次拟合，核对全部 112 个正常工作台成片及 112 张候选，重算 168 项分灯区域指标。初版图板漏显示第六列的预期图，反序报告的退化列表也因顺序不同而未通过字节比对。定稿把预期效果移到顶行并固定列表顺序，重新运行取得本节结果。 [文件身份和数值证据](2026-12-04-warm-codec-training-evidence.json)

原材料与环境沿用 [前一轮工作台的依赖](2026-12-04-reference-channel-noise.md#复验与决定) 及 [13 号和 1.3 的实拍出图](2026-12-03-uw-screen-light-control.md#正常软件出片)。第一条命令会准备相同原图的 PNG、JPEG、特征和两个标准工作台的成片。第二和第三条复用冻结输出。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_warm_codec_training.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python $driver prepare $base "$base/warm-codec-training-source-new"
& $python $driver results $base "$base/warm-codec-training-source-new" "$base/warm-codec-training-new-a"
& $python $driver results $base "$base/warm-codec-training-source-new" "$base/warm-codec-training-new-b" --reverse
~~~
