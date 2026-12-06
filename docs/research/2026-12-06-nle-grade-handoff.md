# 13 号调色交接成片与 CUBE 实测

13 号通过同画面校验时，固定映射可做成 CUBE，在外部查表后接近原成片。跨场景的空间调色保留在渲染成片中。同一份空间成片直接编码为 ProRes 422 HQ 后，比试验 MP4 更接近编码前图像，也保留了测试源片的 25 fps。两项都在本机离线验证，尚未接入 13 号导出菜单。 [事前协议](../../experimental/adaptive-reference-20261113/nle-grade-handoff-protocol.md) · [同画面校验](2026-11-15-certified-aligned.md)

## 固定调色 CUBE

使用课程浏览器样例的 1920 × 1080 图片和人物短片。视频以第 1 秒做同画面校验，将通过的映射施加于原生 25 fps 的 75 帧。满强度直接使用同画面固定映射的满强度层。半强度在 64³ 格点混合目标原色与调色，再依次烘焙已登记的基础、HSL 和曲线调整。FFmpeg 从文件重新读取数据，并分别按三线性与四面体插值处理。比较对象为原 13 号渲染的编码前 RGB8。

| 输入和设置 | 三线性最差帧平均误差／最大码值差 | 四面体最差帧平均误差／最大码值差 |
| --- | ---: | ---: |
| 图片，100% 默认 | 0.142／1 | 0.149／1 |
| 短片，100% 默认 | 0.357／1 | 0.367／1 |
| 图片，50% 加手调 | 0.477／4 | 0.482／3 |
| 短片，50% 加手调 | 0.463／3 | 0.467／3 |

四个条件的最差帧 P99 都为 1。不同内容的参考被旧校验拒绝，保留空间调色路径。0% 默认 CUBE 在线性数学上是恒等表。FFmpeg 三线性逐像素保持，四面体在两份目标上最大差 1，触发逐像素保持的负例。已有 OpenColorIO 2.5.2 对原图片和视频首帧均能逐像素重放满强度和恒等色表。两张首帧加入同样手调后，四种应用的平均误差为 0.011–0.042 RGB8，最大差 3。说明导入工具的插值和取整会影响零强度的边界。剪辑软件里需要原样复现时，零强度默认走旁路。 [哈希和读数](2026-12-06-nle-grade-handoff-summary.json)

该 CUBE 的输入和输出是已准备的 SDR sRGB RGB 数据。把它交给使用 Log、HDR 或其它工作空间的时间线时，应先确定转换位置。两套实际剪辑应用的导入、颜色管理和与原生匹配比较仍待验证。当前结论支持在独立候选中为已通过同画面校验的固定调色提供 CUBE 交接。

## 保留空间结果的剪辑中间文件

使用不同内容的彩色参考和同一人物短片，沿用 13 号固定权重做 80% 强度的逐帧空间调色及原平滑。用同一套编码前 RGB8 帧生成两份视频，显式从 sRGB 转到有限范围 BT.709。MOV 使用 ProRes 422 HQ、10 位 4:2:2 和 PCM，MP4 对照使用 H.264 CRF 18、8 位 4:2:0 和 AAC。起点是同一组渲染帧，两份文件都保留原片的 640 × 360、恒定 25 fps 和全部 75 帧。课程版常规 MP4 会重采样到 30 fps。该测试只证明当前恒定 25 fps 源片的剪辑文件效果。

| 回读结果 | H.264／AAC MP4 | ProRes 422 HQ／PCM MOV |
| --- | ---: | ---: |
| 最差帧整图平均误差，RGB8 | 1.647 | 0.935 |
| 最差帧暗部平均误差，RGB8 | 1.696 | 0.766 |
| 低变化像素的最大相邻帧新增误差，RGB8 | 0.632 | 0.446 |
| 相邻帧超出 1.5 | 0／74 | 0／74 |
| 文件体积 | 195,495 B | 13,382,954 B |
| 原始 44.1 kHz 声音解码的样本数 | 133,120 | 133,120 |
| 原始音频与重新解码相差的最大 16 位码值 | 3,563 | 1 |

两遍源视频解码约 0.18–0.22 秒，包含模型加载和空间渲染约 4.26–4.65 秒。带色彩转换的文件编码计时从启动 FFmpeg 至落盘，同一组三秒短片约 0.2–0.3 秒。复解码和像素评分另计。10 位容器保留了更多编码后的颜色细节，调色工作输入仍是 8 位。本地文件可作为交接演示。正式导出仍要覆盖真实剪辑时间线、带时码素材、可变帧率和已有取消等交互。跨场景自动画质的正式门槛保持待验收。 [本机剪辑中间文件](../../outputs/adaptive-reference-20261113/nle-grade-video-20261206-a/spatial-editing.mov) · [本机带微调 CUBE](../../outputs/adaptive-reference-20261113/nle-grade-cube-20261206-a/clip-manual.cube)

## 复验步骤

每种模式均用正、反顺序运行。6 份色表和 18 张代表图逐字节一致。视频相关的 6 个文件，包括编码前 RGB、两份视频和三张代表图，也逐字节一致。另从成片复算 75 帧的最大整图误差，并在原始 44.1 kHz 再次解码比较音频。原有参考调色测试 90 项通过。媒体和色表在本机保留。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_nle_grade_handoff.py" cube $b "$b/nle-cube-repro"
& $py -X utf8 "$r/probe_nle_grade_handoff.py" video $b "$b/nle-video-repro"
~~~

将最后一个参数改为新的输出目录并追加 `--reverse` 复跑。记录里的应用预览和手工应用比较留待具有两款剪辑软件的机器。正式产品接入前先固定支持的工作色域和交接设置。
