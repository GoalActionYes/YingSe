# 映色 13 号课程候选

一个工作台同时提供参考去黑边、手动切镜、视频手动微调与成片播放。去边只对用户确认的纯黑上下边生效。已知漏切时，可以标记新镜头首帧，让该帧清除旧的平滑历史。固定色表的完全强度渲染跳过无贡献的插值。 [去边候选](REFERENCE_BLACK_PADDING_CANDIDATE.md) · [切镜与回看用法](OLD13_VIDEO_REVIEW.md) · [固定色表优化](research/2026-12-04-video-full-strength-lut.md)

同一次浏览器测试中，去边和恢复期间持续保留第 30 帧切点及编辑设置。刷新后切点仍在，换目标会清空。恢复原图可以逐像素回到带边预览，裁切则恢复原本无边的预览。验证了手动微调、撤销重做、曲线取色、旧工程恢复、PNG 导出及带音轨 MP4 的播放拖动。80% 强度无手动微调的短视频与早期去边候选的无边版本逐字节一致。38 项相关测试通过，包含原有 40 秒固定映射视频门槛。 [回执和成片指纹](research/2026-12-04-old13-course-combined-evidence.json)

选择视频并调整时，现有播放器回看已导出的 MP4。正式导出取当前强度、手动微调和切镜设置。目前直播式边播边调需要单独的播放预览路径。空间调色和视频历史随实际图片及 MP4 出片，普通 CUBE 无法保留这部分信息。跨场景自动肤色与浅墙、独立自然评价和完整视频验收继续沿用主目标。

在独立工作树启动时使用单独数据目录。回退可打开上一版同类候选或原 13 号，无须迁移旧工程。

```powershell
$main = 'E:/Projects/创新联合大作业'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;$main/.tools/tf-convert-env/Lib/site-packages"
& "$main/.tools/adaptive-env/Scripts/python.exe" "$research/spatial_workbench.py" --multiref --data-dir dev-data/old13-course-combined
```

浏览器验证在旧命令的 `--require-video-cuts` 基础上加 `--reference-padding`，使用同一参考的带边版本与无边版本。本机开发素材、完整视频、权重和环境保留本机。
