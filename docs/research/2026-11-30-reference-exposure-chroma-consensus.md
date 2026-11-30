# 参考曝光一致性试验与固定亮度界限

仅调色度的候选在四套开发素材上完整通过 0／20。给同一参考降低曝光，13 号成片的色度确实会变化。取正常、低半档和低一档三张成片的色度中位数，可以减小一组白墙跨灯波动，但该墙仍明显偏离原有底色，预期暖色也基本没有迁移。继续沿用 13 号原成片亮度时，20 个开发组合中的 18 个已经无法满足至少一个原色保持门槛。停止这条固定亮度路线。[事前协议](../../experimental/adaptive-reference-20261113/reference-exposure-chroma-consensus-protocol.md) · [数值和回执](2026-11-30-reference-exposure-chroma-consensus-evidence.json)

## 为什么做这轮试验

13 号处理某些跨场景参考时，白墙和肤色会随着参考的照明变化。较早的单档亮度归一化和无条件扣除目标亮度偏移都出现过迁移不足。把同一参考的线性 RGB 同比缩放，可以先测明暗变化是否足以扰动引擎的色度输出。缩放在线性域进行，输入随后重新编码成 RGB8。本试验测的是对这种显示输入扰动的响应。真实换灯、相机显影、裁切和参考作者的意图仍需要各自的证据。[先前扣偏反例](2026-11-29-grade-drift-removal.md) · [统一工作台基准](2026-11-29-warmth-development-workbench.md)

本轮依赖 13 号空间网格渲染和统一工作台原有四套评分。沿用 80% 强度及冻结的 80 张工作台成片。原参考、降 0.5 EV、降 1 EV 分别对应一张全尺寸输出。候选逐像素取三张输出的 R−Y′、B−Y′ 中位数，并保持第一张的亮度 Y′。另用全图统一缩减色度作对照。候选计算只接收普通参考图与目标图。试验直接调用 13 号渲染，四套各重算两张正常参考，八张均与普通工作台逐像素一致。

## 实际成片与判定

| 开发组合 | 组合数 | 原 13 号完整通过 | 三档色度完整通过 | 统一减色完整通过 | 三档色度新增／退化分项 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 无人浅墙 | 6 | 0 | 0 | 0 | 3／1 |
| 暖墙 | 2 | 0 | 0 | 0 | 4／0 |
| 暖肤 | 6 | 0 | 0 | 0 | 2／3 |
| Film B | 6 | 0 | 0 | 0 | 14／12 |

Beyond RGB 左墙是见效的例子。开关风格两种状态的跨灯差，由 3.42／3.45 降到 2.12／2.13 RGB8，越过 3 RGB8 的稳定线。同一墙面在关闭风格时仍偏离目标原图 21.38／19.51 RGB8，开启后的暖色响应分别约为预期的 0.56%／0.89%。Film B 的 12 个原通过分项发生退化。所有测试臂的八个同图控制均逐像素保留。三张历史正确的 Film B 只用于重建恒等检查，三张均一致。[Beyond RGB 成片](../../outputs/adaptive-reference-20261113/reference-exposure-chroma-consensus-a/comparison/wall/beyond_rgb/comparison.png) · [MIT 成片](../../outputs/adaptive-reference-20261113/reference-exposure-chroma-consensus-a/comparison/wall/mit/comparison.png) · [Film B 成片](../../outputs/adaptive-reference-20261113/reference-exposure-chroma-consensus-a/comparison/film/01-from-02/comparison.png)

降半档和一档时，两个色度分量对原输出的平均绝对差中位数分别为 1.64 和 2.35 RGB8。合成后相对原 13 的全图 RGB 平均绝对差中位数为 0.91，单像素亮度误差最大为 0.4998。80 张中有 33 张的色度距目标原色比 13 更远，统一减色系数上限为 1，实际色度 RMS 最大仍差 3.54。这个对照只覆盖统一减弱。再用原有端点计数检查，候选单张最多有 11.96% 的像素新增至少一个 0 或 255 通道，相对 13 的中位数为 0。

## EGM 复核与固定亮度的限制

EGM 指出三个档位的响应单调时，中位数等于中间档。追加比较复用已出片的半档色度并保持原亮度，无需再次推理。与三档方案相同的像素比例在 80 张中的中位数为 44.09%。两法成片差的最大单张 RGB8 平均绝对误差为 0.98。单取半档仍为 0／20，并丢失 Film B 的 14 个原通过分项。

复核随后用目标原图和原 13 号成片计算只改色度的理论下限。Y′ 是 RGB8 码值的 BT.709 加权亮度，最大通道权重为 0.7152。若新像素的 Y′ 与 13 号相差至多 0.5，设原 13 号和目标像素的亮度绝对差为 D，则新像素对目标的三通道平均绝对误差至少为 `max(D − 0.5, 0) / (3 × 0.7152)`。平均到原评分区后，6／6 无人浅墙、2／2 暖墙、6／6 暖肤和 4／6 Film B 至少有一处必过的关闭风格测区已经超过 3 RGB8。Beyond RGB 左墙两种灯档的理论下限分别为 7.98 和 7.71 RGB8。剩余两组 Film B 仍受完整评分约束。该下限只针对规定亮度误差内的映射及本批照片。

下一轮候选需要同时允许亮度和色度变化，且在同一次开发试跑中证明目标底色得到校正、参考风格仍能迁移。先找普通两图中可区分这两类作用的新信号，并与无条件把亮度拉回原图的旧失败对照。现阶段未接入产品，独立图像、真人评价和视频验收待有开发过线的候选后执行。逐位置的空间效果不能完整写入普通 CUBE。

## 复现

两遍共核对 444 张 PNG、输出回执与评分 JSON，共 446 个文件逐字节一致。第二遍渲染与评分耗时 147.26 秒，训练耗时为零。观察到 14 张登记的预期效果图均在输出回执写入后才首次打开。登记清单和历史结果元数据可在运行前读取。曝光变体哈希存于最终诊断，核心方案的成片哈希存于评分前回执。文件打开观察只记录本进程的指定文件。现有四项工作台评分测试全部通过。

在项目根使用现有研究环境及本机冻结工作台输出。指定新的输出目录。素材、成片、模型权重和完整本机日志随项目环境保留。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/test_warmth_development_workbench.py
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_exposure_chroma_consensus.py $base "$base/reference-exposure-chroma-consensus-new"
~~~

复核可用已输出的 `exposure-variants/<组合>/<状态>-half-stop.png` 成片，取其两路色度，并将三档合成中的亮度输入保持为原 13 的 Y′。再用同一工作台评分器复算。固定亮度下限使用 `score_cases` 所调用评分器的同一批目标测区，对每组两张关闭风格的基准成片逐像素应用上式。
