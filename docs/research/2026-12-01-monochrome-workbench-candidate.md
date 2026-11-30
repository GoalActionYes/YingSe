# 纯黑白参考工作台候选

独立候选启用后，用户导入一张纯黑白参考和一张彩色目标，默认手动设置下，调色强度达到 100% 时生成纯黑白画面。80% 仍按原有连续强度保留一部分目标原色。手动调整在参考效果之后生效，可继续给画面调色。规则依据统一解码后的 RGB8 像素，参考每处都须满足三个通道相等。带染色的黑白图以及任一像素带颜色的参考沿用原路径。[离线发现与实际成片](2026-12-01-portrait-monochrome-endpoint.md)

## 启动与回退

当前候选基于 13 号研究工作台，入口为 `--monochrome-reference`。在 `codex/monochrome-reference-candidate` 的根目录运行以下命令，在浏览器打开终端打印的本机地址。数据默认保存到当前工作树的 `dev-data/spatial-monochrome-reference`，也可以用 `--data-dir` 指定新的候选项目目录。

~~~powershell
$source = 'E:/Projects/创新联合大作业'
$env:PYTHONPATH = '.;experimental/adaptive-reference-20261113'
& "$source/.tools/adaptive-env/Scripts/python.exe" experimental/adaptive-reference-20261113/spatial_workbench.py --monochrome-reference
~~~

运行需要现有研究版 Python、PyTorch CUDA 环境、Hist2Style 作者运行资产、13 号固定权重与 FFmpeg。将自己的路径填入上述命令之前，确认工作树的 `.tools/Hist2Style-source`、`outputs/adaptive-reference-20261113/tst100k` 和 `.deps/imageio_ffmpeg/binaries` 可解析到现有本机依赖，当前机器使用目录联接。程序校验作者资产和冻结权重。代码分支只含启动、渲染与验证代码，研究运行环境和素材独立存放。

关闭候选后，可继续使用稳定 1.3 或在原研究分支按旧方式启动 13 号。回到同一候选工作树的普通 13 号可用 `--multiref` 并使用另一个项目目录。候选的构建签名和分析缓存身份独立，打开另一模式保存的项目时按现有流程重新分析。空间调色无法完整写到普通 CUBE，工作台继续提供图片或视频导出。

## 渲染顺序和适用范围

保留原分析模型、参考统计、时间平滑和网格渲染。判定在原尺寸参考解码之后执行一次，随分析结果存储。缓存缺少有效判定时重新分析，映射与缓存判定互相冲突时会提示重新分析。若参考是纯黑白，将现有满强度底图按 128 行分带投影到相同 BT.709 码值亮度的灰轴，再进行原图强度混合及手动调整。预览返回的满强度底图与图片、视频导出遵循同一顺序。强度为 0 时仍可使用手动调整，同图保护也保留。

本候选处理的是识别明确、可测的黑白风格。彩色人像的自动偏色和明暗问题仍在研究。黑白素材均用于开发，候选的独立图片、人工自然评价、综合视频与产品 PR 按主目标继续验证。[彩色人像接续](2026-12-01-portrait-intent-scope.md)

## 现有验证

- 通过普通工作台接口导入一张带 ICC 的作者 JPEG 和一张纯黑白 PNG，给两张跨场景人像调色。0%、80%、100% 及组合手动调整导出与上轮冻结的预期逐像素一致，100% 默认设置为逐像素灰度。两档预览的快速底图均为黑白，后端两条预览路径像素一致。两张导出的同图保持原像素，调色工程重新打开时仍可读出原手动设置。仅有一处 1 码值颜色的近黑白参考和普通彩色参考均与旧出片一致。最终 12 张 PNG 和首次接入的成片哈希相同。[本机旧版人像](<E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113/portrait-monochrome-endpoint-verified-a/gros/full-13.png>) · [本机候选人像](../../outputs/adaptive-reference-20261113/monochrome-workbench-verified-final/gros/full.png)
- 在一个无音轨的 640×360、3 秒运动片段上走正常上传、分析和完整 MP4 导出。独立解码的 90 帧均为灰度。与同一输入下的 13 号普通 MP4 逐帧比较，最差一帧的亮度平均绝对误差为 1.57 RGB8，低于预设的 2。候选上传 0.47 秒，初始分析 1.01 秒，导出到完成 7.78 秒，取回 0.02 秒，总计 9.28 秒。同次对照的普通 13 号总计 6.84 秒。7.78 秒包括排队、解码、逐帧推理、渲染和编码，未分项计时。以上为单片段记录，适用范围是黑白结果编码及对应帧亮度。[本机候选视频](../../outputs/adaptive-reference-20261113/monochrome-workbench-verified-final/video.mp4)
- 候选模式在独立的无头 Edge 走完已有彩色素材的浏览器回归。验证强度和手动预览、撤销重做、曲线取色、恢复工程、图片导出和带音轨的视频导出。PNG 与原尺寸后端渲染逐像素一致，带音轨 MP4 解出 90 帧。另通过 28 项空间渲染、缓存及新增功能测试，8 项手动调整测试及 18 项浏览器端预览和历史逻辑测试。[数值和哈希](2026-12-01-monochrome-workbench-evidence.json)

从候选工作树运行接口验证，输出到新的本机目录。源图、完整成片、运行环境和视频留在本机。

~~~powershell
$source = 'E:/Projects/创新联合大作业'
$base = "$source/outputs/adaptive-reference-20261113"
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;$source/.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
& "$source/.tools/adaptive-env/Scripts/python.exe" experimental/adaptive-reference-20261113/verify_monochrome_workbench.py $base "$source/outputs/skin-protection-validation-20261019/video-agent/official-person-motion-3s.mp4" 'outputs/adaptive-reference-20261113/monochrome-workbench-new-a'
~~~
