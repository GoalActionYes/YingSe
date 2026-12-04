# 旧 13 号视频实调与成片播放

旧 13 号已能将手动色彩和明暗设置应用到视频，并在导出时自动平滑颜色。此前工作台主要展示单帧预览和下载链接。本候选在播放器区域增加「播放调色成片」，直接读取导出的同一份 MP4，支持暂停和拖动进度。修改参考、强度或微调后，会收起上一次结果，重新导出即可查看当前设置。单帧预览继续用于快速调整，整段视频以刚导出的成片为准。下载和诊断入口继续可用。 [原 13 号的视频实现](research/2026-11-13-multiref-workbench.md)

## 复测结果

| 检查 | 本机实际结果 |
| --- | --- |
| 浏览器视频实调 | 同一 3 秒人物短片，固定 80% 克隆强度，与无手动微调对照。色温 +12、亮度 +18 后，90 帧全部发生可测改变。相对自动调色成片，整段平均绝对差为 16.06 RGB8，平均亮度增加 16.49 个码值。 |
| 完整播放与导出 | 640 × 360、30 fps、90 帧、有音轨，容器长约 3.02 秒。浏览器拖到 1.25 秒后实际播到约 1.47 秒。改参数后旧播放器收起。 |
| 半强度和真成片复算 | 另一组用 50% 强度、亮度 +12、对比度 +10 导出。三帧 H.264 解码结果与逐帧平滑、强度混合、手动调整的编码前参照平均差为 1.66–1.86 RGB8，包含有损编码误差。 |
| 平滑和硬切 | 低反差素材中，2 处视频硬切及 8 处照片顺序拼接边界都重置。边界帧的编码前输出和仅处理当前画面的结果相同。两段各 90 帧连续运动均只在首帧初始化。 |
| 原有编辑功能 | 浏览器同帧预览、强度、曲线取色、撤销重做、项目恢复、PNG 下载和 MP4 下载通过。另对 HTTP 的导出取消和导出期间拒绝关闭进行了回归。 |

工作台继续使用同一份 13 号权重和原平滑参数，测得的结果对应上述固定素材。已有实拍诊断仍记录相似画面切镜漏检和遮挡导致局部串色。普通素材的跨场景画质与最终独立自然评价仍待验证。 [数字复核摘要](research/2026-12-04-old13-video-review-evidence.json) · [已有遮挡和切镜反例](research/2026-11-20-spatial-video-history.md)

第一次浏览器复核把更改设置时主动中断旧视频读取也计作网络故障。复跑只排除那一个已知旧播放器请求的预期中断，当前视频的播放、拖动和下载均按原条件检查。

## 启动、复现与回退

从候选工作树打开 [13 号启动入口](../00-从这里开始/13-打开自适应调色新版.cmd)。本机候选的项目和缓存写到该工作树的 `dev-data/spatial-multiref`，继续使用主项目固定的 Python、Hist2Style 源码、模型和 FFmpeg。回退时从主项目打开原 13 号或稳定 1.3。普通 CUBE 的全局映射无法保存该空间调色及视频历史，完整效果可查看和导出 MP4。

在本机候选工作树运行以下命令。把原工作区的局部源文件按原目录置备，包括 `tst100k/reserved-v2`、`tst100k/cohort-multiref-v1`、实拍运动片和 `outputs/视频兼容副本`。旧目录已被开发使用，验证不计入独立验收。每个 `--run` 选择新的本机目录名。

```powershell
$root = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages"
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py -m unittest test_spatial_video_playback test_temporal_grid test_spatial_video_finish
& $py "$root/verify_spatial_workbench.py" --run old13-http-repro --multiref
& $py "$root/check_scene_cuts.py" --run old13-cuts-repro --relative-cuts --low-contrast
# $fixtures 指向已有带音轨 640×360 短片和相应的图片。$edge、$playwright 指向本机已安装程序。
& $py "$root/verify_browser_workbench.py" --run old13-browser-repro --fixtures $fixtures --browser-executable $edge --playwright-module $playwright --require-video-playback
```

## 手动标记漏掉的切镜

在 13 号候选的视频预览下展开「切镜标记」。输入新镜头开始的秒数，或者使用当前选定的预览时刻，再点「添加」。列表同时显示时间和导出的 30 fps 帧号。添加或移除后重新导出 MP4。标记保存在当前项目中，更换目标视频会清空。适用于已知切点，普通视频仍沿用旧版自动平滑策略。 [切镜失效原因和重置测量](https://github.com/GoalActionYes/YingSe/blob/2dab8b212629f4019ae53ecc5999af07abd50e80/docs/research/2026-12-04-transnetv2-cut-replay.md)

重置只处理上一帧沿用的调色，色彩克隆强度、手动微调、导出编码和音轨仍按原设置走。无空间平滑的固定映射和克隆强度为 0 的路径会在记录里显示无切点应用。MP4 导出报告记录本次实际应用的帧号。同图保持、图片微调和 PNG 导出使用自有的既有路径。

这份候选使用独立数据目录。需要并行保留之前的演示时，从候选工作树启动以下命令，并打开命令输出的本地地址。回退可以继续使用之前的演示实例，或从主项目启动原 13 号。普通 CUBE 无法记录切镜状态。

```powershell
$main = 'E:/Projects/创新联合大作业'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;$main/.tools/tf-convert-env/Lib/site-packages"
& "$main/.tools/adaptive-env/Scripts/python.exe" "$research/spatial_workbench.py" --multiref --data-dir dev-data/spatial-multiref-manual-cuts
```

运行原有浏览器验证命令时，将 `--require-video-playback` 换成 `--require-video-cuts`，同一组测试会追加切点的保存恢复、删除、换素材隔离和应用检查。

### 成片对照

在 30 秒实拍剪辑上，使用同一权重、参考和 80% 强度，普通浏览工作台的 HTTP 接口各导出一次。900 帧无标记成片与原旧版文件逐字节一致。标记 8.800 秒（第 264 帧）后，900 帧成片与已知切点诊断产生的文件逐字节一致，重置由工作台的实际帧计数触发。当前实测中，普通导出 66.39 秒，带标记导出 64.84 秒，均从提交导出到任务完成，包括解码、逐帧推理、渲染与编码，分析在计时之前。这是一组功能测量，无法据此归因速度变化或外推长视频性能。 [本轮哈希和浏览器证据](research/2026-12-04-old13-video-cuts-evidence.json)

浏览器用另一段 3 秒带音轨视频通过了标记、去重、移除、刷新恢复、实际应用、导出播放、拖动和换素材清空。照片预览、微调撤销重做和 PNG 导出也通过。实拍剪辑和短片均已用于开发，未计入最终独立评估。

候选的空间导出、平滑、项目恢复和播放 13 项测试通过，原参考调色测试集 90 项通过。第一次运行参考调色测试时，独立工作树缺少已有冻结素材。将缺少的目录指向主项目的原始证据后，整套重跑通过。
