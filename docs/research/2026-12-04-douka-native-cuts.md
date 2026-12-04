# 旧 13 号在同布景换镜时保留了上一镜头的调色

真实剪辑中登记了四处硬切。旧 13 号在第 46、622、730 帧及时结束上一镜头的平滑历史。同一人物和布景切换到另一条丝巾时，第 264 帧漏检，之后五个测量帧都未达到旧版的历史残留门槛。两次完整导出的 MP4、解码后的逐帧哈希、选中帧和所有测量值一致。 [事前协议](../../experimental/adaptive-reference-20261113/douka-native-cuts-protocol.md) · [可核验数据](2026-12-04-douka-native-cuts-evidence.json)

## 实际成片

固定 DOUKA Paris 丝巾教学的第 20–50 秒，640 × 360、30 fps、80% 参考强度、无手动微调。以同一帧直接套用参考的结果衡量上一镜头残留。该参照仍使用旧版自己的调色结果，因此这项测量只能判断平滑历史的影响。 [原片与 CC BY-SA 3.0 署名](https://commons.wikimedia.org/wiki/File:How_to_wear_a_scarf_-_Douka_Paris_--_Comment_porter_un_foulard_Douka_Paris.webm)

| 切点 | 旧版重置 | 编码前平均差／P95 | 解码 MP4 对同帧参照平均差／P95 |
| --- | --- | ---: | ---: |
| 46 | 有 | 0.00／0 | 1.45／3 |
| 264 | 无 | 4.91／13 | 4.42／12 |
| 622 | 有 | 0.00／0 | 1.69／4 |
| 730 | 有 | 0.00／0 | 1.52／4 |

所有差值按 8 位 RGB 色阶计。第 264–268 帧编码前均超过平均差 ≤ 1、P95 ≤ 3 的既有门槛，第 268 帧仍为 2.24／6。第 264 帧本身的 MP4 与编码前结果平均差为 1.34，可与历史残留分别核对。三处成功重置在编码前与同帧参照一致，实际 MP4 剩余差值来自输出链。人工查看的三联图供开发理解，未作自然度投票。两段持续运动和短时失焦均无旧版重置。

两次经旧版 HTTP 接口分析并完整导出 900 帧，包含验证程序写入证据的用时分别为 75.05、73.58 秒。源片切段在计时前完成。本片无音轨，本轮不用于判断有音频长视频、分阶段耗时或完整视频验收。旧 13 号的视频实调、带音轨 MP4 导出和软件内播放已有单独验证。 [旧 13 号实调和播放](https://github.com/GoalActionYes/YingSe/blob/44fca3586e275de74d1f804ab282dd26adc488e0/docs/OLD13_VIDEO_REVIEW.md)

## 开源检测对照

| 默认检测 | 四个已登记切点 | 两段已知持续区间 |
| --- | --- | --- |
| 旧 13 号 | 46、622、730 | 均无重置 |
| FFmpeg 7.1 scdet | 46、264、622、730 | 均无事件 |
| PySceneDetect 0.7.3 AdaptiveDetector | 264、622、730 | 均无事件 |

FFmpeg 在这份片子补足了旧版漏切。在已有遮挡和短时变亮测试，它与旧版均在两处进入、解除位置误重置，仍不足以直接采用其默认规则。PySceneDetect 在第 33 帧已报事件，第 46 帧离该事件只有 13 帧，在默认最短切分间隔 15 帧内。虽第 46 帧本身的内容差值和相对分值都超过阈值，最终并未输出该切点。其余未登记事件完整保留，素材尚未逐帧完成标注，无法计算全片误检率。 [FFmpeg 与旧负例](2026-12-04-ffmpeg-default-cut.md) · [PySceneDetect 官方参数](https://www.scenedetect.com/docs/latest/api/detectors.html#adaptivedetector)

本轮保留真实漏切及两套默认检测的结果，演示版本和出片规则均未替换。评估其他切镜方法时，需要先覆盖真实同布景换镜同时保护短时遮挡、闪光、失焦和运动，再接入实际导出。用于结论的独立视频需要不同原始来源，这份素材已作为开发样例使用。

## 复现

在已有 13 号研究环境下运行。使用原片的 SHA-256、固定参考、原权重及 FFmpeg 构建，输出目录需用新路径。原片、模型和视频全部留在本机。

```powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages"
$source = "$base/douka-edited-source-20261204/douka-paris-proxy.webm"
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_douka_native_cuts.py" outputs $source "$base/douka-native-cuts-repro"
```

检测用该次生成的 `douka-window-input.mp4`。同一个 FFmpeg 使用以下输出中的 `lavfi.scd.time` 取对应帧。PySceneDetect 使用官方 0.7.3、OpenCV 4.11.0，从场景的第一个帧索引中排除 0。 [固定发布包](https://pypi.org/project/scenedetect/0.7.3/)

```powershell
ffmpeg -nostdin -v error -i douka-window-input.mp4 -an -vf "format=yuv444p,scdet,metadata=mode=print:file=-" -f null -
python -c "from scenedetect import detect, AdaptiveDetector; print([start.frame_num for start, end in detect('douka-window-input.mp4', AdaptiveDetector()) if start.frame_num])"
```
