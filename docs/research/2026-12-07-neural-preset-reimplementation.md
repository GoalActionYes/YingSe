# Neural Preset 第三方复现未通过跨场景人像筛查

发布检查点在第一组剪映对照上减轻了浅背景的青偏，但脸颊冷偏从 35.37 增至 40.62 RGB8。在 Gros 中档混光上，左颊从反向响应改为沿正确方向变化，暖调幅度仍不足。已按事前标准结束这项固定配置。 [事前协议](../../experimental/adaptive-reference-20261113/neural-preset-reimplementation-protocol.md) · [本机人像并排图](../../outputs/adaptive-reference-20261113/neural-preset-dy112-20261207-final-forward/jianying-comparison.png)

## 方法和比较

使用 DY112 对 Neural Preset 的第三方实现和其 README 链接的 `best.ckpt`。原模型从目标预测去色矩阵，从参考预测着色矩阵，作用于同一目标像素。两图沿用发布入口的 256 × 256 双线性分析及原生浮点前向。原尺寸依次重放同两份三乘三矩阵，在分析尺寸逐浮点值核对原生前向。量化按发布求值脚本裁切后截断，再按映色现有强度流程合成。模型仅收到普通目标和参考，已知作者效果和测区用于离线评分。 [固定复现仓库](https://github.com/DY112/Neural-Preset/tree/5992c5b48a189051a11813b9b8095229cb032ce2)

| 第一组跨场景人像 | 原映色，同尺寸 PNG | 第三方复现 |
| --- | ---: | ---: |
| 青光参考引起的双颊冷向 | 35.37 | 40.62 |
| 参考加暖时的双颊暖向 | 10.40 | 18.86 |
| 青光参考引起的左侧浅背景冷向绝对值 | 10.21 | 5.87 |
| 青光参考引起的右侧浅背景冷向绝对值 | 5.54 | 4.42 |

单位为 RGB8。该组用同一原图为旁路基准。剪映 80 档原生预览的暖调响应为 10.47，事前允许 ±2。两项脸颊指标均未过线，两处浅背景有改善，四个测区未新增高光端点。表内的原映色数值来自上一轮 PNG 重放，并排图的旧映色用于观感比较，采用留存 MP4 的第 1 秒。同一份原生预览和映色成片的比较及导出限制沿用已有记录。 [既有竞品成片与原生预览](2026-12-07-current-course-vs-jianying.md) · [PNG 基线](2026-12-07-reference-clipped-chroma.md)

## 跨素材结果

Gros 五档完整通过 0／5，四个实际作者方向完整通过 0／4。Gros 中档左颊的暖向由 −7.2% 变为 42.2%，右颊由 8.8% 变为 49.7%，低于 75% 的风格线。该档未编辑参考仍令两个脸颊偏离原色 26.02／24.46 RGB8。与既有结果相比，最严重一张新增通道端点的像素占比为 7.48%。无人渐变样片同图直出误差为 3.77 RGB8，已知统一调色误差为 6.46 RGB8。 [五灯档并排图](../../outputs/adaptive-reference-20261113/neural-preset-dy112-20261207-final-forward/gros-comparison.png) · [作者样片并排图](../../outputs/adaptive-reference-20261113/neural-preset-dy112-20261207-final-forward/authors-comparison.png) · [数值与文件身份](2026-12-07-neural-preset-reimplementation-evidence.json)

这一结果表明，使用这套单独预测的矩阵，仍会把未编辑参考的现场色光传到目标。它也没有补全 Gros 中档的肤色响应。浅背景的改善可作为后续比较项。继续选择方案时应查找能从输入提供现场光和有意编辑的区分依据，以及能用实际作者调色验证这项区分的资料。此次使用已消费的开发样片，正式独立评估、真人评价与视频回归仍待候选达标后执行。

## 复现

现有 PyTorch 2.6.0 在 CPU 双线程运行。四份上游文件共 45,723 字节，以固定 Git blob 和 SHA-256 核对，公开研究检查点为 56,465,448 字节。该文件包含训练配置，默认纯权重加载拒绝其配置类型。验证仅将固定的 OmegaConf 名称映射到无方法的占位类，继续启用 `weights_only=True`，严格加载 362 个网络状态张量。未安装依赖或训练。正序与反序分别用时 13.06、13.05 秒，29 份 PNG 与回执逐字节一致。另从落盘 PNG 独立复算 68 项颜色和区域读数。课程版继续使用原调色算法。

将 [运行脚本中的五份固定文件](../../experimental/adaptive-reference-20261113/probe_neural_preset_reimplementation.py) 放入本机 `neural-preset-dy112-20261207-assets`。源码和许可取固定提交，检查点取该提交 README 的公开链接。按[已有五灯档环境](2026-12-07-gros-video-light.md#本机复验)加载研究依赖，使用既有本机素材和全新输出目录。媒体、权重及第三方源码留在本机。此次只提交研究脚本、协议、数值摘要和报告。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$script = "$r/probe_neural_preset_reimplementation.py"
$assets = "$b/neural-preset-dy112-20261207-assets"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $script $b $assets "$b/neural-preset-repro-$stamp-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $script $b $assets "$b/neural-preset-repro-$stamp-b" --reverse
~~~
