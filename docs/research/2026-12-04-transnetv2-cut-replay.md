# 旧 13 号切镜复查与实际导出重放

旧 13 号在真实剪辑中漏掉同一布景换丝巾的一处硬切。默认 FFmpeg 找到了漏切，但在受控负例中会重置。默认 PySceneDetect 找到了漏切，也漏掉另一处真切。本轮复用官方 TransNet V2，希望利用切点前后多帧判断画面改变是否持续。随后用一个独立的诊断导出测量已知切点的重置收益。 [事前协议](../../experimental/adaptive-reference-20261113/transnetv2-cut-protocol.md) · [之前的成片和开源对照](2026-12-04-douka-native-cuts.md)

## 开源工具结果

| 输入 | 旧 13 号 | TransNet V2 默认 | 判定 |
| --- | --- | --- | --- |
| DOUKA Paris 真实丝巾剪辑 | 46、622、730 | 46、264、622、730 | 四处已登记硬切全部命中 |
| 室内接街景 | 104 | 104 | 命中 |
| 半幅遮挡再解除 | 24、36 | 24、36 | 两处误报 |
| 短时整图变亮再恢复 | 24、36 | 24、36 | 两处误报 |
| 连续人物运动、真实人物遮挡、真实行人横穿 | 无 | 无 | 三条无事件 |
| 同一机位片段回跳到开头 | 无 | 无 | 单独记录 |

真实剪辑已登记的两段连续运动和失焦窗口都没有额外事件。预测位置由工具发布的场景首帧规则给出。单帧概率首次越线的位置在真切前一帧，工具给出的新场景起始帧与标注相同。受控遮挡和变亮都按同一规则误报。这项默认检测没有通过负例要求，未接入演示版。 [原始源码与 MIT 许可](https://github.com/soCzech/TransNetV2/tree/85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed) · [作者说明](https://github.com/soCzech/TransNetV2/blob/85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed/inference/README.md)

第一遍 900 帧的检测解码为 0.69 秒，CPU 单独推理为 26.16 秒，模型加载为 7.03 秒。这些计时属于离线切点检测。旧 13 号原有画质、音频和后续导出仍由另一个工作台流程验证。 [旧 13 号实调和播放](https://github.com/GoalActionYes/YingSe/blob/44fca3586e275de74d1f804ab282dd26adc488e0/docs/OLD13_VIDEO_REVIEW.md)

## 已知切点重放

同一输入、权重和参考，仍用旧 13 号的 HTTP 导出入口。在离线验证中，于已经人工标注的第 264 帧调用旧版重置。基线到诊断的逐帧差异如下。 [两次检测、分值及用时](2026-12-04-transnetv2-cut-evidence.json) · [基线和诊断出片哈希与逐帧数据](2026-12-04-cut-replay-evidence.json)

| 帧 | 编码前平均差（基线 → 诊断） | 编码前 P95（基线 → 诊断） | MP4 对同帧参照平均差（基线 → 诊断） |
| --- | ---: | ---: | ---: |
| 264 | 4.91 → 0.00 | 13 → 0 | 4.42 → 1.55 |
| 265 | 4.10 → <0.01 | 11 → 0 | 3.81 → 1.53 |
| 266 | 3.39 → 0.04 | 9 → 0 | 3.19 → 1.59 |
| 267 | 2.77 → 0.20 | 8 → 1 | 2.59 → 1.70 |
| 268 | 2.24 → 0.17 | 6 → 1 | 2.19 → 1.73 |

诊断前五帧的历史残留全部超线，诊断后五帧均通过原有的编码前门槛。首帧的 1.55 RGB8 差异等于编码并读回后的差异。其余 15 个已采样的切镜邻帧在编码前逐像素一致，两个已登记连续区间均无重置。诊断视频共 900 帧，从开始 HTTP 分析到完成导出并写入证据共 72.39 秒，原片切段和后续对照测量未计入。这份诊断未接入自动检测。源片只验证这次真实切镜的色彩残留，无法代表独立画质或视频验收。 [素材来源及 DOUKA Paris 署名](https://commons.wikimedia.org/wiki/File:How_to_wear_a_scarf_-_Douka_Paris_--_Comment_porter_un_foulard_Douka_Paris.webm)

正序和反序检测的逐帧选定分值、报告事件和门槛判定一致。FFmpeg、PySceneDetect 和 TransNet V2 的现成默认方案均停止接入。复测后可确认真实换镜处的色差来自上一镜头历史。有新切点来源时，验证重点是避免遮挡和瞬态亮度造成误重置，并以完整成片核对。

## 复现

上游固定为 `85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed`。下载该修订的 `inference/transnetv2.py` 和三个 Git LFS 权重文件到本机，保留目录结构。源码文件 SHA-256 为 `f55b3a75727d1502438707ac15e8f6257a736817e713e2113e4b84176500ca65`，运行器核对权重与素材 SHA-256。本机使用既有 TensorFlow 2.20.0 CPU，源码和权重无需安装到系统。 [上游推理与权重目录](https://github.com/soCzech/TransNetV2/tree/85cef72af9a916bdfd7cc94a670c9cdfbf12d1ed/inference)

```powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$upstream = "$base/transnetv2-upstream-20261204"
$env:PYTHONPATH = ".;$research;$upstream;.tools/tf-convert-env/Lib/site-packages"
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_transnetv2_cuts.py" $base "$upstream/transnetv2-weights" "$upstream/cuts-repro.json" --reverse
```

实际重放仍由同一个旧版导出探针执行。原件与上次报告保持同一 SHA-256。诊断参数只存在于离线探针。

```powershell
$source = "$base/douka-edited-source-20261204/douka-paris-proxy.webm"
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_douka_native_cuts.py" outputs $source "$base/douka-native-cuts-replay-repro" --diagnostic-reset-at 264
```