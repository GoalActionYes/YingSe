# Display P3 单侧取整改动未通过视频解码筛查

同一个真人画面从 Display P3 和 sRGB 视频进入 RGB8 时，两边采用同一套直接量化，在两个受控目标上都能逐像素恢复原图。只改 Display P3 时，sRGB 仍用旧降位路径，两种编码的输出差距反而扩大。这次验证把剩余差异定位到了两边的解码取整差异。旧分支在第一组 MP4 旁路仍超线，产品候选保持原状态。 [事前协议](../../experimental/adaptive-reference-20261113/display-p3-video-quantization-protocol.md) · [原有旁路实测](2026-12-07-display-p3-video.md)

## 实际解码

固定上一轮两个有声 25 fps 的 10 位 RGB FFV1 目标，以及各自的 sRGB 和 Display P3 编码。两份素材都来自已消费的开发样片。复现上一轮 P3 实验解码结果，像素与留存帧一致。候选只在对应的 Display P3 输入中让 FFmpeg 的 `zscale` 直接输出平面 RGB8。另对 sRGB 也单独应用直接量化，用来诊断两路结果能否匹配。单帧取样与原视频导出解码入口的帧序和像素格式分别复跑。 [FFmpeg 色域转换滤镜](https://ffmpeg.org/ffmpeg-filters.html#zscale)

| 目标 | 旧两路解码的平均差 | 只改 P3 后的平均差 | 两边都直接量化的平均差 |
| --- | ---: | ---: | ---: |
| 第一组人像 | 0.146 | 0.539 | 0 |
| Gros 人像 | 0.187 | 0.312 | 0 |
| 合成色阶 | 0.020 | 0.221 | 0.007 |

单位为 RGB8。第一组右颊只改 P3 后差值从 0.251 增至 0.494。两边都直接量化时，两组真人各自与已知原始 PNG 完全一致。两组的两种编码都与独立双精度矩阵结果逐像素一致。合成色阶的暗部保持，直接 P3 相对独立矩阵整图误差为 0.000434 RGB8，不能把合成组表述为逐像素一致。两张真人和一个色阶的直接量化单帧、视频解码帧一致。 [数值与回执](2026-12-07-display-p3-video-quantization-evidence.json)

## 接入决定

只改 P3 的配置未达到预先固定的解码门槛，因此本轮结束于解码验证。旧 sRGB 路径与原图存在可测差值，双边直接量化会改动既有 sRGB 路径的输出。若后续需要统一显式高位深 SDR 的转换，须在重放过真实输入和外部剪辑交接后，按既有兼容要求审查。第一组现存旁路 MP4 左颊 1.552 RGB8 仍高于 1.50。这批重复静帧只能用于输入解码和视频入口诊断，尚无运动或新成片成绩。跨场景自动判断该保留的肤色和该迁移的风格，仍由原独立评估验证。

## 复验

正反序各用时 6.34 秒，18 份 PNG 和完整报告逐件一致。另从保存的 PNG 重算 45 项整图或区域误差。受控测试的原始输入、完整输出与现有研究环境留在本机，产品代码保持原样。本次小型证据包括冻结的输入清单、协议和回执哈希。

~~~powershell
$env:PYTHONPATH = '.;experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$b = 'outputs/adaptive-reference-20261113'
$p = 'experimental/adaptive-reference-20261113/probe_display_p3_video_quantization.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/display-p3-rgb8-repro-$stamp-a"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $p $b "$b/display-p3-rgb8-repro-$stamp-b" --reverse
~~~
