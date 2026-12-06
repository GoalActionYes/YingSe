# 映色 CUBE 在 Shotcut 的视频剪辑交接

映色课程版实际下载的 sRGB CUBE 已在 Windows Shotcut 26.11.15 中载入，桌面程序成功输出 75 帧有声 MP4。桌面默认预设的像素差超出原精度门槛。把原片按映色的现有 SDR 解码转换成无损 RGB，再用 Shotcut 自带渲染器应用同一份 CUBE，75 帧的最大差降至 **1 个 8 位 RGB 码值**。 [本机固定调色项目](../../outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207/rgb-source-with-lut.mlt) · [无损结果](../../outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207/rgb-source-with-lut-rgb-request.mkv) · [桌面默认 MP4 对照](../../outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207/video-handoff.png)

## 比较条件

沿用同一份 640 × 360、25 fps、3 秒的有声原片及课程版编码前基准。CUBE 已包含 10% 参考强度和亮度 +18，外部滤镜以完整效果应用，插值选四面体。输出解码到同一种 RGB8 后逐帧核对。事前通过线为最差帧平均绝对差 ≤ 0.5、最差帧 P99 ≤ 1、最大单通道差 ≤ 4。旁路以原片为基准，应用以映色编码前画面为基准。 [原剪辑交接包和基准](2026-12-06-nle-rec709-full-clip.md) · [本机事前协议](../../outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207/protocol.md)

| 路径 | 最差帧平均差 | 最差帧 P99 | 最大差 | 结果 |
| --- | ---: | ---: | ---: | --- |
| 原 MP4 直接导入，MLT 旁路 | 1.492 | 11 | 55 | 未过 |
| 原 MP4 直接导入，MLT 应用 CUBE | 1.635 | 11 | 62 | 未过 |
| 原 MP4 直接导入，桌面默认 H.264／AAC 应用 CUBE | 2.857 | 13 | 63 | 未过 |
| 无损 RGB 输入，MLT 请求 RGB 并旁路 | 0 | 0 | 0 | 通过 |
| 无损 RGB 输入，MLT 请求 RGB 并应用 CUBE | 0.270 | 1 | 1 | 通过 |

默认 MP4 的表中差值以同份 CUBE 在标准源 RGB 上重放的 75 帧为对照。先前的全片核验确认这套同域查表与映色编码前基准最大差 1，三张样帧也在本轮单独核对。上表两组无损 RGB 通过结果直接与原片或重新生成并核对哈希的映色基准比较。默认 MP4 仍有可见调色且可继续剪辑，不能用作像素一致的对照母版。 [结果、身份和数值](2026-12-07-shotcut-course-handoff-evidence.json)

原 H.264 没有色彩标签。直接导入时，关掉 LUT 的误差已经超线。仅要求渲染器输出 RGB，仍有最差帧平均差 1.152。改用经独立解码核对且逐像素保持原片的 RGB 中间件后，旁路归零。可以把这批偏差限定在外部视频读入和输出路径，现有数据不足以细分为特定矩阵、色度取样或编解码器的单项贡献。

两次交换旁路与应用的顺序，解码像素与 48 kHz 单声道读回一致。无损视频实际保留 75 帧、25 fps、双声道 PCM，合计 144,000 个单声道读回样本。原片的 AAC 解码含 144,893 个，时间线输出按 3 秒取样。空间调色的 ProRes MOV 也能经同一套剪辑渲染器读出 75 帧和双声道音轨。此次只核对空间成片的可读性。3 秒短片的无损重放分别用 0.612 和 0.729 秒，范围为 MLT 从进程启动到编码退出，不含建立 RGB 中间件或另行读回，也不代表实拍项目耗时。

## 怎样使用

日常剪辑可在 Shotcut 播放列表或时间线打开原片，给片段加「LUT (3D)」，选映色下载的 sRGB CUBE，插值选四面体，正常导出。需要做颜色复验时，先在与映色一致的 SDR 解码范围下准备 RGB 中间件，在 Shotcut 自带的 MLT 用 RGB 无损导出。原测试项目、两份成片和复验材料可从本机目录打开。 [本机打开说明](../../outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207/打开说明.md) · [Shotcut LUT 滤镜](https://forum.shotcut.org/t/lut-3d/12858) · [官方便携版](https://github.com/mltframework/shotcut/releases/tag/v26.11.15)

空间调色按映色的已渲染 ProRes MOV 交接。此轮覆盖一个固定风格、一个有声剪辑样片和 Shotcut 版本，Premiere、达芬奇的导入及跨场景画质仍待验证。

## 复现命令

从仓库根目录运行，使用上面的本机项目。另设新的输出文件名以保留已验收的实测文件。RGB 输入工程的源文件为中间件，CUBE 仍来自课程交接目录。工程内的模块为 `avfilter.lut3d`，设置 `av.file` 与 `av.interp=tetrahedral`，旁路工程省去该滤镜。调用时使用项目随附的 640 × 360、25 fps、Rec.709 输出配置。 [MLT 输出模块参数](https://github.com/mltframework/mlt/blob/master/src/modules/avformat/consumer_avformat.yml)

~~~powershell
$base = (Resolve-Path 'outputs/adaptive-reference-20261113/course-rec709-nle-import-final-a').Path
$work = (Resolve-Path 'outputs/adaptive-reference-20261113/shotcut-course-handoff-20261207').Path
$ff = (Resolve-Path '.deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe').Path

& $ff -n -v error -nostdin -threads 2 -filter_threads 1 -i "$base/input-audio.mp4" -map 0:v:0 -map 0:a:0 -vf 'format=rgb24' -c:v ffv1 -pix_fmt bgr0 -color_range pc -colorspace rgb -color_primaries bt709 -color_trc iec61966-2-1 -c:a pcm_s16le -ar 48000 "$work/rgb-intermediate-repro.mkv"
# 将两个 rgb-source 工程的源文件改为上一步生成的 RGB 中间件。
& "$work/Shotcut/melt.exe" -profile "$work/profile-640x360p25" "$work/rgb-source-with-lut.mlt" -consumer "avformat:$work/repro-with-lut.mkv" vcodec=ffv1 acodec=pcm_s16le pix_fmt=bgr0 mlt_image_format=rgb real_time=-1 threads=2
~~~

压缩包、工程、CUBE 和视频留在本机，提交包含过程说明及小型数值摘要。
