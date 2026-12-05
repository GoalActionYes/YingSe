# 只知道参考原片的亮度或色度，仍无法重放真实跨场景调色

给定参考编辑前后的完整 RGB 图，四个已用实拍方向全部通过。把参考前图改为「保留原片亮度，色度沿用编辑后图」或「保留原片色度，亮度沿用编辑后图」，两种条件均通过 0／4。只知道原片的一类信息时，仍能把编辑后参考拟合得很像。换到另一张目标照片，原先要保留的肤色和浅墙仍会偏离预期。 [事前协议](../../experimental/adaptive-reference-20261113/authored-reference-original-axes-protocol.md) · [本机全量出片对照](../../outputs/adaptive-reference-20261113/authored-reference-original-axes-20261206-a/compare.png)

## 比较和结果

用 Gold 200 室内外互换参考，以及 REPID 0804、1831 互换参考。每个方向比较未编辑参考、有意编辑参考和这两次输出的差分。使用旧三次颜色拟合、棋盘留格、80% 合成和原区域门槛。全部预测和哈希写盘后才读目标作者成片与测区。完整原片的有意编辑臂逐像素复现既有配对重放。 [已有配对重放](2026-12-04-authored-sparse-correspondence.md)

| 参考条件 | 未编辑 | 有意编辑 | 编辑差分 | 联合 |
| --- | ---: | ---: | ---: | ---: |
| 普通双图映色 13 号 | 0／4 | 0／4 | 0／4 | 0／4 |
| 完整编辑前参考 | 4／4 | 4／4 | 4／4 | 4／4 |
| 只给编辑前亮度 | 4／4 | 0／4 | 0／4 | 0／4 |
| 只给编辑前色度 | 4／4 | 0／4 | 0／4 | 0／4 |

下表为有意编辑参考成片相对作者 80% 目标的平均绝对 RGB8 误差。区域达标上限为 3。

| 目标测区 | 普通 13 号 | 完整原片 | 只给原片亮度 | 只给原片色度 |
| --- | ---: | ---: | ---: | ---: |
| Gold 200 室内浅墙 | 18.08 | 1.61 | 6.08 | 23.63 |
| Gold 200 室外右颊 | 25.10 | 2.09 | 6.67 | 31.81 |
| REPID 0804 脸部 | 8.90 | 0.66 | 10.89 | 16.49 |
| REPID 1831 脸部 | 8.54 | 0.47 | 12.23 | 17.84 |

所有部分原片对编辑后参考的留格平均误差都低于 1.28 RGB8，低于原定上限 3。尽管如此，室内左颊只给原片亮度时的风格响应为 −9.8%，与作者预期相反。室外右颊只给原片色度时只达到预期变化的 4.9%。在两个 REPID 方向，脸部误差均比普通 13 号更大。

合并亮度和色度遇到超色域时，沿原色度方向缩短。只给原片亮度的四个有意编辑参考涉及 0.04%–8.28% 像素，只给原片色度涉及 1.17%–14.67%。亮度取整误差不超过半个码值。部分原片条件包括这一步的影响，不能将误差量全归到缺轴本身。室外目标的原片亮度臂即使只有约 0.04% 参考像素被缩短色度，右颊仍超线。未编辑参考的三个配对条件均保持目标原图。

## 路线决定

结束把单独恢复参考原片亮度或色度作为通用跨场景输入的路线。完整原片能保住已有四个真实编辑的重放，表明这几个例子的收益可以由同一个渲染器做出。下次筛选普通参考线索时，必须检查它是否同时约束明暗变化和有色区域的变化。参考侧拟合误差只能作前置检查，目标脸颊、浅墙和整图没有同时通过时，不进入候选接入或放大训练。这里使用了参考原片的真实信息，属于离线开发诊断。跨场景自动推理还需要获得可用的两类信息、有可重复的产品画质收益，再进入独立图片、真人和视频验收。

## 复现

两遍处理顺序相反，24 张候选 PNG 和总对照图逐字节一致，两份预测记录和数值报告逐字段一致。独立从实际 PNG 重算了 240 个区域和状态组合的误差、风格投影及通过标记，并复算色域限制和量化。两遍从建立输出目录到写入证据约 100.51 和 92.60 秒。相关评分与 PNG 输入核验 4 项单元测试通过。 [完整数值和文件哈希](2026-12-06-authored-reference-original-axes-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$research='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_authored_reference_original_axes.py" $base "$base/authored-reference-original-axes-repeat" --reverse
& .tools/adaptive-env/Scripts/python.exe -X utf8 -m unittest -q test_warmth_development_workbench
~~~
