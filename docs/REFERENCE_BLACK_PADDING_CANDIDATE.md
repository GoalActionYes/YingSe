# 13 号参考图去黑边候选

参考截图的上下黑边进入颜色分析后，会改变整张目标的调色，尤其容易影响亮浅色材质。在独立候选的参考图下选择「去掉参考黑边」，软件会为符合条件的纯黑上下边生成一份本机裁切参考，再重新调色。选择「恢复参考原图」可撤回这项操作。上传时仍使用整张参考，方便保留作者有意设计的黑边。 [原问题、实拍对照与规则](research/2026-12-04-reference-black-bars.md)

操作只接受等高、连续、完全纯黑的上下边，且其中的内容边缘须有足够的非黑像素。全黑、单侧、非等高、近黑和包含透明像素的参考按原样保留。目标的构图、尺寸和已上传素材均保持。去边参考进入现有预览、工程和导出流程，当前微调、撤销和重做历史继续可用。图片及视频保存实际空间效果，普通 CUBE 只能表达同一输入 RGB 得到同一输出 RGB 的全局变换。

## 实测

| 同一目标与参考画面 | 有黑边和原本无边在整图的平均 RGB8 差值 | 点击去边后和原本无边的差值 |
| --- | ---: | ---: |
| 樱花参考、编辑关闭 | 18.16 | 0 |
| 樱花参考、编辑开启 | 17.56 | 0 |
| 屏幕补光参考、编辑关闭 | 4.17 | 0 |
| 屏幕补光参考、编辑开启 | 4.24 | 0 |

去边与无边初始参考的四张 PNG 逐像素一致。恢复原参考后，四张 PNG 与有边状态逐像素一致。所有未按按钮改变的原始和有边用例，成片都与先前 13 号存档逐字节相同。樱花案例的亮近中性色开关响应恢复到原无边参考的 +9.0%，有边时是 −57.9%。脸部曾随有边输入偶然更接近该组预期，原样保留这一反例。上述恢复值不足以通过普通双图跨场景的完整风格标准。 [旧版逐区画质记录](research/2026-12-04-reference-black-bars.md)

两遍交换顺序的结果和全部 PNG、MP4 指纹一致。有边、无边和主动去边三条路径均导出 3.02 秒 MP4，完整解码得到各 90 帧及音轨。去边与无边的画面及音轨逐帧校验一致，两份 MP4 也逐字节一致。有边视频保留为反例。视频使用既有实拍运动片及试验音轨。本轮验证输入处理与实际导出，自动双图画质、独立自然评价和完整视频稳定性仍沿用既有验收。

在隔离 Edge 浏览器中实际检查了参考导入、去边与恢复、同帧预览、强度与基础调整、曲线取色、撤销重做、工程重新载入，以及 PNG 与带音轨 MP4 下载。首次浏览器验证错误地把本地即时预览和服务器最终预览的 PNG 编码字节直接比较。改为等待两边都显示服务器最终预览后比较，未改变软件和画质门槛。本轮复跑 25 项工作台检查，24 项通过。已知固定色表视频性能用例超过原 40 秒门槛，测试取消时 FFmpeg 仍持有日志，报告了文件占用错误。该路径有单独的性能修复，本分支继续保留这项失败。 [独立性能修复](https://github.com/GoalActionYes/YingSe/blob/7712fffba7b0739b8344a5e45fbb4bc2cdc6de4d/docs/research/2026-12-04-video-full-strength-lut.md) [哈希与浏览器回执摘要](research/2026-12-04-reference-black-padding-evidence.json)

## 本机启动与回退

双击候选工作树里的 [13 号启动入口](../00-从这里开始/13-打开自适应调色新版.cmd)。该入口已通过实际启动检查，使用候选工作树独立的 `dev-data/spatial-multiref`。复用主项目的研究 Python、Hist2Style 作者源码、13 号冻结权重和 FFmpeg。当前工作树已通过目录联接提供这些本地依赖。回退时从主项目目录打开原 13 号或稳定 1.3。候选工程与原项目分别存储。

复核使用已登记的两组人像及既有带音轨视频。以下命令从候选工作树运行，输出指定为尚未占用的新目录。浏览器输入由既有 1920×1080 目标、既有带音轨视频及樱花开态原样、加边参考各一张组成。素材、权重、工作环境和完整结果留本机。

```powershell
$source = 'E:/Projects/创新联合大作业'
$fixtures = "$source/outputs/adaptive-reference-20261113"
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$fixtures/scipy-capacity-20261122/wheel;$fixtures/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$fixtures/sparks-aces-ocio-2.5.2/wheel;$source/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe "$research/verify_reference_black_padding.py" $fixtures 'outputs/adaptive-reference-20261113/reference-padding-repro'
& ./.tools/adaptive-env/Scripts/python.exe -m unittest test_reference_black_padding test_spatial_store test_spatial_jobs test_spatial_restore test_spatial_launcher test_spatial_video_finish test_aligned_spatial
```
