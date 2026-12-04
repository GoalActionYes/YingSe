# 真实 JPEG 里的编辑记录能否重放作者成片

两张 Tim 发布的 JPEG 都能从文件内读出有效编辑历史。用同一份本机 RAW 和 darktable 5.4.1 重放，两张都与各自作者侧车的重放结果逐像素一致。与作者实际发布的 JPEG 对照，两张都未通过预设的坐标和画质门槛，因此无法据此判定哪项调色值得自动迁移。两张只有导出信息的 Popanz JPEG 均正确拒绝。 [事前协议](../../experimental/adaptive-reference-20261113/darktable-embedded-history-replay-protocol.md) · [本机图板](../../outputs/adaptive-reference-20261113/darktable-embedded-replay-20261204-c/compare.png)

| 作者版本 | 内嵌记录与侧车重放 | 与发布图的梯度余弦 | 估计纵向平移 | 与发布图的整图误差 |
| --- | --- | ---: | ---: | ---: |
| 首版 | 逐像素一致 | 0.225 | 4.39 像素 | 18.04 RGB8 |
| 简化版 | 逐像素一致 | 0.228 | 4.32 像素 | 16.78 RGB8 |

两种重放都输出 682 × 1024。梯度与色差是在同长边下直接测量的结果，包含坐标差异，不能把整图误差全归于颜色。两张作者 JPEG 的 EXIF 软件字段均为 darktable 5.6.2。版本、发布时的输出设置或全尺寸导出后再缩小都有可能影响坐标与颜色，本次比较没有定位原因。保真门槛未通过，按协议没有运行单项色彩平衡关闭对照。 [作者文件的既有来源和结构核验](2026-12-02-warmer-author-choice.md) · [作者版本的官方发布](https://www.darktable.org/2026/10/darktable-5.6.2-released/)

这次确认了有编辑历史的发布文件可提供实际显影参数。重放还需要同源 RAW，完整历史也可能混有镜头、相机及输出处理。自动调色仍需知道作者的哪项选择该迁移，并核对目标肤色与浅色区。如果后续检验原发布颜色，应先匹配作者记录的 5.6.2 和输出条件。已核对官方 Windows x64 包约 132 MB 及发布方 SHA-256，本轮未下载或替换工具。 [官方包摘要](https://github.com/darktable-org/darktable/releases/expanded_assets/release-5.6.2)

## 复核与复现

第一次正向导出被脚本的 90 秒限制终止，当时进程仍有 CPU 活动。将单次上限改为 240 秒后，原工具和原输入完成导出。该变化仅延长运行时间，预设画质门槛保持。正序和逆序的数值回执、四张评分 PNG 与图板一致。另从落盘 PNG 对照作者 JPEG 复算两个整图与八个区域误差，并核对每份实际设置是否来自相应 JPEG 或侧车。原 XMP、RAW、JPEG、完整成片和 CLI 日志留本机。 [可公开数值回执](2026-12-04-darktable-embedded-history-replay-evidence.json)

项目根以本机空闲 ASCII 盘符访问。沿用[既有 Python 依赖](2026-12-03-pixls-creator-gold200.md#复现)与 5.4.1 的隔离运行目录，输出根每遍使用新空目录。下例中的 `W:` 是映射后的项目根。

```powershell
$base='W:/outputs/adaptive-reference-20261113'
$driver='W:/experimental/adaptive-reference-20261113/probe_darktable_embedded_history_replay.py'
$cli="$base/playraw-sky-toggle-v1/runtime-5.4.1/bin/darktable-cli.exe"
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-embedded-replay-repro" --reverse
```
