# 13 号透明参考边缘修复候选

参考图片里的透明留白会影响旧版调色。PNG 把透明度和 RGB 分别保存。即使两张图在按透明度显示时完全相同，旧版仍会把隐藏的 RGB 算入参考颜色。一张透明背景的剪贴图或截图可能因此把其他颜色带到肤色和浅色区域。

候选按照 PNG 自带的透明度找到画面边界。外围完全透明、内部恰为一块完全不透明的矩形时，参考分析使用该矩形。照片的黑色背景、全部不透明的边框、含透明孔洞的画面、半透明和全透明参考继续按原解码口径使用。图片目标和视频帧使用全画布。同图恒等识别同时检查原画布和有效参考区。图片预览、PNG 和视频的渲染路径共用这一分析结果，旧网格通过现有版本指纹失效。原始素材预览仍显示原尺寸。

## 验证

两组已使用的真人人像开发素材分别用樱花和暗室人像作参考。每组制作一张无留白参考，以及两张显示完全相同的透明留白 PNG。两张带留白的版本，隐藏 RGB 分别为黑色和品红。固定目标、80% 强度和默认手动参数。

| 实际成片检查 | 原 13 号平均 RGB8 差 | 修复候选平均 RGB8 差 |
| --- | ---: | ---: |
| 樱花参考调户外人像，两种隐藏颜色的 PNG 之间 | 20.77 | 0 |
| 暗室参考调室内人像，两种隐藏颜色的 PNG 之间 | 23.05 | 0 |
| 带透明黑留白调视频，与无留白参考相比 | 9.73 | 0 |
| 带透明品红留白调视频，与无留白参考相比 | 10.15 | 0 |

修复后的 6 张 PNG 和对应预览在同组内逐像素一致。三次候选 MP4 各 90 帧，完整解码画面及音频逐值相同。视频基于既有 3 秒公共运动样例，附加一条合成音轨以验证声音。两组无留白 PNG 和无留白 MP4 跨版本逐文件相同。27 项回归通过，包含恒等、不同 PNG 模式、缓存恢复、保留目标尺寸及真实视频固定映射。首轮实测发现原样片没有音轨，独立工作树也缺本机 FFmpeg 路径，补齐后从正常入口复跑。此阶段是输入修复。无留白照片本身的跨场景色偏及完整自然度验收仍待解决。 [数值和指纹](research/2026-12-04-reference-alpha-border-evidence.json) · [验证脚本](../experimental/adaptive-reference-20261113/verify_reference_alpha.py)

## 运行与回退

在本机候选工作树双击「00-从这里开始」里的「13-打开自适应调色新版.cmd」。该工作树自己的 `dev-data/spatial-multiref` 保存素材、工程及缓存。复用主项目本机的研究 Python、Hist2Style 源码及 13 号原权重，并使用主项目的 FFmpeg。权重、环境和成片留在本机。标准空间调色导出 PNG 或 MP4，普通 CUBE 的全局查表无法表达空间颜色变化。回退时运行原项目的同名 13 号入口，课程演示也可使用稳定 1.3。 [基础使用说明](research/2026-11-13-multiref-workbench.md) · [稳定版](https://github.com/GoalActionYes/YingSe/tree/feature/adjustment-history-20261107)

以下命令从当前候选工作树执行。先把主项目的 `.tools`、`.deps/imageio_ffmpeg` 和 `outputs/adaptive-reference-20261113/tst100k` 内的 `multiref-control-v1`、`training-v1` 准备在相同相对位置，可按本机做法建立目录联接。完整回归中的真实视频固定映射另使用原路径的公共视频。

~~~powershell
$src='E:/Projects/创新联合大作业'
$fixtures="$src/outputs/adaptive-reference-20261113"
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;$src/.tools/tf-convert-env/Lib/site-packages;$fixtures/scipy-capacity-20261122/wheel;$fixtures/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$fixtures/sparks-aces-ocio-2.5.2/wheel;$src/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$video="$fixtures/reference-alpha-video-with-tone.mp4"
& .tools/vision-advisor-env/Scripts/python.exe -m unittest test_reference_alpha test_spatial_store test_spatial_jobs test_spatial_restore test_spatial_launcher test_spatial_video_finish test_aligned_spatial
& .tools/vision-advisor-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_alpha.py $fixtures $video "$fixtures/reference-alpha-new-check"
~~~

带音轨样片使用既有 `official-person-motion-3s.mp4` 原画面，并添加 400 Hz、48 kHz、3 秒的测试音。其身份见数值记录。在原分支用 Python 的 `runpy.run_path` 运行同一验证脚本并加 `--baseline`，即可复现旧版结果。用独立输出目录保留各版本。
