# RAW 相机预览的位置正确，仍不能代替编辑前显影图

从已知编辑前显影图缩出长边 256 的参考，四个异场景方向中三个通过，有一个室外人像右颊略超线。直接采用 RAW 内相机 JPEG 的两个方向均失败，且在未施加新编辑时就把目标明显染偏。本轮结束直接把相机预览当作编辑前原图的方案，保留可信同显影前图的部分收益及不足。 [事前协议](../../experimental/adaptive-reference-20261113/camera-preview-paired-edit-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/camera-preview-paired-edit-20261206-a/compare.png)

## 怎么比较

保留上一轮 Gold 200 室内和室外人像、REPID 0804 与 1831、既有 13 号和完整参考前图的成片。用同样的 256 像素参考后图，对比从真正的参考前图缩成的小图、RAW 内相机预览缩成的小图。四个方向都能读到真正前图，两份经哈希核实的 RAW 只覆盖 Gold 200。拟合保持 16 × 16 棋盘留格、现有三次映射与 80% 强度。全部候选保存以后再读取目标作者效果和测区。 [完整前图对照](2026-12-06-authored-reference-original-axes.md)

| 参考来源 | 未编辑参考 | 有意编辑 | 编辑差分 | 联合 |
| --- | ---: | ---: | ---: | ---: |
| 普通双图映色 13 号 | 0／4 | 0／4 | 0／4 | 0／4 |
| 完整编辑前参考 | 4／4 | 4／4 | 4／4 | 4／4 |
| 真正前图缩到长边 256 | 4／4 | 3／4 | 3／4 | 3／4 |
| RAW 内相机预览缩到长边 256 | 0／2 | 0／2 | 0／2 | 0／2 |

全尺寸前图为已核对的离线对照。三个通过的小图方向相对全尺寸的任一测区误差最多增加 0.48。未通过方向的室外右颊误差为 3.40 RGB8，完整前图为 2.09，普通两图 13 号为 25.10。室内浅墙由 13 号的 18.08 降到真实前图小图的 2.09，相机预览却差 23.88。说明看似清楚的同画面小预览仍可能含不同的基准调色。

## 为什么结束相机预览路线

两张相机预览方向正确，所有参考配准均过线。相机条件的参考留格误差在 0.65–2.37 RGB8，也低于 3。参考未施加本次作者编辑时，两个目标的整图仍分别偏离原图 15.40、16.17 RGB8。室内图的暗处被染红，室外图的脸和衣服更艳。有意编辑时，室外右颊的变化在作者预期方向上的投影约为 −9.0%。这类错调通过了本轮的位置和参考拟合检查，说明精确定位同一曝光，并不能确定相机 JPEG 包含哪一种编辑前显影。两张内嵌 JPEG 都没有 ICC 或可读取的 EXIF 色彩空间标签，按 sRGB 解码是本轮假设。结果适用于这两份预览、现有解释及显影流程。

保留三个真正前图小图的开发例。它们表明获得有来源的前图时，小图也可能承载部分有效信息。固定 256 像素条件未达四组门槛，普通 JPEG 已有核查也没有证明能找回这一前态。继续时应先核实是否有来自同一显影流程的实际前图或等价线索，并用独立内容检查未编辑负例及肤色、浅墙、风格响应。两类预览都未达到软件接入条件。 [既有普通 JPEG 小图核查](2026-12-04-reference-exif-thumbnail.md)

## 复现

本机已有 RawPy 0.28.0、LibRaw 0.22.2，未改变产品依赖。两遍从建立结果目录到写出证据分别为 28.96、29.32 秒。12 张新成片和总对照图逐字节一致，解析后的预测和评分全部一致。另从实际成片重算了 216 项测区误差、可测投影和通过判定，重读两份 RAW 的内嵌预览身份及 EXIF 方向。工作台评分、PNG 输入核验 4 项单元测试通过。无独立自然评价、视频验收或软件更新。 [完整数值和文件哈希](2026-12-06-camera-preview-paired-edit-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$research='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$base/synclight-real-pixel-input/decoder"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_camera_preview_paired_edit.py" $base "$base/camera-preview-paired-edit-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
