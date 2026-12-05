# Photo Room 更接近参考统计，四个实拍方向仍有误调

本机复现 Photo Room 的原版曲线、分色相饱和度和分明暗色轮。同一批八个普通双图输入的亮度统计、平均颜色和平均饱和度距离都减小。按目标实拍对应作者效果检查，四个方向的联合通过数为 0／4。室内浅墙接近预期，两个 REPID 人像的有意编辑反而离预期更远。 [事前协议](../../experimental/adaptive-reference-20261113/photo-room-match-protocol.md) · [作者固定源码](https://github.com/Hiemenz/photo-room/blob/f78507c1011648337af6ec97c66e90bb4e9331f1/matchlook.py) · [本机实际成片](../../outputs/adaptive-reference-20261113/photo-room-match-20261206-a/compare.png)

## 普通双图成片

固定 Gold 200 室内外与 REPID 两张实拍的四个方向。目标只输入原片。参考各取未编辑和有意编辑版本。按作者 256 像素分析、曲线及色轮拟合后，调用同一模块的全尺寸渲染。先存原生 RGB8 再使用项目原有的 80% 强度合成。消融对照沿用同一拟合值，应用曲线和全局饱和度，省去分色相饱和度和色轮。目标答案和区域在所有输出落盘以后才读取。

| 案例与关键测区 | 映色 13 号 | 曲线和全局饱和度 | 完整 Photo Room |
| --- | ---: | ---: | ---: |
| Gold 200 室内浅墙，有意编辑 | 18.08 | 6.87 | 3.17 |
| Gold 200 室外右颊，有意编辑 | 25.10 | 10.96 | 13.72 |
| REPID 0804 脸部，有意编辑 | 8.90 | 12.97 | 13.54 |
| REPID 1831 脸部，有意编辑 | 8.54 | 12.24 | 11.69 |
| REPID 0804 脸部，无新增编辑 | 10.22 | 11.74 | 12.27 |

误差单位为 RGB8，测区上限 3。室内有意编辑的整图误差为 3.14，浅墙为 3.17，均略超线。完整流程比曲线和全局饱和度多通过一个区域检查，未丢失这条对照已有的区域通过，联合通过数仍相同。相比 13 号，完整流程新增四项区域通过，也丢失四项区域通过。四项丢失均为 Gold 200 未编辑参考时原先通过的脸颊。1.3 和 13 号之外的已知完整参考前后重放继续联合通过 4／4。

## 对研发方向的影响

八份参考在作者算法分析尺寸上的三项统计均更接近，不代表目标色彩变得更准确。例如 REPID 1831 的有意暖调参考，作者内部平均颜色差由 0.1060 降至 0.0092，实际成片相对已知作者目标的脸部误差却由 13 号的 8.54 增为 11.69。四个同图直入条件也有 0.02–1.10 RGB8 的平均改动。保留室内浅墙和室外右颊的部分改善，结束这套公开固定流程作为产品候选。继续判断普通参考线索时，需分别复核未编辑参考的误传，以及有意变化时的目标肤色、浅色区域和风格。全图统计适合辅助观察，两者能否同时保住取决于实际出片。

PREEN 有另一套按编辑器参数学习的方法，其论文基准的参考和目标经内容匹配。未找到可按其公开说明在本机复跑的模型发布。RefRetouch 的官方代码库当前仍为说明页。Deep Analog 的公开仓库明确未提供权重，且不授予使用权。三者未执行推理，本轮没有把论文分数记作本项目的效果。 [PREEN 论文](https://arxiv.org/html/2610.36896v1#S5) · [RefRetouch 官方仓库](https://github.com/tememuruts/RefRetouch) · [Deep Analog 发布限制](https://github.com/EtonMu/deep-analog#research-status-patent-and-license)

## 验证与复现

固定作者版本 `f78507c1011648337af6ec97c66e90bb4e9331f1`，六个 Python 模块及 MIT 许可共 82,768 字节。每件核对 Git blob 和 SHA-256。作者模块由独立子进程运行，使用现有 Python、NumPy、Pillow 和默认单线程颜色处理。两遍从建立输出目录到写出证据为 27.72、28.43 秒，65 张 PNG 逐件一致，结构化证据逐字段一致。另外核对两图输入、全部原生到 80% 成片、240 项分区误差及可测风格响应，4 项工作台评分测试通过。以上是已消费开发资料的静态图片诊断。 [固定 MIT 许可](https://github.com/Hiemenz/photo-room/blob/f78507c1011648337af6ec97c66e90bb4e9331f1/LICENSE) · [完整数值与文件身份](2026-12-06-photo-room-match-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$research='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$env:PHOTO_ROOM_THREADS='1'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_photo_room_match.py" $base "$base/photo-room-match-upstream-20261206" "$base/photo-room-match-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
