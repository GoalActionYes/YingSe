# 13 号播放预览与正式成片的颜色对照

课程候选 `02ca300` 在准备好视频后，可以边播放边拖参考强度。短片验证过播放中调强度、混合和音轨。本轮用已参与开发的 DOUKA Paris 30 秒实拍剪辑，验证画面运动、失焦和切镜时，80% 的播放预览能否接近同一强度的正式成片。全程无手动微调，应用第 264 帧切点。 [事前协议](../superpowers/plans/2026-12-04-old13-preview-parity.md) · [素材来源和切点记录](https://github.com/GoalActionYes/YingSe/blob/codex/adaptive-reference-research-20261113/docs/research/2026-12-04-douka-native-cuts.md)

| 比较对象 | 全片平均差 | 单帧平均差的第 95 百分位 | 最差单帧平均差 | 超过 3 的帧数 |
| --- | ---: | ---: | ---: | ---: |
| 播放预览与同尺寸成片 | 1.31 | 1.53 | 2.05 | 0 / 900 |
| 播放预览与全尺寸成片缩放后 | 1.74 | 1.95 | 2.47 | 0 / 900 |
| 同尺寸成片与全尺寸成片缩放后 | 1.76 | 1.98 | 2.50 | 0 / 900 |

每帧在 480 × 270 计算全部像素及 RGB 通道的 8 位码值平均绝对差。两轮都走普通 HTTP 入口，交换预览与导出的执行顺序。两种输出在两轮中分别逐字节一致，解码帧戳和像素指纹也一致，并且都实际应用第 264 帧标记。原素材缩小后与无损控制片解码的 900 帧完全一致。本轮使用 FFmpeg 解码预览后按画布的混合规则重建颜色，浏览器实际交互和原声使用此前带音的短片核验。长片含运动和切镜，无音轨。全片均值也无法排除局部像素差异。 [数值、帧位置及指纹](2026-12-04-old13-preview-parity-evidence.json)

两轮原素材的分析请求约 1.04 秒，预览准备为 18.51–19.66 秒，同尺寸正式导出为 20.52–21.46 秒。准备和导出分别从提交 HTTP 请求到任务完成，包含解码、逐帧推理和渲染、编码及任务轮询。时间不含素材上传和结果下载。准备完在播放中调强度，使用已有视频帧即时混合。全尺寸成片、手动微调的效果和最终压缩以正式导出为准。此结果属于单片开发回归，独立画质和自然评价仍按主项目的验收要求执行。

在候选工作树中使用项目既有运行环境。命令会创建两个独立结果目录。每个目录保存同帧比较图片，按从左到右排列播放预览、同尺寸导出、全尺寸导出缩放后画面。完整素材和成片保存在本机。

```powershell
$main = 'E:/Projects/创新联合大作业'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;$main/.tools/tf-convert-env/Lib/site-packages"
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:PYTHONUTF8 = '1'
$probe = "$research/probe_live_preview_parity.py"
$dest = 'outputs/adaptive-reference-20261113/old13-preview-parity-replay'
& "$main/.tools/adaptive-env/Scripts/python.exe" $probe "$main/outputs" "$dest/a"
& "$main/.tools/adaptive-env/Scripts/python.exe" $probe "$main/outputs" "$dest/b" --export-first
```
