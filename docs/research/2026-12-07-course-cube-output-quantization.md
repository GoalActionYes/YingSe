# 映色 sRGB CUBE 的精确外部回读

同一个映色 CUBE，FFmpeg 直接以 8 位查表时会让测试照片几乎所有颜色通道少一码值。显式控制查表前后的精度转换后，照片平均绝对差从 0.992668 降至 0.000400 RGB8。同一流程把视频的 75 帧全部带过既定画质线，保留 25 fps 和原时间戳，输出 PCM 16 音频与源片解码结果逐字节相同。 [本机完整成片](../../outputs/adaptive-reference-20261113/course-cube-output-quantization-20261207-final-package-a/video-lossless.mkv) · [事前协议](../../experimental/adaptive-reference-20261113/course-cube-output-quantization-protocol.md)

## 照片与视频核对

照片的目标成片用课程候选 `c50a7a8` 重新导出。两边均使用浏览器 CUBE 回执里的 50% 强度和亮度 +10。本次按照同一设置重新导出的 CUBE 与旧浏览器下载逐字节相同。视频用旧同画面 sRGB CUBE，强度 10% 和亮度 +18，实际编码前对照与此前三个代表帧一致。所有输入为既有开发资料。

| 输入或处理 | 平均绝对差，RGB8 | 最大通道差 |
| --- | ---: | ---: |
| 照片直接用 8 位查表 | 0.992668 | 1 |
| 照片用默认的输入转浮点，再用显式输出转 8 位 | 0.547207 | 1 |
| 照片用显式输入和输出转换 | 0.000400 | 1 |
| 全段视频用同一显式链，最差帧 | 0.001237 | 1 |
| 恒等色表，显式链 | 0 | 0 |

照片和三张代表视频帧的直接 8 位结果，与同一个浮点查表结果向下截断逐像素相同。显式输入和输出转换与直接在浮点结果上四舍五入的结果相同。默认将输入转成浮点仍会比显式转换多一次精度损失，恒等坡道的平均差也达到 0.5 RGB8。整个视频 75 帧的逐帧 P99 均为 0，最差帧最大通道差为 1。MKV 直接拷贝 AAC 码流时，检测到视频时间戳发生平移，解码音频多 2,048 字节。换成 PCM 16 音轨后，该片源的时间戳和 PCM 样本都保持一致。 [照片直接 8 位输出](../../outputs/adaptive-reference-20261113/course-cube-output-quantization-20261207-final-package-a/photo-direct8.png) · [同一照片显式转换](../../outputs/adaptive-reference-20261113/course-cube-output-quantization-20261207-final-package-a/photo-ffmpeg_explicit_input_output.png) · [完整数值回执](2026-12-07-course-cube-output-quantization-evidence.json)

## 直接使用

把映色导出的 **sRGB CUBE** 和同画面原片放在同一个目录，示例将色表命名为 `grade.cube`。输入沿用课程版的 SDR RGB8 口径。下面使用带 `zscale` 的 FFmpeg。照片输出为 RGB PNG，视频输出为带 PCM 16 音轨的无损 RGB MKV。

~~~powershell
$grade = 'format=rgb24,format=gbrp,zscale=rangein=full:range=full:dither=none,format=gbrpf32le,lut3d=file=grade.cube:interp=trilinear,zscale=rangein=full:range=full:dither=none,format=gbrp'
ffmpeg -n -nostdin -filter_threads 1 -i source.png -frames:v 1 -vf $grade -threads 1 -pix_fmt rgb24 graded.png
ffmpeg -n -nostdin -filter_threads 1 -i source.mp4 -map 0:v:0 -map 0:a:0? -vf $grade -fps_mode passthrough -c:v ffv1 -pix_fmt bgr0 -c:a pcm_s16le -threads 1 graded.mkv
~~~

以上实测覆盖本机 FFmpeg 的 sRGB 三线性查表。Rec.709 Gamma 2.4 色表按其已验证的转换方式读取。存在局部空间调色的成片继续走映色的剪辑用 MOV 或图片／视频导出。Premiere、达芬奇的原生读取和跨场景自动调色画质仍需单独验证。 [Gamma 2.4 与空间成片的既有交接验证](2026-12-06-nle-rec709-full-clip.md)

## 复验

本机同一照片先按 CUBE 的设置实际导出 PNG 和 CUBE，再用同一个 FFmpeg 回读。早期的试验曾取用另一套参数导出的 PNG，核对浏览器回执后改用当前实际出片。视频的逐帧解码显式关闭补帧，音轨按容器路径分别检验。正反顺序复验的 36 份 PNG 哈希、全片 RGB 解码哈希、PCM 解码哈希与完整回执一致。另直接执行上面的两个交接命令，核对照片和完整视频的实际结果。输入、完整出片和软件环境留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-irregular-alpha/创新联合大作业'
$env:PYTHONPATH = (Get-Location).Path
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$probe = 'experimental/adaptive-reference-20261113/probe_course_cube_output_quantization.py'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $probe "$base/spatial-workbench/delivery-current-audit-20261206" "$base/course-rec709-nle-import-final-a" $course "$base/course-cube-output-quantization-repro" --reverse
~~~
