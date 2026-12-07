# 等色视频的旁路肤色差主要在有损编码时放大

第一组等色视频关闭调色后，左颊的 sRGB 与 Display P3 差异在 RGB 解码时为 0.270 RGB8，经过 BT.709 换算与 4:2:0 取样后为 0.431，有损 MP4 后为 1.552。现有 MP4 超过 1.50 门槛的部分只在有损编码阶段出现。 [以前的实际导出与门槛](2026-12-07-display-p3-video.md) · [本机分阶段画面](../../outputs/adaptive-reference-20261113/display-p3-bypass-encoding-20261207-125154-a/comparison.png)

用工作台留存的两组 RGB 帧，各按原导出的 BT.709 电平、4:2:0 像素格式和 30 fps 重放。每份仍是 0.4 秒、12 帧的静帧片段，取第 5 帧。直接往返原始 YUV 和用 H.264 无损封装后的 YUV 平面逐字节一致，解码画面也一致。现用 CRF 18 的四份重放完整复现既有 MP4 的逐帧时间和解码图像，解码音频也一致。 [事前协议](../../experimental/adaptive-reference-20261113/display-p3-bypass-encoding-protocol.md)

| 目标与测区 | 解码后 RGB | 4:2:0 往返 | H.264 无损 | 工作台 MP4 |
| --- | ---: | ---: | ---: | ---: |
| 第一组左颊 | 0.270 | 0.431 | 0.431 | 1.552 |
| 第一组右颊 | 0.251 | 0.441 | 0.441 | 1.433 |
| Gros 左颊 | 0.057 | 0.112 | 0.112 | 1.433 |
| Gros 右颊 | 0.066 | 0.120 | 0.120 | 1.248 |

误差为同画面两种编码间的 RGB8 平均绝对差。有损压缩会放大先前很小的输入差，两种编码在进入有损压缩前已有非零差异。 [每区数值、归档和验证哈希](2026-12-07-display-p3-bypass-encoding-evidence.json)

## 只提高 Display P3 输出质量的结果

沿用项目样片已有的 CRF 15，把 Display P3 的旁路重新编码，sRGB 参照和其余参数保持原样。在实际第 5 帧，第一组左颊差异由 1.552 升到 1.658 RGB8，Gros 由 1.433 升到 1.593。两组的 12 帧都出现至少一处脸颊超过 1.50。第一组文件由 93,277 增至 142,677 字节，Gros 由 74,402 增至 139,017 字节。时间戳、帧数与解码音频保持一致。 [预定筛查协议](../../experimental/adaptive-reference-20261113/display-p3-bypass-quality-protocol.md) · [逐帧数值](2026-12-07-display-p3-bypass-quality-evidence.json)

该配置 0／2 通过，结束只提高 Display P3 编码质量的尝试。若要进一步降低等色源的成片差异，优先依据独立色彩换算验证两种输入进入编码器前的像素一致性，同时保留既有导出兼容要求。课程版未改，正常彩色风格、皮肤观感和动态视频稳定性继续按原验收。

## 复现

复用现有 FFmpeg 和既有留存片段。首遍隔离控制排查到原始 YUV 经管道后丢失了电平标记，引起一次额外的范围转换。将已有限电平属性在无损控制输入上显式标记后，无损解码像素与原始平面逐字节一致。归因试验两遍用 3.41、3.55 秒，13 份 PNG 和数值回执逐字节一致，另从保存帧复算 50 项区域数值。CRF 15 筛查两遍均约 2.34 秒，MP4、PNG 和回执逐字节一致，另复算 240 项逐帧区域读数。完整视频留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r"
$env:OPENBLAS_NUM_THREADS = '2'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_display_p3_bypass_encoding.py" $b "$b/display-p3-encoding-repro-$stamp-a"
& $py -X utf8 "$r/probe_display_p3_bypass_encoding.py" $b "$b/display-p3-encoding-repro-$stamp-b" --reverse
& $py -X utf8 "$r/probe_display_p3_bypass_quality.py" $b "$b/display-p3-quality-repro-$stamp-a"
& $py -X utf8 "$r/probe_display_p3_bypass_quality.py" $b "$b/display-p3-quality-repro-$stamp-b" --reverse
~~~
