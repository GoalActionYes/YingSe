# 64 对颜色测量只够重放部分作者调色

用参考编辑前后的 64 个对应像素拟合相同的颜色变换，按颜色取样通过了两个 REPID 暖调，两个 Gold 200 方向均未通过。按画面位置取样四个编辑方向全部未通过。完整参考拟合四组均通过。两种少量取样都保住未编辑状态，但不足以通用地代替完整的参考前后图。 [事前协议](../../experimental/adaptive-reference-20261113/authored-sparse-correspondence-protocol.md) · [实际成片](../../outputs/adaptive-reference-20261113/authored-sparse-20261204-a/compare.png)

| 参考条件 | 未编辑参考通过 | 有意编辑通过 |
| --- | ---: | ---: |
| 普通双图映色 13 号 | 0／4 | 0／4 |
| 完整参考训练格 | 4／4 | 4／4 |
| 64 个按位置等间距取样 | 4／4 | 0／4 |
| 64 个按颜色距离取样 | 4／4 | 2／4 |

按颜色抽样只读取编辑前 RGB 选位置。选定后才读取对应的编辑后数值，使用与完整参考相同的颜色映射和 80% 合成。参考留出格不参与拟合。实际成片另用异场景目标上的全图、脸部及浅色区评分。符合原规则的区域误差不超过 3 RGB8，风格投影达到目标变化的 75%–125%。

- 在 REPID 0804，按颜色取样与按位置取样的脸部误差分别为 0.59 和 27.97 RGB8。按位置取样的白背心呈粉紫色。参考留出误差已有 15.71，因此会被参考端核验拦下。离线仍保存该出片供观察。
- Gold 200 室内按位置取样在参考上只差 2.42 RGB8，目标整图也只差 1.43，浅墙却偏了 6.44，另一个浅色区偏了 9.13。完整参考下浅墙只差 1.61。这个例子说明，参考侧与整图分数过线时，仍可能伤及目标的关键浅色区。
- Gold 200 室外按颜色取样使浅色材质误差达到 25.51 RGB8，完整参考为 1.96。选覆盖范围更广的点可以帮助 REPID，也可能在其他调色里让少数颜色影响过大。

结束将这套固定 64 点变换作为通用监督的路线。保留两组能重放的简单暖调作为开发对照，继续要求每个新方案检查跨场景脸部和浅色区域。用户或调色同学指出「想传哪种变化、哪里要保留」可以帮助定义意图。要据此训练复杂调色，还需用完整真实前后样片验证成片。这里实际读取了参考前后值，结论只涉及已有开发方向及离线渲染能力。还没有取得普通双图可用的新线索、独立画质结果或真人评价。

## 复现

两遍以相反顺序处理四个案例。33 张 PNG 和一份报告逐字节一致，核对成片哈希和通过标记。完整拟合臂与上次存档的参考重放逐像素一致。未编辑参考的三种重放都保持目标原图。目标真值和区域仅用于离线评分。照片和完整成片留在本机，本轮无产品源码或依赖变更。 [数值和哈希](2026-12-04-authored-sparse-correspondence-evidence.json)

相关 17 项回归中，16 项通过。`test_real_video_export_keeps_selected_nonzero_frame_mapping` 两次在 40 秒时取消，并遇到 `ffmpeg.log` 尚未释放。用相同 3 秒素材、固定映射和手动亮度通过原导出入口观察终态，在 40 秒时处理约 87%，最终耗时 46.03 秒并写出 640×360、30 fps 的全部 90 帧。素材读取约 0.14 秒，准备参考和分析约 0.81 秒，另计。46.03 秒覆盖导出任务中的解码、逐帧变换、编码及输出探测，未拆分各项。该结果确认单条路径能完成且超过既有测试时限。测试标准仍为 40 秒，本轮未执行完整的视频验收。

```powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH=".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe "$root/probe_authored_sparse_correspondence.py" "$base" "$base/authored-sparse-repeat" --reverse
```
